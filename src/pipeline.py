import json
import logging
from datetime import UTC, datetime, timedelta

from src.config import AppSettings, DigestConfig
from src.db.database import Database
from src.fetchers.hackernews import HackerNewsFetcher
from src.fetchers.medium import MediumFetcher
from src.fetchers.reddit import RedditFetcher
from src.fetchers.rss import RSSFetcher
from src.models import RawItem
from src.processing.aggregator import aggregate
from src.processing.synthesizer import synthesize
from src.processing.triage import triage_items
from src.publishing.html_generator import generate_static_html
from src.scheduler import mark_fetch_run

logger = logging.getLogger(__name__)


async def fetch_for_digest(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    window_days: int,
) -> list[RawItem]:
    """Fetch all configured sources for a digest, aggregate+dedupe, persist to DB.

    Returns the aggregated items (in-memory). Safe to call repeatedly — aggregator
    upserts idempotently thanks to the unique index on items.normalized_url.
    """
    logger.info("=== Fetching for digest '%s' (window_days=%d) ===", digest_id, window_days)
    since = datetime.now(UTC) - timedelta(days=window_days)

    all_items: list[RawItem] = []

    try:
        if digest_config.sources.reddit.subreddits:
            fetcher = RedditFetcher(
                subreddits=digest_config.sources.reddit.subreddits,
                user_agent=settings.reddit_user_agent,
                client_id=settings.reddit_client_id,
                client_secret=settings.reddit_client_secret,
                fetch_limit=digest_config.sources.reddit.fetch_limit,
                window_days=window_days,
            )
            all_items.extend(await fetcher.fetch(since))

        if digest_config.sources.hackernews is not None:
            fetcher = HackerNewsFetcher(
                min_points=digest_config.sources.hackernews.min_points,
                hits_per_page=digest_config.sources.hackernews.hits_per_page,
                searches=digest_config.sources.hackernews.searches,
            )
            all_items.extend(await fetcher.fetch(since))

        if digest_config.sources.rss.feeds:
            fetcher = RSSFetcher(feeds=digest_config.sources.rss.feeds)
            all_items.extend(await fetcher.fetch(since))

        if digest_config.sources.medium is not None and digest_config.sources.medium.feeds:
            fetcher = MediumFetcher(config=digest_config.sources.medium)
            all_items.extend(await fetcher.fetch(since))

        if digest_config.sources.x is not None and digest_config.sources.x.enabled:
            from src.fetchers.x import XFetcher

            fetcher = XFetcher(
                config=digest_config.sources.x,
                bearer_token=settings.x_api_bearer_token,
                window_days=window_days,
            )
            all_items.extend(await fetcher.fetch(since))

        if not all_items:
            logger.warning("No items fetched for '%s'", digest_id)
            return []

        aggregated = await aggregate(all_items, db)
        logger.info("=== Fetch complete for '%s': %d aggregated ===", digest_id, len(aggregated))
        return aggregated
    finally:
        # Mark the run unconditionally: quiet fetch days (zero items) and crashing
        # fetchers both still register, otherwise the 24h gate is defeated on every
        # server boot.
        await mark_fetch_run(digest_id, db)


async def _load_recent_items_from_db(db: Database, window_days: int) -> list[RawItem]:
    """Load items from DB whose fetched_at is within the last window_days.

    Used by synth to include items preserved in DB from earlier daily fetches
    but no longer returned by upstream APIs (e.g. HN search results that have
    rotated, X timeline items that have aged out).
    """
    since = (datetime.now(UTC) - timedelta(days=window_days)).isoformat()
    rows = await db.execute_fetchall(
        "SELECT * FROM items WHERE fetched_at >= ? ORDER BY score DESC NULLS LAST",
        (since,),
    )

    items: list[RawItem] = []
    for row in rows:
        try:
            meta = json.loads(row["metadata"] or "{}")
        except (ValueError, TypeError):
            logger.warning("Skipping item %s: malformed metadata", row["external_id"])
            continue

        sources = meta.get("sources") or []
        primary = sources[0] if sources else {}

        published_at = None
        if row["published_at"]:
            try:
                published_at = datetime.fromisoformat(row["published_at"])
            except ValueError:
                logger.warning(
                    "Skipping malformed published_at on item %s: %r",
                    row["external_id"],
                    row["published_at"],
                )

        items.append(
            RawItem(
                source_type=primary.get("source_type", "unknown"),
                source_name=primary.get("source_name", "unknown"),
                external_id=row["external_id"] or "",
                url=row["url"],
                title=row["title"],
                score=row["score"],
                comment_count=row["comment_count"],
                author=row["author"],
                published_at=published_at,
                snippet=row["snippet"],
                discussion_url=primary.get("discussion_url"),
                metadata=meta,
            )
        )
    return items


async def run_digest_pipeline(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    window_days: int = 7,
) -> None:
    """Run the full pipeline for a single digest: fetch + synth + publish."""
    logger.info("=== Starting pipeline for digest '%s' ===", digest_id)
    aggregated = await fetch_for_digest(digest_id, digest_config, settings, db, window_days)

    # Augment with items preserved in DB from earlier daily fetches. Done before
    # the empty-check so a fetch-day flop (rate limit, transient API error) still
    # lets synth run on DB content accumulated earlier in the window.
    db_items = await _load_recent_items_from_db(db, window_days)
    fresh_urls = {it.url for it in aggregated}
    added_from_db = [it for it in db_items if it.url not in fresh_urls]
    aggregated.extend(added_from_db)
    logger.info("Augmented with %d DB-only items (window=%dd)", len(added_from_db), window_days)

    if not aggregated:
        logger.warning("No items (fresh or DB) — aborting synth for '%s'", digest_id)
        return

    # 3. Triage — score relevance, cap for synth
    if digest_config.llm.triage_prompt_file:
        triage_model = digest_config.llm.triage_model or settings.llm_model
        items_for_llm = await triage_items(
            items=aggregated,
            prompt_file=digest_config.llm.triage_prompt_file,
            api_key=settings.llm_api_key,
            model=triage_model,
            min_relevance=digest_config.llm.triage_min_relevance,
            min_pass=digest_config.llm.triage_min_pass,
        )
        items_for_llm = items_for_llm[: digest_config.max_items * 4]
    else:
        items_for_llm = aggregated[: digest_config.max_items * 4]

    # 4. Synthesize
    digest_output = await synthesize(
        items=items_for_llm,
        system_prompt_file=digest_config.llm.system_prompt_file,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
    )

    # 5. Next digest number
    rows = await db.execute_fetchall(
        "SELECT COALESCE(MAX(number), 0) as max_num FROM digests WHERE digest_type = ?",
        (digest_id,),
    )
    next_number = rows[0]["max_num"] + 1

    # 6. Persist digest
    now = datetime.now(UTC)
    await db.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            digest_id,
            next_number,
            (now - timedelta(days=window_days)).strftime("%Y-%m-%d"),
            now.strftime("%Y-%m-%d"),
            digest_output.intro,
            digest_output.model_dump_json(),
            settings.llm_model,
            len(aggregated),
            digest_output.meta.items_selected,
            now.isoformat(),
            now.isoformat(),
        ),
    )

    # 7. Static HTML
    digest_row = {
        "digest_type": digest_id,
        "number": next_number,
        "period_start": (now - timedelta(days=window_days)).strftime("%Y-%m-%d"),
        "period_end": now.strftime("%Y-%m-%d"),
        "content": digest_output.model_dump(),
    }
    output_path = generate_static_html(digest_row, settings.digest_output_dir)

    logger.info(
        "=== Pipeline complete for '%s' #%d: %d items fetched, %d selected, HTML at %s ===",
        digest_id,
        next_number,
        len(aggregated),
        digest_output.meta.items_selected,
        output_path,
    )
