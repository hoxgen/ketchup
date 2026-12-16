"""Two-stage LLM triage — scores item relevance before the main synthesis pass."""

import json
import logging

from openai import AsyncOpenAI

from src.models import RawItem
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)


def _serialize_for_triage(items: list[RawItem]) -> str:
    payload = [
        {"index": i, "title": item.title, "source": item.source_name, "snippet": item.snippet or ""}
        for i, item in enumerate(items)
    ]
    return json.dumps(payload, ensure_ascii=False)


async def triage_items(
    items: list[RawItem],
    prompt_file: str,
    client: AsyncOpenAI,
    model: str,
    min_relevance: int = 3,
    min_pass: int = 20,
) -> list[RawItem]:
    """Score items for topic relevance and return those meeting the threshold.

    Items are scored 1–5 by a fast LLM call. Those scoring >= min_relevance
    are passed on; if fewer than min_pass items survive the filter the top-N
    by score are kept instead so synthesis always has enough material.
    If the triage call fails, items are returned unfiltered (synthesis still
    has its own relevance rules), so a flaky cheap model never kills a run.
    """
    prompt = load_prompt(prompt_file)
    logger.info("Triage: scoring %d items", len(items))

    try:
        raw = await complete_json(
            client, model, prompt, _serialize_for_triage(items), temperature=0.0, label="Triage"
        )
        relevance_map: dict[int, int] = {
            int(s["index"]): int(s["relevance"]) for s in raw.get("scores", [])
        }
    except Exception:
        logger.exception("Triage failed — passing items through unfiltered")
        return items

    # Unscored items count as irrelevant; sort is stable, so ties keep aggregator order.
    scored = sorted(
        ((item, relevance_map.get(i, 1)) for i, item in enumerate(items)),
        key=lambda x: x[1],
        reverse=True,
    )
    passed = [pair for pair in scored if pair[1] >= min_relevance]
    if len(passed) < min_pass:
        passed = scored[:min_pass]

    dist: dict[int, int] = {}
    for _, rel in scored:
        dist[rel] = dist.get(rel, 0) + 1
    logger.info(
        "Triage: %d/%d items passed (min_relevance=%d, min_pass=%d), distribution %s",
        len(passed),
        len(items),
        min_relevance,
        min_pass,
        dict(sorted(dist.items())),
    )
    return [item for item, _ in passed]
