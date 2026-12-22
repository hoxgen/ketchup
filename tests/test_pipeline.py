from unittest.mock import AsyncMock, patch

import pytest

from src.config import (
    AppSettings,
    DigestConfig,
    HackerNewsSourceConfig,
    LLMConfig,
    RSSSourceConfig,
    SourcesConfig,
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
            hackernews=HackerNewsSourceConfig(min_points=20),
            rss=RSSSourceConfig(feeds=[]),
        ),
        llm=LLMConfig(system_prompt_file="prompts/design.md"),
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
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output),
    ):
        mock_hn.return_value.fetch = AsyncMock(return_value=mock_items)

        await run_digest_pipeline("test-digest", digest_config, app_settings, db)

    # Verify digest was stored
    rows = await db.execute_fetchall("SELECT * FROM digests WHERE digest_type = 'test-digest'")
    assert len(rows) == 1
    assert rows[0]["items_fetched"] == 1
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
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output),
    ):
        mock_hn.return_value.fetch = AsyncMock(return_value=mock_items)

        await run_digest_pipeline("test-digest", digest_config, app_settings, db)

    rows = await db.execute_fetchall(
        "SELECT number FROM digests WHERE digest_type = 'test-digest' ORDER BY number"
    )
    assert [r["number"] for r in rows] == [1, 2]


async def test_pipeline_aborts_on_no_items(digest_config, app_settings, db):
    with patch("src.pipeline.HackerNewsFetcher") as mock_hn:
        mock_hn.return_value.fetch = AsyncMock(return_value=[])

        await run_digest_pipeline("test-digest", digest_config, app_settings, db)

    rows = await db.execute_fetchall("SELECT * FROM digests")
    assert len(rows) == 0  # Nothing stored


async def test_pipeline_survives_triage_failure(app_settings, db, mock_digest_output):
    config = DigestConfig(
        name="T",
        language="en",
        schedule="weekly:sunday:20:00",
        sources=SourcesConfig(hackernews=HackerNewsSourceConfig()),
        llm=LLMConfig(
            system_prompt_file="prompts/design.md",
            triage_prompt_file="prompts/triage_design.md",
        ),
    )
    item = RawItem(
        source_type="hackernews",
        source_name="HN",
        external_id="9",
        url="https://e.com/x",
        title="X",
    )
    failing_client = AsyncMock()
    failing_client.chat.completions.create.side_effect = RuntimeError("boom")

    with (
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.make_client", return_value=failing_client),
        patch(
            "src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output
        ) as mock_synth,
    ):
        mock_hn.return_value.fetch = AsyncMock(return_value=[item])
        number = await run_digest_pipeline("t", config, app_settings, db)

    assert number == 1
    assert [i.title for i in mock_synth.call_args.kwargs["items"]] == ["X"]


async def test_fetch_for_digest_marks_run_and_stores(digest_config, app_settings, db):
    from src.pipeline import fetch_for_digest
    from src.scheduler import is_fetch_due

    item = RawItem(
        source_type="hackernews",
        source_name="HN",
        external_id="1",
        url="https://e.com/a",
        title="A",
    )
    with patch("src.pipeline.HackerNewsFetcher") as mock_hn:
        mock_hn.return_value.fetch = AsyncMock(return_value=[item])
        fetched, aggregated = await fetch_for_digest("d", digest_config, app_settings, db, 7)

    assert fetched == 1 and len(aggregated) == 1
    assert not await is_fetch_due("d", db)
    assert len(await db.execute_fetchall("SELECT * FROM items")) == 1


async def test_pipeline_uses_items_from_earlier_fetches(
    digest_config, app_settings, db, mock_digest_output
):
    old = RawItem(
        source_type="rss", source_name="Blog", external_id="o", url="https://e.com/old", title="Old"
    )
    new = RawItem(
        source_type="hackernews",
        source_name="HN",
        external_id="n",
        url="https://e.com/new",
        title="New",
    )
    from src.processing.aggregator import aggregate

    await aggregate([old], db)  # stored by an earlier daily fetch

    with (
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch(
            "src.pipeline.synthesize", new_callable=AsyncMock, return_value=mock_digest_output
        ) as mock_synth,
    ):
        mock_hn.return_value.fetch = AsyncMock(return_value=[new])
        await run_digest_pipeline("t", digest_config, app_settings, db)

    titles = {i.title for i in mock_synth.call_args.kwargs["items"]}
    assert titles == {"Old", "New"}


async def test_failing_source_does_not_stop_others(digest_config, app_settings):
    from src.pipeline import fetch_all

    digest_config.sources.rss = RSSSourceConfig(feeds=[{"url": "https://e.com/feed"}])
    item = RawItem(
        source_type="rss", source_name="Blog", external_id="r", url="https://e.com/r", title="R"
    )
    with (
        patch("src.pipeline.HackerNewsFetcher") as mock_hn,
        patch("src.pipeline.RSSFetcher") as mock_rss,
    ):
        mock_hn.return_value.fetch = AsyncMock(side_effect=RuntimeError("down"))
        mock_rss.return_value.fetch = AsyncMock(return_value=[item])
        items = await fetch_all(digest_config, app_settings, 7)

    assert [i.title for i in items] == ["R"]


async def _store_issue(db, digest):
    await db.execute(
        "INSERT INTO digests (digest_type, number, content) VALUES (?, ?, ?)",
        ("test-digest", 1, digest.model_dump_json()),
    )


async def test_compare_variants_skipped_when_local_server_down(
    digest_config, app_settings, db, mock_digest_output
):
    from src.pipeline import add_compare_variants

    digest_config.llm.compare_models = ["gemma3:12b"]
    await _store_issue(db, mock_digest_output)
    with (
        patch("src.pipeline.server_up", AsyncMock(return_value=False)),
        patch("src.pipeline.rewrite_with_model", AsyncMock()) as rewrite,
    ):
        await add_compare_variants("test-digest", 1, digest_config, app_settings, db)
    rewrite.assert_not_awaited()


async def test_compare_variants_store_en_and_translation_of_own_text(
    digest_config, app_settings, db, mock_digest_output
):
    import json

    from src.pipeline import add_compare_variants

    digest_config.llm.compare_models = ["gemma3:12b"]
    digest_config.translations = ["cs"]
    await _store_issue(db, mock_digest_output)
    local = mock_digest_output.model_copy(deep=True)
    local.intro = "Local intro."
    translated = local.model_copy(deep=True)
    translated.intro = "Lokální úvod."

    with (
        patch("src.pipeline.server_up", AsyncMock(return_value=True)),
        patch("src.pipeline.available_memory_gb", return_value=20.0),
        patch("src.pipeline.loaded_models_gb", AsyncMock(return_value=0.0)),
        patch("src.pipeline.enrich_with_fulltext", AsyncMock()),
        patch("src.pipeline.rewrite_with_model", AsyncMock(return_value=local)),
        patch("src.pipeline.translate_digest", AsyncMock(return_value=translated)) as tr,
    ):
        await add_compare_variants("test-digest", 1, digest_config, app_settings, db)

    rows = await db.execute_fetchall("SELECT translations FROM digests")
    variants = json.loads(rows[0]["translations"])
    assert variants["en@gemma3:12b"]["intro"] == "Local intro."
    assert variants["cs@gemma3:12b"]["intro"] == "Lokální úvod."
    assert tr.await_args.args[0].intro == "Local intro."  # translates its own variant


async def test_compare_variants_skipped_when_memory_is_short(
    digest_config, app_settings, db, mock_digest_output
):
    from src.pipeline import add_compare_variants

    digest_config.llm.compare_models = ["gemma3:12b"]
    await _store_issue(db, mock_digest_output)
    with (
        patch("src.pipeline.server_up", AsyncMock(return_value=True)),
        patch("src.pipeline.available_memory_gb", return_value=6.0),
        patch("src.pipeline.loaded_models_gb", AsyncMock(return_value=3.3)),
        patch("src.pipeline.rewrite_with_model", AsyncMock()) as rewrite,
    ):
        await add_compare_variants("test-digest", 1, digest_config, app_settings, db)
    rewrite.assert_not_awaited()
