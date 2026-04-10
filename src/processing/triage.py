"""Two-stage LLM triage — scores item relevance before the main synthesis pass."""

import json
import logging

from openai import AsyncOpenAI

from src.models import RawItem

logger = logging.getLogger(__name__)

_TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "relevance": {"type": "integer", "minimum": 1, "maximum": 5},
                },
                "required": ["index", "relevance"],
            },
        }
    },
    "required": ["scores"],
}


def _serialize_for_triage(items: list[RawItem]) -> str:
    payload = []
    for i, item in enumerate(items):
        payload.append(
            {
                "index": i,
                "title": item.title,
                "source": item.source_name,
                "snippet": item.snippet or "",
            }
        )
    return json.dumps(payload, ensure_ascii=False)


async def triage_items(
    items: list[RawItem],
    prompt_file: str,
    api_key: str,
    model: str = "gpt-4o-mini",
    min_relevance: int = 3,
    min_pass: int = 20,
) -> list[RawItem]:
    """Score items for topic relevance and return those meeting the threshold.

    Items are scored 1–5 by a fast LLM call.  Those scoring >= min_relevance
    are passed on; if fewer than min_pass items survive the filter the top-N
    by score are kept instead so synthesis always has enough material.
    """
    from pathlib import Path

    prompt = Path(prompt_file).read_text()
    client = AsyncOpenAI(api_key=api_key)

    items_json = _serialize_for_triage(items)

    logger.info("Triage: scoring %d items with model=%s", len(items), model)

    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": items_json},
        ],
        response_format={"type": "json_object"},
        temperature=0.0,
    )

    content = response.choices[0].message.content
    usage = response.usage
    logger.info(
        "Triage response: %d tokens in, %d tokens out",
        usage.prompt_tokens if usage else 0,
        usage.completion_tokens if usage else 0,
    )

    raw = json.loads(content)
    scores: list[dict] = raw.get("scores", [])

    # Build index → relevance map
    relevance_map: dict[int, int] = {s["index"]: s["relevance"] for s in scores}

    # Annotate items so we can sort / filter
    scored = [(item, relevance_map.get(i, 1)) for i, item in enumerate(items)]

    passed = [(item, rel) for item, rel in scored if rel >= min_relevance]

    # Guarantee minimum items pass through (sorted descending by relevance)
    if len(passed) < min_pass:
        scored_desc = sorted(scored, key=lambda x: x[1], reverse=True)
        passed = scored_desc[:min_pass]

    passed.sort(key=lambda x: x[1], reverse=True)

    result = [item for item, _ in passed]
    logger.info(
        "Triage: %d/%d items passed (min_relevance=%d, min_pass=%d)",
        len(result),
        len(items),
        min_relevance,
        min_pass,
    )

    # Log score distribution for observability
    dist: dict[int, int] = {}
    for _, rel in scored:
        dist[rel] = dist.get(rel, 0) + 1
    logger.info("Triage score distribution: %s", dict(sorted(dist.items())))

    return result
