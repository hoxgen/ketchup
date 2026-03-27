import logging
from datetime import datetime, timezone

import httpx

from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

HN_ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"
HN_ITEM_URL = "https://news.ycombinator.com/item?id="


class HackerNewsFetcher(BaseFetcher):
    def __init__(self, min_points: int = 20, hits_per_page: int = 100):
        self.min_points = min_points
        self.hits_per_page = hits_per_page

    async def fetch(self, since: datetime) -> list[RawItem]:
        since_ts = int(since.timestamp())
        params = {
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={self.min_points}",
            "hitsPerPage": self.hits_per_page,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(HN_ALGOLIA_URL, params=params)
                response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("HN Algolia API error: %s", e)
            return []

        data = response.json()
        items: list[RawItem] = []

        for hit in data.get("hits", []):
            if hit.get("points", 0) < self.min_points:
                continue

            object_id = hit.get("objectID", "")
            discussion_url = f"{HN_ITEM_URL}{object_id}"
            content_url = hit.get("url") or discussion_url

            published = datetime.fromtimestamp(
                hit.get("created_at_i", 0), tz=timezone.utc
            )

            items.append(
                RawItem(
                    source_type="hackernews",
                    source_name="Hacker News",
                    external_id=object_id,
                    url=content_url,
                    title=hit.get("title", ""),
                    score=hit.get("points"),
                    comment_count=hit.get("num_comments"),
                    author=hit.get("author"),
                    published_at=published,
                    snippet=None,
                    discussion_url=discussion_url,
                )
            )

        logger.info("HN: fetched %d items (min_points=%d)", len(items), self.min_points)
        return items
