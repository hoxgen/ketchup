#!/usr/bin/env python3
"""Manual test script for fetchers. Run: python scripts/test_fetch.py --source reddit"""

import argparse
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import AppSettings, load_digest_configs

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Test data fetchers")
    parser.add_argument("--source", choices=["reddit", "hackernews", "rss", "all"], default="all")
    parser.add_argument("--digest", default="ux-tech", help="Digest ID from config.yaml")
    args = parser.parse_args()

    settings = AppSettings()
    configs = load_digest_configs(Path("config.yaml"))

    if args.digest not in configs:
        logger.error("Digest '%s' not found in config.yaml", args.digest)
        return

    digest = configs[args.digest]
    since = datetime.now(timezone.utc) - timedelta(days=7)

    if args.source in ("reddit", "all"):
        from src.fetchers.reddit import RedditFetcher

        fetcher = RedditFetcher(
            subreddits=digest.sources.reddit.subreddits,
            user_agent=settings.reddit_user_agent,
            fetch_limit=digest.sources.reddit.fetch_limit,
            timeframe=digest.sources.reddit.timeframe,
        )
        items = await fetcher.fetch(since)
        logger.info("Reddit: %d items", len(items))
        for item in items[:3]:
            logger.info("  [%d pts] %s", item.score or 0, item.title)

    if args.source in ("hackernews", "all"):
        from src.fetchers.hackernews import HackerNewsFetcher

        fetcher = HackerNewsFetcher(
            min_points=digest.sources.hackernews.min_points,
            hits_per_page=digest.sources.hackernews.hits_per_page,
        )
        items = await fetcher.fetch(since)
        logger.info("HN: %d items", len(items))
        for item in items[:3]:
            logger.info("  [%d pts] %s", item.score or 0, item.title)

    if args.source in ("rss", "all"):
        from src.fetchers.rss import RSSFetcher

        fetcher = RSSFetcher(feeds=digest.sources.rss.feeds)
        items = await fetcher.fetch(since)
        logger.info("RSS: %d items", len(items))
        for item in items[:3]:
            logger.info("  %s", item.title)


if __name__ == "__main__":
    asyncio.run(main())
