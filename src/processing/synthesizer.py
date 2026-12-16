import json
import logging
from collections import Counter
from datetime import UTC, datetime

from openai import AsyncOpenAI
from pydantic import ValidationError

from src.models import DigestOutput, RawItem
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)


def _serialize_items(items: list[RawItem]) -> str:
    """Convert RawItem list to JSON string for LLM input."""
    serialized = []
    for item in items:
        entry = {
            "title": item.title,
            "url": item.url,
            "source_type": item.source_type,
            "source_name": item.source_name,
            "score": item.score,
            "comment_count": item.comment_count,
            "snippet": item.snippet,
            "discussion_url": item.discussion_url,
            "published_at": item.published_at.isoformat() if item.published_at else None,
        }
        # Include cross-source info if available
        if "sources" in item.metadata:
            entry["all_sources"] = item.metadata["sources"]
        serialized.append(entry)
    return json.dumps(serialized, indent=2, ensure_ascii=False)


def _selected_by_source(digest: DigestOutput) -> dict[str, int]:
    platforms = [s.platform for sec in digest.sections for it in sec.items for s in it.sources]
    platforms += [m.platform for m in digest.honorable_mentions]
    platforms += ["x"] * len(digest.voices_from_x)
    return dict(Counter(platforms))


async def synthesize(
    items: list[RawItem],
    system_prompt_file: str,
    client: AsyncOpenAI,
    model: str,
    max_retries: int = 2,
) -> DigestOutput:
    """Synthesize items into a structured digest using LLM."""
    system_prompt = load_prompt(system_prompt_file)
    items_json = _serialize_items(items)

    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        logger.info("LLM synthesis attempt %d/%d with %d items", attempt, max_retries, len(items))
        try:
            raw = await complete_json(
                client, model, system_prompt, items_json, temperature=0.3, label="Synthesis"
            )
            digest = DigestOutput(**raw)
        except (json.JSONDecodeError, ValidationError, TypeError) as e:
            # Bad output from the model: worth another try. API errors propagate
            # (the SDK already retries transient ones).
            last_error = e
            logger.warning("LLM returned unusable output (attempt %d): %s", attempt, e)
            continue

        digest.meta.model = model
        digest.meta.generated_at = datetime.now(UTC).isoformat()
        digest.meta.items_selected = sum(len(section.items) for section in digest.sections)
        digest.meta.selected_by_source = _selected_by_source(digest)
        logger.info(
            "Digest generated: %d sections, %d items, %d honorable mentions",
            len(digest.sections),
            digest.meta.items_selected,
            len(digest.honorable_mentions),
        )
        return digest

    raise RuntimeError(f"LLM synthesis failed after {max_retries} attempts: {last_error}")
