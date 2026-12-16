import json
import logging
from collections import Counter
from datetime import UTC, datetime, timedelta

from openai import AsyncOpenAI

from src.config import AppSettings, DigestConfig
from src.db.database import Database
from src.fetchers.bluesky import BlueskyFetcher
from src.fetchers.hackernews import HackerNewsFetcher
from src.fetchers.reddit import RedditFetcher
from src.fetchers.rss import RSSFetcher
from src.fetchers.x import XFetcher
from src.models import DigestOutput, RawItem
from src.processing.abstracts import add_abstracts
from src.processing.aggregator import aggregate
from src.processing.fulltext import enrich_with_fulltext
from src.processing.llm import make_client
from src.processing.synthesizer import synthesize
from src.processing.translator import translate_digest
from src.processing.triage import triage_items
from src.scheduler import mark_fetch_run

logger = logging.getLogger(__name__)


async def fetch_all(
    digest_config: DigestConfig, settings: AppSettings, window_days: int
) -> list[RawItem]:
    """Fetch items from every source configured for a digest. One failing source never
    stops the others."""
    since = datetime.now(UTC) - timedelta(days=window_days)
    sources = digest_config.sources
    fetchers = []

    if sources.reddit.subreddits:
        fetchers.append(
            RedditFetcher(
                subreddits=sources.reddit.subreddits,
                user_agent=settings.reddit_user_agent,
                client_id=settings.reddit_client_id,
                client_secret=settings.reddit_client_secret,
                fetch_limit=sources.reddit.fetch_limit,
                window_days=window_days,
            )
        )
    if sources.hackernews is not None:
        fetchers.append(
            HackerNewsFetcher(
                min_points=sources.hackernews.min_points,
                hits_per_page=sources.hackernews.hits_per_page,
                searches=sources.hackernews.searches,
            )
        )
    if sources.rss.feeds:
        fetchers.append(RSSFetcher(feeds=sources.rss.feeds, user_agent=settings.user_agent))
    if sources.x is not None and sources.x.enabled:
        fetchers.append(
            XFetcher(
                config=sources.x,
                bearer_token=settings.x_api_bearer_token,
                window_days=window_days,
                cache_dir=settings.data_dir / "cache" / "x_api",
            )
        )

    if sources.bluesky is not None and sources.bluesky.handles:
        fetchers.append(BlueskyFetcher(config=sources.bluesky, user_agent=settings.user_agent))

    items: list[RawItem] = []
    for fetcher in fetchers:
        try:
            items += await fetcher.fetch(since)
        except Exception:
            logger.exception("%s failed", type(fetcher).__name__)
    return items


async def fetch_for_digest(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    window_days: int,
) -> tuple[int, list[RawItem]]:
    """Fetch all sources, dedupe and persist to the items table.

    Returns (raw fetched count, aggregated items). Safe to call repeatedly: the unique
    index on items.normalized_url makes storing idempotent.
    """
    logger.info("=== Fetching for digest '%s' (window_days=%d) ===", digest_id, window_days)
    try:
        fetched = await fetch_all(digest_config, settings, window_days)
        aggregated = await aggregate(fetched, db) if fetched else []
        logger.info(
            "=== Fetch complete for '%s': %d fetched, %d unique ===",
            digest_id,
            len(fetched),
            len(aggregated),
        )
        return len(fetched), aggregated
    finally:
        # Mark the run even when it failed or was empty, so a broken source does not
        # trigger a refetch on every timer tick.
        await mark_fetch_run(digest_id, db)


async def load_recent_items(db: Database, window_days: int) -> list[RawItem]:
    """Items first stored within the window, from earlier daily fetches.

    Lets synthesis use items that upstream no longer returns (rotated HN search results,
    short RSS feeds, aged-out X timelines).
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
            published_at = (
                datetime.fromisoformat(row["published_at"]) if row["published_at"] else None
            )
        except (ValueError, TypeError):
            logger.warning("Skipping malformed item %s", row["external_id"])
            continue

        primary = (meta.get("sources") or [{}])[0]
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
                content=row["content"],
                abstract=row["abstract"],
                discussion_url=primary.get("discussion_url"),
                metadata=meta,
            )
        )
    return items


async def translate_all(
    digest: DigestOutput,
    digest_config: DigestConfig,
    settings: AppSettings,
    client: AsyncOpenAI,
) -> dict[str, dict]:
    """Translations of the digest, {lang: content}. A failed language is left out."""
    out = {}
    for lang in digest_config.translations:
        try:
            translated = await translate_digest(
                digest,
                lang,
                client,
                model=digest_config.llm.translate_model or settings.llm_model,
                prompt_file=digest_config.llm.translate_prompt_file,
            )
        except Exception:
            logger.exception("Translation to %s failed; the digest is stored without it", lang)
            continue
        out[lang] = translated.model_dump(mode="json")
    return out


async def run_digest_pipeline(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    window_days: int = 7,
) -> int | None:
    """Fetch, triage, synthesize and store one digest. Returns the new digest number."""
    logger.info("=== Starting pipeline for digest '%s' ===", digest_id)
    _, aggregated = await fetch_for_digest(digest_id, digest_config, settings, db, window_days)

    # Add items kept from earlier daily fetches. Done before the empty check, so a bad
    # fetch day (rate limit, outage) still produces a digest from the week's items.
    fresh_urls = {it.url for it in aggregated}
    from_db = [it for it in await load_recent_items(db, window_days) if it.url not in fresh_urls]
    pool = aggregated + from_db
    logger.info(
        "Pool: %d fresh + %d from DB (window=%dd)", len(aggregated), len(from_db), window_days
    )

    if not pool:
        logger.warning("No items for '%s', aborting pipeline", digest_id)
        return None

    # Triage scores relevance across all sources (RSS has no community score), then cap.
    client = make_client(settings)
    llm = digest_config.llm
    candidates = pool
    if llm.triage_prompt_file:
        candidates = await triage_items(
            items=pool,
            prompt_file=llm.triage_prompt_file,
            client=client,
            model=llm.triage_model or settings.llm_model,
            min_relevance=llm.triage_min_relevance,
            min_pass=llm.triage_min_pass,
        )
    candidates = candidates[: digest_config.max_items * 4]
    await enrich_with_fulltext(candidates, db, settings.user_agent)
    if llm.abstracts:
        await add_abstracts(candidates, db, llm.abstracts)

    digest_output = await synthesize(
        items=candidates,
        system_prompt_file=llm.system_prompt_file,
        client=client,
        model=settings.llm_model,
    )
    meta = digest_output.meta
    meta.items_fetched = len(pool)
    meta.sources_processed = len({i.source_name for i in pool})
    meta.items_by_source = dict(Counter(i.source_type for i in pool))
    translations = await translate_all(digest_output, digest_config, settings, client)

    rows = await db.execute_fetchall(
        "SELECT COALESCE(MAX(number), 0) AS max_num FROM digests WHERE digest_type = ?",
        (digest_id,),
    )
    number = rows[0]["max_num"] + 1
    now = datetime.now(UTC)
    await db.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           translations, llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            digest_id,
            number,
            (now - timedelta(days=window_days)).strftime("%Y-%m-%d"),
            now.strftime("%Y-%m-%d"),
            digest_output.intro,
            digest_output.model_dump_json(),
            json.dumps(translations) if translations else None,
            settings.llm_model,
            len(pool),
            meta.items_selected,
            now.isoformat(),
            now.isoformat(),
        ),
    )

    logger.info(
        "=== Pipeline complete for '%s' #%d: %d items in pool, %d selected ===",
        digest_id,
        number,
        len(pool),
        meta.items_selected,
    )
    return number
