"""Translate a finished digest into another language.

The model only sees the prose (intro, headlines, summaries, contexts) as a list of
{id, text}; links, sources, metrics, tags and tweet texts stay as they are. A text the
model leaves out stays in English, so a partial answer still gives a usable digest.
"""

import json
import logging

from openai import AsyncOpenAI
from pydantic import BaseModel

from src.models import DigestOutput
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)

LANGUAGE_NAMES = {"cs": "Czech", "en": "English"}


class _Text(BaseModel):
    id: str
    text: str


class _Translation(BaseModel):
    texts: list[_Text]


def _texts(digest: DigestOutput) -> dict[str, str]:
    """Translatable fields of the digest, keyed by a path-like id."""
    out = {"intro": digest.intro}
    for si, section in enumerate(digest.sections):
        out[f"s{si}.title"] = section.title
        for ii, item in enumerate(section.items):
            out[f"s{si}.i{ii}.headline"] = item.headline
            out[f"s{si}.i{ii}.summary"] = item.summary
            if item.why_it_matters:
                out[f"s{si}.i{ii}.why"] = item.why_it_matters
    for mi, mention in enumerate(digest.honorable_mentions):
        out[f"m{mi}.headline"] = mention.headline
        if mention.abstract:
            out[f"m{mi}.abstract"] = mention.abstract
    for vi, voice in enumerate(digest.voices_from_x):
        if voice.context:
            out[f"v{vi}.context"] = voice.context
    return {k: v for k, v in out.items() if v and v.strip()}


def _apply(digest: DigestOutput, texts: dict[str, str]) -> DigestOutput:
    d = digest.model_copy(deep=True)
    d.intro = texts.get("intro", d.intro)
    for si, section in enumerate(d.sections):
        section.title = texts.get(f"s{si}.title", section.title)
        for ii, item in enumerate(section.items):
            item.headline = texts.get(f"s{si}.i{ii}.headline", item.headline)
            item.summary = texts.get(f"s{si}.i{ii}.summary", item.summary)
            item.why_it_matters = texts.get(f"s{si}.i{ii}.why", item.why_it_matters)
    for mi, mention in enumerate(d.honorable_mentions):
        mention.headline = texts.get(f"m{mi}.headline", mention.headline)
        mention.abstract = texts.get(f"m{mi}.abstract", mention.abstract)
    for vi, voice in enumerate(d.voices_from_x):
        voice.context = texts.get(f"v{vi}.context", voice.context)
    return d


async def translate_digest(
    digest: DigestOutput,
    lang: str,
    client: AsyncOpenAI,
    model: str,
    prompt_file: str = "prompts/translate.md",
) -> DigestOutput:
    source = _texts(digest)
    system_prompt = load_prompt(prompt_file).replace("{language}", LANGUAGE_NAMES.get(lang, lang))
    payload = json.dumps([{"id": k, "text": v} for k, v in source.items()], ensure_ascii=False)
    data = await complete_json(
        client,
        model,
        system_prompt,
        payload,
        temperature=0.2,
        label=f"Translation ({lang})",
        schema=_Translation,
    )
    got = {t.id: t.text for t in _Translation.model_validate(data).texts if t.id in source}
    missing = len(source) - len(got)
    if missing:
        logger.warning(
            "Translation (%s): %d of %d texts left in English", lang, missing, len(source)
        )
    return _apply(digest, got)
