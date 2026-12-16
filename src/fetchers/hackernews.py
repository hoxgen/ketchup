import logging
from datetime import UTC, datetime

import httpx

from src.config import HackerNewsSearchQuery
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

HN_ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"
HN_ITEM_URL = "https://news.ycombinator.com/item?id="


def _hit_to_raw_item(hit: dict, search: str | None = None) -> RawItem:
    object_id = hit.get("objectID", "")
    discussion_url = f"{HN_ITEM_URL}{object_id}"
    content_url = hit.get("url") or discussion_url
    published = datetime.fromtimestamp(hit.get("created_at_i", 0), tz=UTC)
    return RawItem(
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
        metadata={"search": search} if search else {},
    )


class HackerNewsFetcher(BaseFetcher):
    def __init__(
        self,
        min_points: int = 20,
        hits_per_page: int = 100,
        searches: list[HackerNewsSearchQuery] | None = None,
    ):
        self.min_points = min_points
        self.hits_per_page = hits_per_page
        self.searches = searches or []

    async def fetch(self, since: datetime) -> list[RawItem]:
        since_ts = int(since.timestamp())
        all_items: list[RawItem] = []

        # --- Top stories (existing behaviour) ---
        params = {
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={self.min_points}",
            "hitsPerPage": self.hits_per_page,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            return await self._fetch_all(client, params, since_ts, all_items)

    async def _fetch_all(
        self, client: httpx.AsyncClient, params: dict, since_ts: int, all_items: list[RawItem]
    ) -> list[RawItem]:
        try:
            response = await client.get(HN_ALGOLIA_URL, params=params)
            response.raise_for_status()
            for hit in response.json().get("hits", []):
                if (hit.get("points") or 0) >= self.min_points:
                    all_items.append(_hit_to_raw_item(hit))
            logger.info("HN top stories: %d items (min_points=%d)", len(all_items), self.min_points)
        except httpx.HTTPError as e:
            logger.warning("HN Algolia top-stories error: %s", e)

        # --- Keyword searches ---
        seen_ids = {item.external_id for item in all_items}
        for sq in self.searches:
            search_params = {
                "query": sq.query,
                "tags": "story",
                "numericFilters": f"created_at_i>{since_ts},points>={sq.min_points}",
                "hitsPerPage": 50,
            }
            try:
                resp = await client.get(HN_ALGOLIA_URL, params=search_params)
                resp.raise_for_status()
                hits = resp.json().get("hits", [])
                new = 0
                for hit in hits:
                    oid = hit.get("objectID", "")
                    if oid in seen_ids or (hit.get("points") or 0) < sq.min_points:
                        continue
                    seen_ids.add(oid)
                    all_items.append(_hit_to_raw_item(hit, search=sq.query))
                    new += 1
                logger.info(
                    "HN search '%s': %d new items (min_points=%d)", sq.query, new, sq.min_points
                )
            except httpx.HTTPError as e:
                logger.warning("HN Algolia search '%s' error: %s", sq.query, e)

        return all_items
