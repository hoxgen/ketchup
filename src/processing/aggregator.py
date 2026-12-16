import json
import logging
import sqlite3
from datetime import UTC, datetime

from src.db.database import Database
from src.models import RawItem
from src.processing.url_normalizer import normalize_url

logger = logging.getLogger(__name__)


async def aggregate(items: list[RawItem], db: Database) -> list[RawItem]:
    """Deduplicate items by normalized URL, merge metadata, store to DB."""
    if not items:
        return []

    # Group by normalized URL
    groups: dict[str, list[RawItem]] = {}
    for item in items:
        norm_url = normalize_url(item.url)
        groups.setdefault(norm_url, []).append(item)

    # Merge each group
    merged: list[RawItem] = []
    for norm_url, group in groups.items():
        merged_item = _merge_group(norm_url, group)
        merged.append(merged_item)

    # Store new items to DB
    new_count = 0
    for item in merged:
        stored = await _store_item(item, db)
        if stored:
            new_count += 1

    # Sort by score descending
    merged.sort(key=lambda x: x.score or 0, reverse=True)

    logger.info(
        "Aggregator: %d fetched → %d unique → %d new",
        len(items),
        len(merged),
        new_count,
    )

    return merged


def _merge_group(norm_url: str, group: list[RawItem]) -> RawItem:
    """Merge multiple items with same normalized URL into one."""
    base = group[0]

    # Collect source info from all items in group
    sources = [
        {
            "source_type": item.source_type,
            "source_name": item.source_name,
            "external_id": item.external_id,
            "score": item.score,
            "comment_count": item.comment_count,
            "discussion_url": item.discussion_url,
        }
        for item in group
    ]

    # Combine scores and comment counts
    total_score = sum(item.score or 0 for item in group)
    total_comments = sum(item.comment_count or 0 for item in group)

    # Use None if all were None
    has_any_score = any(item.score is not None for item in group)
    has_any_comments = any(item.comment_count is not None for item in group)

    # Pick first non-None snippet and discussion_url
    snippet = next((item.snippet for item in group if item.snippet), None)
    content = next((item.content for item in group if item.content), None)
    discussion_url = next((item.discussion_url for item in group if item.discussion_url), None)

    return RawItem(
        source_type=base.source_type,
        source_name=base.source_name,
        external_id=base.external_id,
        url=norm_url,
        title=base.title,
        score=total_score if has_any_score else None,
        comment_count=total_comments if has_any_comments else None,
        author=base.author,
        published_at=base.published_at,
        snippet=snippet,
        content=content,
        discussion_url=discussion_url,
        # Keep fetcher metadata (e.g. tweet author and reposts) next to the merged sources.
        metadata={**base.metadata, "sources": sources},
    )


async def _store_item(item: RawItem, db: Database) -> bool:
    """Store item to DB. Returns True if new, False if already exists."""
    try:
        await db.execute(
            """INSERT INTO items (source_id, external_id, url, normalized_url, title,
               score, comment_count, author, published_at, fetched_at, snippet, content, metadata)
               VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                item.external_id,
                item.url,
                item.url,  # already normalized
                item.title,
                item.score,
                item.comment_count,
                item.author,
                item.published_at.isoformat() if item.published_at else None,
                datetime.now(UTC).isoformat(),
                item.snippet,
                item.content,
                json.dumps(item.metadata),
            ),
        )
        return True
    except sqlite3.IntegrityError:
        # Already stored by an earlier run (normalized_url unique constraint)
        return False
