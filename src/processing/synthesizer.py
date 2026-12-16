"""LLM synthesis: the model picks and writes, the code fills in facts from the input.

The model refers to input items by id. Links, source names, scores and tweet text come
from the fetched data, so they cannot be invented; selection rules the model tends to
ignore (author caps, duplicates) are enforced here too.
"""

import json
import logging
from collections import Counter
from datetime import UTC, datetime
from typing import Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from src.models import (
    DigestItem,
    DigestOutput,
    DigestSection,
    DigestSource,
    HonorableMention,
    RawItem,
    TweetCard,
    TweetMetrics,
)
from src.processing.llm import complete_json, load_prompt

logger = logging.getLogger(__name__)

MAX_MENTIONS = 9
MAX_MENTIONS_PER_SOURCE = 2
MAX_VOICES = 6
MAX_VOICES_PER_AUTHOR = 2
CONTENT_CHARS = 2500  # article text per item sent to the model
SOCIAL = ("x", "bluesky")


# --- What the model returns (strict schema) ---


class LLMItem(BaseModel):
    headline: str
    summary: str
    why_it_matters: str | None
    tags: list[str]
    difficulty: Literal["quick_read", "deep_dive", "technical", "discussion"]
    item_ids: list[int]


class LLMSection(BaseModel):
    title: str
    items: list[LLMItem]


class LLMMention(BaseModel):
    headline: str
    item_id: int


class LLMVoice(BaseModel):
    item_id: int
    context: str


class LLMDigest(BaseModel):
    intro: str
    sections: list[LLMSection]
    honorable_mentions: list[LLMMention]
    voices_from_x: list[LLMVoice]


# --- Input ---


def _serialize_items(items: list[RawItem]) -> str:
    """Convert RawItem list to JSON for the LLM; each item gets its list index as id."""
    serialized = []
    for i, item in enumerate(items):
        entry = {
            "id": i,
            "title": item.title,
            "url": item.url,
            "source_type": item.source_type,
            "source_name": item.source_name,
            "score": item.score,
            "comment_count": item.comment_count,
            "snippet": item.snippet,
            "published_at": item.published_at.isoformat() if item.published_at else None,
        }
        if item.abstract:
            entry["abstract"] = item.abstract
        if item.content:
            entry["content"] = item.content[:CONTENT_CHARS]
        if item.source_type in SOCIAL:
            entry["author"] = item.metadata.get("author_name") or item.author
        if len(item.metadata.get("sources", [])) > 1:
            entry["also_on"] = [s["source_name"] for s in item.metadata["sources"][1:]]
        serialized.append(entry)
    return json.dumps(serialized, indent=1, ensure_ascii=False)


# --- Output: ids → facts ---


def _sources_of(item: RawItem) -> list[DigestSource]:
    entries = item.metadata.get("sources") or [
        {
            "source_type": item.source_type,
            "source_name": item.source_name,
            "score": item.score,
            "comment_count": item.comment_count,
            "discussion_url": item.discussion_url,
        }
    ]
    return [
        DigestSource(
            platform=e.get("source_type") or item.source_type,
            source_name=e.get("source_name"),
            url=e.get("discussion_url") or item.url,
            score=e.get("score"),
            comment_count=e.get("comment_count"),
        )
        for e in entries
    ]


def _unique_sources(sources) -> list[DigestSource]:
    """One badge per source: two Figma Blog posts merged into one story show one badge."""
    seen: dict[str, DigestSource] = {}
    for s in sources:
        seen.setdefault(s.source_name or s.url, s)
    return list(seen.values())


def _tweet_card(item: RawItem, context: str) -> TweetCard:
    meta = item.metadata
    return TweetCard(
        tweet_text=item.snippet or item.title,
        author_handle=meta.get("author_handle") or (item.author or "").lstrip("@"),
        author_name=meta.get("author_name") or "",
        context=context,
        tweet_url=item.url,
        platform=item.source_type,
        metrics=TweetMetrics(
            likes=item.score or 0,
            reposts=meta.get("retweet_count") or 0,
            replies=item.comment_count or 0,
        ),
    )


def build_digest(llm: LLMDigest, items: list[RawItem]) -> DigestOutput:
    """Turn the model's id-based answer into a DigestOutput, enforcing the selection rules."""

    def valid(i: int) -> bool:
        if 0 <= i < len(items):
            return True
        logger.warning("Synthesis referenced unknown item id %d, dropped", i)
        return False

    used: set[int] = set()
    sections: list[DigestSection] = []
    for sec in llm.sections:
        digest_items = []
        for it in sec.items:
            ids = [i for i in dict.fromkeys(it.item_ids) if valid(i)]
            if not ids:
                continue
            used.update(ids)
            digest_items.append(
                DigestItem(
                    headline=it.headline,
                    summary=it.summary,
                    why_it_matters=it.why_it_matters or None,
                    tags=it.tags,
                    difficulty=it.difficulty,
                    sources=_unique_sources(s for i in ids for s in _sources_of(items[i])),
                    original_url=items[ids[0]].url,
                )
            )
        if digest_items:
            sections.append(DigestSection(title=sec.title, items=digest_items))

    voices: list[TweetCard] = []
    per_author: Counter[str] = Counter()
    for v in llm.voices_from_x:
        if not valid(v.item_id) or v.item_id in used or items[v.item_id].source_type not in SOCIAL:
            continue
        card = _tweet_card(items[v.item_id], v.context)
        if per_author[card.author_handle.lower()] >= MAX_VOICES_PER_AUTHOR:
            continue
        per_author[card.author_handle.lower()] += 1
        used.add(v.item_id)
        voices.append(card)
        if len(voices) == MAX_VOICES:
            break

    mentions: list[HonorableMention] = []
    per_source: Counter[str] = Counter()
    for m in llm.honorable_mentions:
        if not valid(m.item_id) or m.item_id in used:
            continue
        item = items[m.item_id]
        if per_source[item.source_name] >= MAX_MENTIONS_PER_SOURCE:
            continue
        per_source[item.source_name] += 1
        used.add(m.item_id)
        mentions.append(
            HonorableMention(
                headline=m.headline,
                url=item.url,
                platform=item.source_type,
                abstract=item.abstract,
            )
        )
        if len(mentions) == MAX_MENTIONS:
            break

    return DigestOutput(
        intro=llm.intro, sections=sections, honorable_mentions=mentions, voices_from_x=voices
    )


def _selected_by_source(digest: DigestOutput) -> dict[str, int]:
    platforms = [s.platform for sec in digest.sections for it in sec.items for s in it.sources]
    platforms += [m.platform for m in digest.honorable_mentions]
    platforms += [v.platform for v in digest.voices_from_x]
    return dict(Counter(platforms))


async def synthesize(
    items: list[RawItem],
    system_prompt_file: str,
    client: AsyncOpenAI,
    model: str,
    max_retries: int = 2,
) -> DigestOutput:
    """Synthesize items into a structured digest using the LLM."""
    system_prompt = load_prompt(system_prompt_file)
    items_json = _serialize_items(items)

    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        logger.info("LLM synthesis attempt %d/%d with %d items", attempt, max_retries, len(items))
        try:
            raw = await complete_json(
                client,
                model,
                system_prompt,
                items_json,
                temperature=0.3,
                label="Synthesis",
                schema=LLMDigest,
            )
            digest = build_digest(LLMDigest(**raw), items)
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
            "Digest generated: %d sections, %d items, %d mentions, %d voices",
            len(digest.sections),
            digest.meta.items_selected,
            len(digest.honorable_mentions),
            len(digest.voices_from_x),
        )
        return digest

    raise RuntimeError(f"LLM synthesis failed after {max_retries} attempts: {last_error}")
