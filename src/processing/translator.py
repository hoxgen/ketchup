"""Translate a finished digest into another language.

The model only sees the prose (intro, headlines, summaries, contexts) as a list of
{id, text}; links, sources, metrics, tags and tweet texts stay as they are. A text the
model leaves out stays in English, so a partial answer still gives a usable digest.
"""

import json
import logging
import time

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
    chunk_size: int | None = None,
) -> DigestOutput:
    """chunk_size splits the texts into several requests: small local models keep a short
    context and one broken answer costs only its chunk (those texts stay English)."""
    source = _texts(digest)
    system_prompt = load_prompt(prompt_file).replace("{language}", LANGUAGE_NAMES.get(lang, lang))
    entries = [{"id": k, "text": v} for k, v in source.items()]
    size = chunk_size or len(entries)
    started = time.monotonic()
    got: dict[str, str] = {}
    for start in range(0, len(entries), size):
        chunk = entries[start : start + size]
        try:
            data = await complete_json(
                client,
                model,
                system_prompt,
                json.dumps(chunk, ensure_ascii=False),
                temperature=0.2,
                label=f"Translation ({lang}, {model}, {start + len(chunk)}/{len(entries)})",
                schema=_Translation,
            )
            texts = _Translation.model_validate(data).texts
        except Exception as e:
            if chunk_size is None:
                raise
            logger.warning("Translation chunk at %d failed, left in English: %s", start, e)
            continue
        got.update({t.id: t.text for t in texts if t.id in source and t.text.strip()})
    missing = len(source) - len(got)
    if missing:
        logger.warning(
            "Translation (%s): %d of %d texts left in English", lang, missing, len(source)
        )
    out = _apply(digest, got)
    out.meta.translated_by = model
    out.meta.translation_seconds = round(time.monotonic() - started, 1)
    return out
