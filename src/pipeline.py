import json
import logging
from collections import Counter
from datetime import UTC, datetime, timedelta

from openai import AsyncOpenAI

from src.config import AbstractsConfig, AppSettings, DigestConfig
from src.db.database import Database
from src.fetchers.bluesky import BlueskyFetcher
from src.fetchers.hackernews import HackerNewsFetcher
from src.fetchers.reddit import RedditFetcher
from src.fetchers.rss import RSSFetcher
from src.fetchers.x import XFetcher
from src.models import DigestOutput, RawItem
from src.processing.abstracts import (
    add_abstracts,
    available_memory_gb,
    loaded_models_gb,
    server_up,
)
from src.processing.aggregator import aggregate
from src.processing.fulltext import enrich_with_fulltext
from src.processing.llm import make_client
from src.processing.local_variant import rewrite_with_model
from src.processing.synthesizer import synthesize
from src.processing.translator import translate_digest
from src.processing.triage import triage_items
from src.processing.url_normalizer import normalize_url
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


def row_to_item(row: dict) -> RawItem | None:
    """RawItem from an items row; None for a malformed row."""
    try:
        meta = json.loads(row["metadata"] or "{}")
        published_at = datetime.fromisoformat(row["published_at"]) if row["published_at"] else None
    except (ValueError, TypeError):
        logger.warning("Skipping malformed item %s", row["external_id"])
        return None
    primary = (meta.get("sources") or [{}])[0]
    return RawItem(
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

    items = [it for row in rows if (it := row_to_item(row))]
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
    meta.abstracts_by = llm.abstracts.model if llm.abstracts else None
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
    await add_compare_variants(digest_id, number, digest_config, settings, db)
    return number


# --- Model variants: the same issue written by another model, for comparison in the UI ---


async def _items_for(db: Database, urls: list[str]) -> list[RawItem]:
    out, seen = [], set()
    for url in urls:
        norm = normalize_url(url)
        if norm in seen:
            continue
        seen.add(norm)
        rows = await db.execute_fetchall("SELECT * FROM items WHERE normalized_url = ?", (norm,))
        if rows and (item := row_to_item(rows[0])):
            out.append(item)
    return out


async def _load_issue(db: Database, digest_id: str, number: int) -> tuple[DigestOutput, dict]:
    rows = await db.execute_fetchall(
        "SELECT content, translations FROM digests WHERE digest_type = ? AND number = ?",
        (digest_id, number),
    )
    if not rows:
        raise LookupError(f"Digest '{digest_id}' #{number} not found")
    return (
        DigestOutput.model_validate_json(rows[0]["content"]),
        json.loads(rows[0]["translations"] or "{}"),
    )


async def _store_variant(db: Database, digest_id: str, number: int, key: str, content) -> None:
    _, translations = await _load_issue(db, digest_id, number)  # fresh: others may have written
    translations[key] = content.model_dump(mode="json")
    await db.execute(
        "UPDATE digests SET translations = ? WHERE digest_type = ? AND number = ?",
        (json.dumps(translations), digest_id, number),
    )
    logger.info("Digest '%s' #%d: variant %s stored", digest_id, number, key)


def _local_config(digest_config: DigestConfig, model: str, base_url: str | None):
    base = digest_config.llm.abstracts or AbstractsConfig()
    return base.model_copy(update={"model": model, **({"base_url": base_url} if base_url else {})})


async def rewrite_variant(
    digest_id: str,
    number: int,
    model: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    base_url: str | None = None,
) -> None:
    """en@<model>: same selection and headlines, summaries and abstracts by the model."""
    digest, _ = await _load_issue(db, digest_id, number)
    sources_by_entry = {}
    for si, section in enumerate(digest.sections):
        for ii, item in enumerate(section.items):
            urls = [item.original_url] + [s.url for s in item.sources]
            sources_by_entry[f"s{si}.i{ii}"] = await _items_for(db, urls)
    for mi, mention in enumerate(digest.honorable_mentions):
        sources_by_entry[f"m{mi}"] = await _items_for(db, [mention.url])
    all_items = [it for items in sources_by_entry.values() for it in items]
    await enrich_with_fulltext(all_items, db, settings.user_agent)

    config = _local_config(digest_config, model, base_url)
    variant = await rewrite_with_model(digest, sources_by_entry, config)
    await _store_variant(db, digest_id, number, f"{digest_config.language}@{model}", variant)


async def translate_variant(
    digest_id: str,
    number: int,
    model: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    base_url: str | None = None,
    chunk_size: int = 12,
) -> None:
    """<lang>@<model>: the model's translation of its own variant (or of the original)."""
    digest, translations = await _load_issue(db, digest_id, number)
    own = translations.get(f"{digest_config.language}@{model}")
    if own:
        digest = DigestOutput.model_validate(own)
    client = (
        AsyncOpenAI(base_url=base_url, api_key="local", timeout=3600)
        if base_url
        else make_client(settings)
    )
    for lang in digest_config.translations:
        translated = await translate_digest(
            digest,
            lang,
            client,
            model=model,
            prompt_file=digest_config.llm.translate_prompt_file,
            chunk_size=chunk_size,
        )
        await _store_variant(db, digest_id, number, f"{lang}@{model}", translated)


async def add_compare_variants(
    digest_id: str, number: int, digest_config: DigestConfig, settings: AppSettings, db: Database
) -> None:
    """Variants by llm.compare_models (local, via Ollama). Runs after the issue is stored, so
    it is readable meanwhile; skipped when the local server is down; failures only log."""
    models = digest_config.llm.compare_models
    if not models:
        return
    config = digest_config.llm.abstracts or AbstractsConfig()
    if not await server_up(config.base_url):
        logger.warning("Compare variants skipped: local LLM at %s not reachable", config.base_url)
        return
    free = available_memory_gb() + await loaded_models_gb(config.base_url)
    if free < digest_config.llm.compare_min_memory_gb:
        logger.warning(
            "Compare variants skipped: %.1f GB memory free, %.1f GB needed",
            free,
            digest_config.llm.compare_min_memory_gb,
        )
        return
    for model in models:
        try:
            await rewrite_variant(
                digest_id, number, model, digest_config, settings, db, base_url=config.base_url
            )
            await translate_variant(
                digest_id, number, model, digest_config, settings, db, base_url=config.base_url
            )
        except Exception:
            logger.exception("Variant by %s for '%s' #%d failed", model, digest_id, number)
