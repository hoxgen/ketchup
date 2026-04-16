import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from openai import AsyncOpenAI

from src.models import DigestOutput, RawItem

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
    return json.dumps(serialized, indent=2)


def _load_prompt(prompt_file: str) -> str:
    """Load system prompt from file."""
    path = Path(prompt_file)
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {prompt_file}")
    return path.read_text()


async def synthesize(
    items: list[RawItem],
    system_prompt_file: str,
    api_key: str,
    model: str = "gpt-4o-mini",
    max_retries: int = 2,
) -> DigestOutput:
    """Synthesize items into a structured digest using LLM."""
    system_prompt = _load_prompt(system_prompt_file)
    items_json = _serialize_items(items)

    client = AsyncOpenAI(api_key=api_key)

    last_error = None
    for attempt in range(max_retries):
        try:
            logger.info(
                "LLM synthesis attempt %d/%d with %d items, model=%s",
                attempt + 1,
                max_retries,
                len(items),
                model,
            )

            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": items_json},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )

            content = response.choices[0].message.content
            usage = response.usage

            logger.info(
                "LLM response: %d tokens in, %d tokens out",
                usage.prompt_tokens if usage else 0,
                usage.completion_tokens if usage else 0,
            )

            # Parse and validate
            raw_json = json.loads(content)
            digest = DigestOutput(**raw_json)

            # Enrich meta with actual values
            digest.meta.model = model
            digest.meta.generated_at = datetime.now(UTC).isoformat()
            digest.meta.items_fetched = len(items)
            digest.meta.items_selected = sum(len(section.items) for section in digest.sections)

            items_by_source: dict[str, int] = {}
            for it in items:
                items_by_source[it.source_type] = items_by_source.get(it.source_type, 0) + 1
            digest.meta.items_by_source = items_by_source

            selected_by_source: dict[str, int] = {}
            for section in digest.sections:
                for digest_item in section.items:
                    for src in digest_item.sources:
                        selected_by_source[src.platform] = selected_by_source.get(src.platform, 0) + 1
            for mention in digest.honorable_mentions:
                selected_by_source[mention.platform] = selected_by_source.get(mention.platform, 0) + 1
            if digest.voices_from_x:
                selected_by_source["x"] = selected_by_source.get("x", 0) + len(digest.voices_from_x)
            digest.meta.selected_by_source = selected_by_source

            logger.info(
                "Digest generated: %d sections, %d items, %d honorable mentions",
                len(digest.sections),
                digest.meta.items_selected,
                len(digest.honorable_mentions),
            )

            return digest

        except json.JSONDecodeError as e:
            last_error = e
            logger.warning("LLM returned invalid JSON (attempt %d): %s", attempt + 1, e)
        except Exception as e:
            last_error = e
            logger.warning("LLM synthesis error (attempt %d): %s", attempt + 1, e)

    raise RuntimeError(f"LLM synthesis failed after {max_retries} attempts: {last_error}")
