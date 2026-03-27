from datetime import UTC, datetime

import pytest

from src.db.database import Database
from src.models import RawItem
from src.processing.aggregator import aggregate


@pytest.fixture
def sample_items() -> list[RawItem]:
    """Items from different sources, some sharing the same URL."""
    return [
        RawItem(
            source_type="hackernews",
            source_name="Hacker News",
            external_id="hn-1",
            url="https://example.com/article?utm_source=hn",
            title="Great Article",
            score=250,
            comment_count=80,
            author="hn_user",
            published_at=datetime(2026, 3, 25, tzinfo=UTC),
            snippet="HN snippet...",
            discussion_url="https://news.ycombinator.com/item?id=1",
        ),
        RawItem(
            source_type="reddit",
            source_name="r/webdev",
            external_id="reddit-1",
            url="https://example.com/article?ref=reddit",
            title="Great Article (crosspost)",
            score=150,
            comment_count=40,
            author="reddit_user",
            published_at=datetime(2026, 3, 25, tzinfo=UTC),
            snippet=None,
            discussion_url="https://reddit.com/r/webdev/comments/abc/",
        ),
        RawItem(
            source_type="rss",
            source_name="Simon Willison",
            external_id="rss-1",
            url="https://different-article.com/post",
            title="Different Article",
            score=None,
            comment_count=None,
            author="simon",
            published_at=datetime(2026, 3, 24, tzinfo=UTC),
            snippet="RSS snippet...",
        ),
    ]


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.initialize()
    yield database
    await database.close()


async def test_deduplicates_by_normalized_url(sample_items, db):
    """Items with same normalized URL should be merged into one."""
    result = await aggregate(sample_items, db)

    # 3 items in, but first two share the same normalized URL → 2 unique items
    assert len(result) == 2


async def test_merged_item_combines_scores(sample_items, db):
    """Merged item should have combined score from both sources."""
    result = await aggregate(sample_items, db)

    # Find the merged item (the one from example.com)
    merged = [i for i in result if "example.com" in i.url][0]
    assert merged.score == 400  # 250 + 150


async def test_merged_item_combines_comment_counts(sample_items, db):
    result = await aggregate(sample_items, db)
    merged = [i for i in result if "example.com" in i.url][0]
    assert merged.comment_count == 120  # 80 + 40


async def test_merged_item_keeps_best_snippet(sample_items, db):
    result = await aggregate(sample_items, db)
    merged = [i for i in result if "example.com" in i.url][0]
    assert merged.snippet == "HN snippet..."  # non-None wins


async def test_merged_item_tracks_all_sources(sample_items, db):
    result = await aggregate(sample_items, db)
    merged = [i for i in result if "example.com" in i.url][0]
    source_types = merged.metadata.get("sources", [])
    assert len(source_types) == 2
    platforms = {s["source_type"] for s in source_types}
    assert platforms == {"hackernews", "reddit"}


async def test_sorted_by_score_descending(sample_items, db):
    result = await aggregate(sample_items, db)
    # Merged item (400 pts) should come before RSS item (None/0 pts)
    assert result[0].score >= (result[1].score or 0)


async def test_stores_new_items_to_db(sample_items, db):
    await aggregate(sample_items, db)

    rows = await db.execute_fetchall("SELECT * FROM items")
    assert len(rows) == 2  # 2 unique items stored


async def test_skips_already_seen_items(sample_items, db):
    # First run stores items
    await aggregate(sample_items, db)

    # Second run with same items — should not duplicate
    await aggregate(sample_items, db)

    rows = await db.execute_fetchall("SELECT * FROM items")
    assert len(rows) == 2  # still 2, not 4


async def test_empty_input(db):
    result = await aggregate([], db)
    assert result == []


async def test_single_item(db):
    item = RawItem(
        source_type="rss",
        source_name="Test",
        external_id="t-1",
        url="https://test.com/post",
        title="Solo",
        score=None,
    )
    result = await aggregate([item], db)
    assert len(result) == 1
    assert result[0].title == "Solo"
