import logging
from datetime import UTC, datetime, timedelta

from src.config import AppSettings, DigestConfig
from src.db.database import Database
from src.fetchers.hackernews import HackerNewsFetcher
from src.fetchers.rss import RSSFetcher
from src.models import RawItem
from src.processing.aggregator import aggregate
from src.processing.llm import make_client
from src.processing.synthesizer import synthesize
from src.processing.triage import triage_items

logger = logging.getLogger(__name__)

PERIOD = timedelta(days=7)


async def fetch_all(digest_config: DigestConfig, settings: AppSettings) -> list[RawItem]:
    """Fetch items from every source configured for a digest."""
    since = datetime.now(UTC) - PERIOD
    sources = digest_config.sources
    items: list[RawItem] = []

    if sources.hackernews is not None:
        items += await HackerNewsFetcher(
            min_points=sources.hackernews.min_points,
            hits_per_page=sources.hackernews.hits_per_page,
            searches=sources.hackernews.searches,
        ).fetch(since)

    if sources.rss.feeds:
        items += await RSSFetcher(feeds=sources.rss.feeds, user_agent=settings.user_agent).fetch(
            since
        )

    return items


async def run_digest_pipeline(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
) -> int | None:
    """Run the full pipeline for a single digest. Returns the new digest number."""
    logger.info("=== Starting pipeline for digest '%s' ===", digest_id)

    # 1. Fetch from all sources
    all_items = await fetch_all(digest_config, settings)
    if not all_items:
        logger.warning("No items fetched for '%s', aborting pipeline", digest_id)
        return None

    # 2. Aggregate and deduplicate
    aggregated = await aggregate(all_items, db)

    # 3. Triage — score relevance across ALL sources, then cap for synthesis.
    # RSS items have no community score, so they compete on relevance here.
    client = make_client(settings)
    llm = digest_config.llm
    candidates = aggregated
    if llm.triage_prompt_file:
        candidates = await triage_items(
            items=aggregated,
            prompt_file=llm.triage_prompt_file,
            client=client,
            model=llm.triage_model or settings.llm_model,
            min_relevance=llm.triage_min_relevance,
            min_pass=llm.triage_min_pass,
        )
    candidates = candidates[: digest_config.max_items * 4]

    # 4. Synthesize with LLM
    digest_output = await synthesize(
        items=candidates,
        system_prompt_file=llm.system_prompt_file,
        client=client,
        model=settings.llm_model,
    )
    digest_output.meta.items_fetched = len(all_items)
    digest_output.meta.sources_processed = len({i.source_name for i in all_items})

    # 5. Store digest with the next number
    rows = await db.execute_fetchall(
        "SELECT COALESCE(MAX(number), 0) AS max_num FROM digests WHERE digest_type = ?",
        (digest_id,),
    )
    number = rows[0]["max_num"] + 1
    now = datetime.now(UTC)
    await db.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            digest_id,
            number,
            (now - PERIOD).strftime("%Y-%m-%d"),
            now.strftime("%Y-%m-%d"),
            digest_output.intro,
            digest_output.model_dump_json(),
            settings.llm_model,
            len(all_items),
            digest_output.meta.items_selected,
            now.isoformat(),
            now.isoformat(),
        ),
    )

    logger.info(
        "=== Pipeline complete for '%s' #%d: %d items fetched, %d selected ===",
        digest_id,
        number,
        len(all_items),
        digest_output.meta.items_selected,
    )
    return number
