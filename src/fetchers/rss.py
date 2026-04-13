import calendar
import logging
from datetime import UTC, datetime

import feedparser

from src.config import RSSFeedConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)


class RSSFetcher(BaseFetcher):
    def __init__(self, feeds: list[RSSFeedConfig]):
        self.feeds = feeds

    async def fetch(self, since: datetime) -> list[RawItem]:
        items: list[RawItem] = []
        for feed_config in self.feeds:
            feed_items = self._fetch_feed(feed_config, since)
            items.extend(feed_items)
        logger.info("RSS: fetched %d items from %d feeds", len(items), len(self.feeds))
        return items

    def _fetch_feed(self, feed_config: RSSFeedConfig, since: datetime) -> list[RawItem]:
        feed = feedparser.parse(feed_config.url)

        if feed.bozo and not feed.entries:
            logger.warning(
                "RSS feed error for %s: %s",
                feed_config.url,
                getattr(feed, "bozo_exception", "unknown"),
            )
            return []

        feed_title = feed_config.name or getattr(feed.feed, "title", feed_config.url)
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
                    score=None,
                    comment_count=None,
                    author=entry.get("author"),
                    published_at=published,
                    snippet=entry.get("summary", "")[:500] or None,
                    discussion_url=None,
                )
            )

        logger.info("RSS %s: %d items", feed_title, len(items))
        return items

    @staticmethod
    def _parse_date(entry) -> datetime | None:
        """Extract publication date from a feed entry."""
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.published_parsed), tz=UTC)
        if hasattr(entry, "updated_parsed") and entry.updated_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.updated_parsed), tz=UTC)
        return None
