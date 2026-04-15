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
