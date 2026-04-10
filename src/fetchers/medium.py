import asyncio
import calendar
import logging
import re
from datetime import UTC, datetime

import feedparser
import httpx

from src.config import MediumFeedConfig, MediumSourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)


class MediumFetcher(BaseFetcher):
    def __init__(self, config: MediumSourceConfig):
        self.config = config

    async def fetch(self, since: datetime) -> list[RawItem]:
        items: list[RawItem] = []
        for feed_config in self.config.feeds:
            feed_items = self._parse_feed(feed_config, since)
            items.extend(feed_items)

        if self.config.fetch_claps and items:
            items = await self._enrich_with_claps(items)

        logger.info("Medium: fetched %d items from %d feeds", len(items), len(self.config.feeds))
        return items

    def _parse_feed(self, feed_config: MediumFeedConfig, since: datetime) -> list[RawItem]:
        feed = feedparser.parse(feed_config.url)

        if feed.bozo and not feed.entries:
            logger.warning("Medium feed error for %s: %s", feed_config.url,
                           getattr(feed, "bozo_exception", "unknown"))
            return []

        items: list[RawItem] = []
        for entry in feed.entries[: self.config.max_items_per_feed]:
            published = self._parse_date(entry)
            if published and published < since:
                continue
            url = entry.get("link", "")
            if not url:
                continue
            items.append(RawItem(
                source_type="medium",
                source_name=feed_config.name,
                external_id=entry.get("id", url),
                url=url,
                title=entry.get("title", ""),
                score=None,
                comment_count=None,
                author=entry.get("author"),
                published_at=published,
                snippet=entry.get("summary", "")[:500] or None,
                discussion_url=None,
            ))

        logger.info("Medium %s: %d items", feed_config.name, len(items))
        return items

    async def _enrich_with_claps(self, items: list[RawItem]) -> list[RawItem]:
        """Fetch each article page and extract clap count. Failures are non-fatal."""
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            for item in items:
                try:
                    response = await client.get(
                        item.url, headers={"User-Agent": "ketchup/0.1"}
                    )
                    claps = self._extract_clap_count(response.text)
                    if claps is not None:
                        item.score = claps
                        logger.debug("Medium claps for %s: %d", item.url, claps)
                except Exception as exc:
                    logger.warning("Failed to fetch claps for %s: %s", item.url, exc)
                await asyncio.sleep(0.5)

        return items

    @staticmethod
    def _extract_clap_count(html: str) -> int | None:
        match = re.search(r'"clapCount"\s*:\s*(\d+)', html)
        if match:
            return int(match.group(1))
        return None

    @staticmethod
    def _parse_date(entry) -> datetime | None:
        """Extract publication date from a feedparser entry."""
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.published_parsed), tz=UTC)
        if hasattr(entry, "updated_parsed") and entry.updated_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.updated_parsed), tz=UTC)
        return None
