"""Two-stage LLM triage — scores item relevance before the main synthesis pass."""

import json
import logging
from collections import defaultdict
from itertools import zip_longest

from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from src.models import RawItem
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)


class _Score(BaseModel):
    index: int
    relevance: int = Field(description="1-5")


class TriageResult(BaseModel):
    scores: list[_Score]


def _serialize_for_triage(items: list[RawItem]) -> str:
    payload = [
        {"index": i, "title": item.title, "source": item.source_name, "snippet": item.snippet or ""}
        for i, item in enumerate(items)
    ]
    return json.dumps(payload, ensure_ascii=False)


def balance_by_source(items: list[RawItem]) -> list[RawItem]:
    """Interleave source types (rss, hackernews, x, reddit), best score first within each.

    Community scores (HN points, X likes) are not comparable across platforms and RSS has
    none, so sorting one mixed list by score buries RSS. Round-robin keeps every platform
    represented when the list is cut.
    """
    groups: dict[str, list[RawItem]] = defaultdict(list)
    for item in items:
        groups[item.source_type].append(item)
    for group in groups.values():
        group.sort(key=lambda it: it.score if it.score is not None else -1, reverse=True)
    return [it for row in zip_longest(*groups.values()) for it in row if it is not None]


async def triage_items(
    items: list[RawItem],
    prompt_file: str,
    client: AsyncOpenAI,
    model: str,
    min_relevance: int = 3,
    min_pass: int = 20,
) -> list[RawItem]:
    """Score items 1–5 for topic relevance; return the relevant ones, best first.

    Items scoring >= min_relevance pass; if fewer than min_pass do, the top min_pass are
    kept so synthesis has enough material. Within one relevance level the platforms are
    interleaved (see balance_by_source). If the triage call fails, all items are returned
    balanced, so a flaky model never kills a run.
    """
    prompt = load_prompt(prompt_file)
    logger.info("Triage: scoring %d items", len(items))

    try:
        raw = await complete_json(
            client,
            model,
            prompt,
            _serialize_for_triage(items),
            temperature=0.0,
            label="Triage",
            schema=TriageResult,
        )
        relevance = {int(s["index"]): int(s["relevance"]) for s in raw.get("scores", [])}
    except Exception:
        logger.exception("Triage failed — passing items through unfiltered")
        return balance_by_source(items)

    by_level: dict[int, list[RawItem]] = defaultdict(list)
    for i, item in enumerate(items):
        by_level[relevance.get(i, 1)].append(item)  # unscored counts as irrelevant
    ranked = [
        (level, item)
        for level in sorted(by_level, reverse=True)
        for item in balance_by_source(by_level[level])
    ]

    passed = [item for level, item in ranked if level >= min_relevance]
    if len(passed) < min_pass:
        passed = [item for _, item in ranked[:min_pass]]

    dist = {level: len(group) for level, group in sorted(by_level.items())}
    logger.info(
        "Triage: %d/%d items passed (min_relevance=%d, min_pass=%d), distribution %s",
        len(passed),
        len(items),
        min_relevance,
        min_pass,
        dist,
    )
    return passed
