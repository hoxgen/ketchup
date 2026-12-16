import asyncio
import calendar
import logging
from datetime import UTC, datetime

import feedparser
import httpx

from src.config import RSSFeedConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem
from src.processing.fulltext import MIN_CHARS, html_to_text

logger = logging.getLogger(__name__)

MAX_CONCURRENT = 6
TIMEOUT = 20.0


class RSSFetcher(BaseFetcher):
    def __init__(self, feeds: list[RSSFeedConfig], user_agent: str = "ketchup/0.2"):
        self.feeds = feeds
        self.user_agent = user_agent

    async def fetch(self, since: datetime) -> list[RawItem]:
        sem = asyncio.Semaphore(MAX_CONCURRENT)
        async with httpx.AsyncClient(
            timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": self.user_agent}
        ) as client:

            async def one(feed_config: RSSFeedConfig) -> list[RawItem]:
                async with sem:
                    return await self._fetch_feed(client, feed_config, since)

            results = await asyncio.gather(*(one(f) for f in self.feeds))

        items = [item for feed_items in results for item in feed_items]
        logger.info("RSS: fetched %d items from %d feeds", len(items), len(self.feeds))
        return items

    async def _fetch_feed(
        self, client: httpx.AsyncClient, feed_config: RSSFeedConfig, since: datetime
    ) -> list[RawItem]:
        try:
            response = await client.get(feed_config.url)
            response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("RSS fetch failed for %s: %s", feed_config.name or feed_config.url, e)
            return []

        feed = feedparser.parse(response.content)
        if feed.bozo and not feed.entries:
            logger.warning(
                "RSS parse error for %s: %s",
                feed_config.url,
                getattr(feed, "bozo_exception", "unknown"),
            )
            return []

        feed_title = feed_config.name or feed.feed.get("title") or feed_config.url
        items: list[RawItem] = []

        for entry in feed.entries:
            published = self._parse_date(entry)
            if published and published < since:
                continue

            url = entry.get("link", "")
            if not url:
                continue

            items.append(
                RawItem(
                    source_type="rss",
                    source_name=feed_title,
                    external_id=entry.get("id", url),
                    url=url,
                    title=entry.get("title", ""),
                    author=entry.get("author"),
                    published_at=published,
                    snippet=entry.get("summary", "")[:500] or None,
                    content=self._full_content(entry),
                )
            )

        logger.info("RSS %s: %d items", feed_title, len(items))
        return items

    @staticmethod
    def _full_content(entry) -> str | None:
        """Article text when the feed ships it (content:encoded), else None."""
        html = max((c.get("value", "") for c in entry.get("content") or []), key=len, default="")
        text = html_to_text(html)
        return text if len(text) >= MIN_CHARS else None

    @staticmethod
    def _parse_date(entry) -> datetime | None:
        """Extract publication date from a feed entry."""
        for key in ("published_parsed", "updated_parsed"):
            parsed = entry.get(key)
            if parsed:
                return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)
        return None
