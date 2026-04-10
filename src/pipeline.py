import logging
from datetime import UTC, datetime, timedelta

from src.config import AppSettings, DigestConfig
from src.db.database import Database
from src.fetchers.hackernews import HackerNewsFetcher
from src.fetchers.medium import MediumFetcher
from src.fetchers.perplexity import PerplexityFetcher
from src.fetchers.reddit import RedditFetcher
from src.fetchers.rss import RSSFetcher
from src.models import RawItem
from src.processing.aggregator import aggregate
from src.processing.synthesizer import synthesize
from src.processing.triage import triage_items
from src.publishing.html_generator import generate_static_html

logger = logging.getLogger(__name__)


async def run_digest_pipeline(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
) -> None:
    """Run the full pipeline for a single digest."""
    logger.info("=== Starting pipeline for digest '%s' ===", digest_id)
    since = datetime.now(UTC) - timedelta(days=7)

    # 1. Fetch from all sources
    all_items: list[RawItem] = []

    if digest_config.sources.reddit.subreddits:
        fetcher = RedditFetcher(
            subreddits=digest_config.sources.reddit.subreddits,
            user_agent=settings.reddit_user_agent,
            fetch_limit=digest_config.sources.reddit.fetch_limit,
            timeframe=digest_config.sources.reddit.timeframe,
        )
        items = await fetcher.fetch(since)
        all_items.extend(items)

    if digest_config.sources.hackernews is not None:
        fetcher = HackerNewsFetcher(
            min_points=digest_config.sources.hackernews.min_points,
            hits_per_page=digest_config.sources.hackernews.hits_per_page,
            searches=digest_config.sources.hackernews.searches,
        )
        items = await fetcher.fetch(since)
        all_items.extend(items)

    if digest_config.sources.rss.feeds:
        fetcher = RSSFetcher(feeds=digest_config.sources.rss.feeds)
        items = await fetcher.fetch(since)
        all_items.extend(items)

    if digest_config.sources.medium is not None and digest_config.sources.medium.feeds:
        fetcher = MediumFetcher(config=digest_config.sources.medium)
        items = await fetcher.fetch(since)
        all_items.extend(items)

    if digest_config.sources.perplexity is not None and digest_config.sources.perplexity.queries:
        fetcher = PerplexityFetcher(
            api_key=settings.perplexity_api_key,
            queries=digest_config.sources.perplexity.queries,
            model=digest_config.sources.perplexity.model,
            max_items_per_query=digest_config.sources.perplexity.max_items_per_query,
        )
        items = await fetcher.fetch(since)
        all_items.extend(items)

    if not all_items:
        logger.warning("No items fetched for '%s', aborting pipeline", digest_id)
        return

    # 2. Aggregate and deduplicate
    aggregated = await aggregate(all_items, db)

    # 3. Triage — score relevance across ALL sources, then cap for synthesis
    # Pass all aggregated items so RSS/Medium (score=None) compete on relevance, not community score
    if digest_config.llm.triage_prompt_file:
        items_for_llm = await triage_items(
            items=aggregated,
            prompt_file=digest_config.llm.triage_prompt_file,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            min_relevance=digest_config.llm.triage_min_relevance,
            min_pass=digest_config.llm.triage_min_pass,
        )
        # Cap at 4x max_items for synthesis
        items_for_llm = items_for_llm[: digest_config.max_items * 4]
    else:
        items_for_llm = aggregated[: digest_config.max_items * 4]

    # 4. Synthesize with LLM
    digest_output = await synthesize(
        items=items_for_llm,
        system_prompt_file=digest_config.llm.system_prompt_file,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
    )

    # 5. Determine next digest number
    rows = await db.execute_fetchall(
        "SELECT COALESCE(MAX(number), 0) as max_num FROM digests WHERE digest_type = ?",
        (digest_id,),
    )
    next_number = rows[0]["max_num"] + 1

    # 6. Store digest to DB
    now = datetime.now(UTC)
    await db.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            digest_id,
            next_number,
            (now - timedelta(days=7)).strftime("%Y-%m-%d"),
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

    # 7. Generate static HTML
    digest_row = {
        "digest_type": digest_id,
        "number": next_number,
        "period_start": (now - timedelta(days=7)).strftime("%Y-%m-%d"),
        "period_end": now.strftime("%Y-%m-%d"),
        "content": digest_output.model_dump(),
    }
    output_path = generate_static_html(digest_row, settings.digest_output_dir)

    logger.info(
        "=== Pipeline complete for '%s' #%d: %d items fetched, %d selected, HTML at %s ===",
        digest_id,
        next_number,
        len(all_items),
        digest_output.meta.items_selected,
        output_path,
    )
