from unittest.mock import AsyncMock, patch

import pytest

from src.config import (
    AppSettings,
    DigestConfig,
    HackerNewsSourceConfig,
    LLMConfig,
    RedditSourceConfig,
    RSSSourceConfig,
    SourcesConfig,
    SubredditConfig,
    XSourceConfig,
)
from src.db.database import Database
from src.models import (
    DigestItem,
    DigestMeta,
    DigestOutput,
    DigestSection,
    DigestSource,
    HonorableMention,
    RawItem,
)
from src.pipeline import run_digest_pipeline


@pytest.fixture
def digest_config():
    return DigestConfig(
        name="Test Digest",
        language="en",
        schedule="weekly:sunday:20:00",
        max_items=10,
        sources=SourcesConfig(
            reddit=RedditSourceConfig(
                subreddits=[SubredditConfig(name="r/test", min_score=5)],
            ),
            hackernews=HackerNewsSourceConfig(min_points=20),
            rss=RSSSourceConfig(feeds=[]),
        ),
        llm=LLMConfig(system_prompt_file="prompts/ux-tech.md"),
    )


@pytest.fixture
def app_settings(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test")
    return AppSettings()


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.initialize()
    yield database
    await database.close()


@pytest.fixture
def mock_digest_output():
    return DigestOutput(
        intro="Test intro.",
        sections=[
            DigestSection(
                title="Test Section",
                items=[
                    DigestItem(
                        headline="Test Item",
                        summary="Test summary.",
                        why_it_matters="Test relevance.",
                        tags=["test"],
                        difficulty="quick_read",
                        sources=[DigestSource(platform="hackernews", url="https://example.com")],
                        original_url="https://example.com/article",
                    )
                ],
            )
        ],
        honorable_mentions=[
            HonorableMention(headline="HM", url="https://example.com/hm", platform="rss")
        ],
        meta=DigestMeta(
            sources_processed=2,
            items_fetched=10,
            items_selected=1,
            model="gpt-4o-mini",
            generated_at="2026-03-27T00:00:00",
        ),
    )


async def test_pipeline_runs_end_to_end(
    digest_config, app_settings, db, mock_digest_output, tmp_path
):
    mock_items = [
        RawItem(
            source_type="hackernews",
            source_name="Hacker News",
            external_id="1",
            url="https://example.com/article",
            title="Test",
            score=100,
        )
    ]

    with (
        patch("src.pipeline.RedditFetcher") as mock_reddit,
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output),
        patch("src.pipeline.generate_static_html", return_value=tmp_path / "output.html"),
    ):
        mock_reddit.return_value.fetch = AsyncMock(return_value=mock_items)
        mock_hn.return_value.fetch = AsyncMock(return_value=mock_items)

        await run_digest_pipeline("test-digest", digest_config, app_settings, db, window_days=7)

    # Verify digest was stored
    rows = await db.execute_fetchall("SELECT * FROM digests WHERE digest_type = 'test-digest'")
    assert len(rows) == 1
    assert rows[0]["number"] == 1
    assert rows[0]["digest_type"] == "test-digest"


async def test_pipeline_increments_digest_number(
    digest_config, app_settings, db, mock_digest_output, tmp_path
):
    # Insert existing digest #1
    await db.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "test-digest",
            1,
            "2026-03-20",
            "2026-03-27",
            "Old",
            "{}",
            "gpt-4o-mini",
            10,
            5,
            "2026-03-27T00:00:00",
            "2026-03-27T00:00:00",
        ),
    )

    mock_items = [
        RawItem(
            source_type="hackernews",
            source_name="HN",
            external_id="2",
            url="https://example.com/new",
            title="New",
            score=50,
        )
    ]

    with (
        patch("src.pipeline.RedditFetcher") as mock_reddit,
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output),
        patch("src.pipeline.generate_static_html", return_value=tmp_path / "out.html"),
    ):
        mock_reddit.return_value.fetch = AsyncMock(return_value=mock_items)
        mock_hn.return_value.fetch = AsyncMock(return_value=mock_items)

        await run_digest_pipeline("test-digest", digest_config, app_settings, db, window_days=7)

    rows = await db.execute_fetchall(
        "SELECT number FROM digests WHERE digest_type = 'test-digest' ORDER BY number"
    )
    assert [r["number"] for r in rows] == [1, 2]


async def test_pipeline_invokes_x_fetcher_when_enabled(
    app_settings, db, mock_digest_output, tmp_path
):
    cfg = DigestConfig(
        name="X Test",
        language="en",
        schedule="weekly:sunday:20:00",
        max_items=10,
        sources=SourcesConfig(
            reddit=RedditSourceConfig(subreddits=[]),
            rss=RSSSourceConfig(feeds=[]),
            x=XSourceConfig(enabled=True, handles=["lukew"], searches=[]),
        ),
        llm=LLMConfig(system_prompt_file="prompts/ux-tech.md"),
    )
    mock_items = [
        RawItem(
            source_type="x",
            source_name="@lukew",
            external_id="T1",
            url="https://x.com/lukew/status/T1",
            title="hi",
            score=10,
            author="@lukew",
        )
    ]
    with (
        patch("src.fetchers.x.XFetcher") as mock_x,
        patch("src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output),
        patch("src.pipeline.generate_static_html", return_value=tmp_path / "out.html"),
    ):
        mock_x.return_value.fetch = AsyncMock(return_value=mock_items)
        await run_digest_pipeline("x-test", cfg, app_settings, db, window_days=7)

    mock_x.return_value.fetch.assert_awaited_once()


async def test_pipeline_aborts_on_no_items(digest_config, app_settings, db):
    with (
        patch("src.pipeline.RedditFetcher") as mock_reddit,
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
    ):
        mock_reddit.return_value.fetch = AsyncMock(return_value=[])
        mock_hn.return_value.fetch = AsyncMock(return_value=[])

        await run_digest_pipeline("test-digest", digest_config, app_settings, db, window_days=7)

    rows = await db.execute_fetchall("SELECT * FROM digests")
    assert len(rows) == 0  # Nothing stored


async def test_fetch_for_digest_marks_run_even_when_empty(tmp_path):
    """mark_fetch_run must fire even when fetchers yield zero items.

    Otherwise a quiet day (all fetchers return []) would defeat the 24h gate,
    because is_fetch_due would keep returning True on every boot.
    """
    from unittest.mock import AsyncMock, patch

    from src.config import (
        AppSettings,
        DigestConfig,
        LLMConfig,
        RedditSourceConfig,
        SourcesConfig,
        SubredditConfig,
    )
    from src.db.database import Database
    from src.pipeline import fetch_for_digest

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        cfg = DigestConfig(
            name="t",
            language="en",
            schedule="weekly:sunday:20:00",
            sources=SourcesConfig(
                reddit=RedditSourceConfig(subreddits=[SubredditConfig(name="r/webdev")]),
            ),
            llm=LLMConfig(system_prompt_file="prompts/design.md"),
        )
        settings = AppSettings(llm_api_key="sk-test")

        with patch("src.pipeline.RedditFetcher") as mock_cls:
            mock_instance = mock_cls.return_value
            mock_instance.fetch = AsyncMock(return_value=[])

            items = await fetch_for_digest("quiet-day", cfg, settings, db, window_days=7)

        assert items == []
        rows = await db.execute_fetchall(
            "SELECT digest_type FROM fetch_runs WHERE digest_type = ?",
            ("quiet-day",),
        )
        assert len(rows) == 1
        assert rows[0]["digest_type"] == "quiet-day"
    finally:
        await db.close()


async def test_fetch_for_digest_returns_aggregated_items(tmp_path):
    """fetch_for_digest runs fetchers + aggregate and returns deduped items."""
    from datetime import UTC, datetime
    from unittest.mock import AsyncMock, patch

    from src.config import (
        AppSettings,
        DigestConfig,
        LLMConfig,
        RedditSourceConfig,
        SourcesConfig,
        SubredditConfig,
    )
    from src.db.database import Database
    from src.models import RawItem
    from src.pipeline import fetch_for_digest

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        cfg = DigestConfig(
            name="t",
            language="en",
            schedule="weekly:sunday:20:00",
            sources=SourcesConfig(
                reddit=RedditSourceConfig(subreddits=[SubredditConfig(name="r/webdev")]),
            ),
            llm=LLMConfig(system_prompt_file="prompts/design.md"),
        )
        settings = AppSettings(llm_api_key="sk-test")

        fake_items = [
            RawItem(
                source_type="reddit",
                source_name="r/webdev",
                external_id="1",
                url="https://example.com/a",
                title="A",
                score=100,
                published_at=datetime(2026, 4, 10, tzinfo=UTC),
            ),
        ]
        with patch("src.pipeline.RedditFetcher") as mock_cls:
            mock_instance = mock_cls.return_value
            mock_instance.fetch = AsyncMock(return_value=fake_items)

            items = await fetch_for_digest("t", cfg, settings, db, window_days=7)

        assert len(items) == 1
        assert items[0].title == "A"
    finally:
        await db.close()


async def test_load_recent_items_returns_items_within_window(tmp_path):
    from datetime import UTC, datetime, timedelta

    from src.db.database import Database
    from src.pipeline import _load_recent_items_from_db

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        now = datetime.now(UTC)
        old = (now - timedelta(days=30)).isoformat()
        recent = (now - timedelta(days=2)).isoformat()

        # Old item — outside the 7-day window
        await db.execute(
            """INSERT INTO items (external_id, url, normalized_url, title,
               score, fetched_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                "old-1",
                "https://example.com/old",
                "https://example.com/old",
                "Old",
                10,
                old,
                '{"sources": []}',
            ),
        )
        # Recent item — inside window
        await db.execute(
            """INSERT INTO items (external_id, url, normalized_url, title,
               score, fetched_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                "new-1",
                "https://example.com/new",
                "https://example.com/new",
                "New",
                20,
                recent,
                '{"sources": [{"source_type": "rss", "source_name": "Blog"}]}',
            ),
        )

        items = await _load_recent_items_from_db(db, window_days=7)
        urls = [i.url for i in items]
        assert "https://example.com/new" in urls
        assert "https://example.com/old" not in urls
    finally:
        await db.close()


async def test_load_recent_items_skips_malformed_published_at(tmp_path, caplog):
    import logging
    from datetime import UTC, datetime, timedelta

    from src.db.database import Database
    from src.pipeline import _load_recent_items_from_db

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        now = datetime.now(UTC)
        recent = (now - timedelta(days=2)).isoformat()

        await db.execute(
            """INSERT INTO items (external_id, url, normalized_url, title,
               score, fetched_at, published_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "bad-pub-1",
                "https://example.com/bad-pub",
                "https://example.com/bad-pub",
                "Bad pub",
                15,
                recent,
                "not-a-date",
                '{"sources": [{"source_type": "rss", "source_name": "Blog"}]}',
            ),
        )

        with caplog.at_level(logging.WARNING, logger="src.pipeline"):
            items = await _load_recent_items_from_db(db, window_days=7)

        urls = {i.url: i for i in items}
        assert "https://example.com/bad-pub" in urls
        assert urls["https://example.com/bad-pub"].published_at is None
        assert any(
            "published_at" in record.message and "bad-pub-1" in record.message
            for record in caplog.records
        )
    finally:
        await db.close()


async def test_load_recent_items_skips_malformed_metadata(tmp_path, caplog):
    import logging
    from datetime import UTC, datetime, timedelta

    from src.db.database import Database
    from src.pipeline import _load_recent_items_from_db

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        now = datetime.now(UTC)
        recent = (now - timedelta(days=2)).isoformat()

        await db.execute(
            """INSERT INTO items (external_id, url, normalized_url, title,
               score, fetched_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                "bad-meta-1",
                "https://example.com/bad-meta",
                "https://example.com/bad-meta",
                "Bad meta",
                25,
                recent,
                "{not json",
            ),
        )

        with caplog.at_level(logging.WARNING, logger="src.pipeline"):
            items = await _load_recent_items_from_db(db, window_days=7)

        urls = [i.url for i in items]
        assert "https://example.com/bad-meta" not in urls
        assert any(
            "metadata" in record.message and "bad-meta-1" in record.message
            for record in caplog.records
        )
    finally:
        await db.close()
