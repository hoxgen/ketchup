"""A model variant of a finished digest: the same selection, sections and headlines, but
summaries, "why it matters" and mention abstracts written by another (local) model.

Used to compare local models with the hosted one on identical input.
"""

import logging
import time

from openai import APIConnectionError, AsyncOpenAI
from pydantic import BaseModel

from src.config import AbstractsConfig
from src.models import DigestOutput, RawItem
from src.processing.abstracts import INPUT_CHARS, _clean, abstract_for
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = "prompts/summary.md"


class _Entry(BaseModel):
    summary: str
    why_it_matters: str


def source_material(sources: list[RawItem]) -> str:
    """Article text of the sources, else their snippets (posts, discussions), within budget."""
    parts, left = [], INPUT_CHARS
    for it in sorted(sources, key=lambda i: not i.content):  # articles first
        body = it.content or it.snippet or ""
        chunk = f"[{it.source_name}] {it.title}\n{body}"[:left]
        if chunk.strip():
            parts.append(chunk)
            left -= len(chunk)
        if left <= 200:
            break
    return "\n\n".join(parts)


async def rewrite_with_model(
    digest: DigestOutput,
    sources_by_entry: dict[str, list[RawItem]],
    config: AbstractsConfig,
) -> DigestOutput:
    """sources_by_entry: {"s0.i1": [items], "m3": [item]}. Entries without material keep the
    original text and are counted in the log."""
    client = AsyncOpenAI(base_url=config.base_url, api_key="ollama", timeout=config.timeout)
    system_prompt = load_prompt(SUMMARY_PROMPT)
    out = digest.model_copy(deep=True)
    started = time.monotonic()
    kept = 0

    for si, section in enumerate(out.sections):
        for ii, item in enumerate(section.items):
            material = source_material(sources_by_entry.get(f"s{si}.i{ii}", []))
            if not material:
                kept += 1
                continue
            try:
                data = await complete_json(
                    client,
                    config.model,
                    system_prompt,
                    f"Headline: {item.headline}\n\n{material}",
                    temperature=0.2,
                    label=f"Summary ({config.model}, s{si}.i{ii})",
                    schema=_Entry,
                )
                entry = _Entry.model_validate(data)
            except APIConnectionError:
                raise
            except Exception as e:
                logger.warning("Summary s%d.i%d by %s failed: %s", si, ii, config.model, e)
                kept += 1
                continue
            item.summary = _clean(entry.summary)
            item.why_it_matters = _clean(entry.why_it_matters) or None

    for mi, mention in enumerate(out.honorable_mentions):
        mention.abstract = None
        for it in sources_by_entry.get(f"m{mi}", []):
            if it.content:
                mention.abstract = await abstract_for(client, config, it)
                break

    out.meta.model = config.model
    out.meta.abstracts_by = config.model
    logger.info(
        "Variant by %s: %d items rewritten, %d kept from the original, %.0f s",
        config.model,
        sum(len(s.items) for s in out.sections) - kept,
        kept,
        time.monotonic() - started,
    )
    return out
