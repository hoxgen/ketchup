import logging
from datetime import UTC, datetime

import httpx

from src.config import SubredditConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

REDDIT_OAUTH_BASE = "https://oauth.reddit.com"
REDDIT_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
REDDIT_PUBLIC_BASE = "https://www.reddit.com"


def reddit_timeframe_for_window(window_days: int) -> str:
    """Map integer window_days to the nearest-wider Reddit t= bucket.

    Reddit's API only accepts: hour | day | week | month | year | all.
    The local `published_at > since` filter trims to the exact window.
    """
    if window_days <= 7:
        return "week"
    if window_days <= 30:
        return "month"
    return "year"


class RedditFetcher(BaseFetcher):
    def __init__(
        self,
        subreddits: list[SubredditConfig],
        user_agent: str,
        client_id: str,
        client_secret: str,
        fetch_limit: int = 50,
        window_days: int = 7,
    ):
        self.subreddits = subreddits
        self.user_agent = user_agent
        self.client_id = client_id
        self.client_secret = client_secret
        self.fetch_limit = fetch_limit
        self.timeframe = reddit_timeframe_for_window(window_days)
        self._token: str | None = None

    async def fetch(self, since: datetime) -> list[RawItem]:
        if not self.client_id or not self.client_secret:
            logger.warning(
                "Reddit: REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET not set — skipping Reddit fetch"
            )
            return []

        items: list[RawItem] = []
        async with httpx.AsyncClient(
            headers={"User-Agent": self.user_agent}, timeout=10.0
        ) as client:
            try:
                token = await self._get_token(client)
            except httpx.HTTPError as e:
                logger.error("Reddit OAuth token fetch failed: %s", e)
                return []

            for sub_config in self.subreddits:
                sub_items = await self._fetch_subreddit(client, sub_config, since, token)
                items.extend(sub_items)

        logger.info("Reddit: fetched %d items from %d subreddits", len(items), len(self.subreddits))
        return items

    async def _get_token(self, client: httpx.AsyncClient) -> str:
        if self._token:
            return self._token
        response = await client.post(
            REDDIT_TOKEN_URL,
            auth=(self.client_id, self.client_secret),
            data={"grant_type": "client_credentials"},
        )
        response.raise_for_status()
        self._token = response.json()["access_token"]
        return self._token

    async def _fetch_subreddit(
        self,
        client: httpx.AsyncClient,
        sub_config: SubredditConfig,
        since: datetime,
        token: str,
    ) -> list[RawItem]:
        subreddit = sub_config.name.removeprefix("r/")
        url = f"{REDDIT_OAUTH_BASE}/r/{subreddit}/top"
        params = {"t": self.timeframe, "limit": self.fetch_limit, "raw_json": 1}
        headers = {"Authorization": f"Bearer {token}"}

        try:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Reddit API error for %s: %s", sub_config.name, e)
            return []

        data = response.json()
        items: list[RawItem] = []

        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            score = post.get("score", 0)

            if score < sub_config.min_score:
                continue

            created_utc = post.get("created_utc", 0)
            published = datetime.fromtimestamp(created_utc, tz=UTC)

            if published < since:
                continue

            permalink = post.get("permalink", "")
            discussion_url = f"{REDDIT_PUBLIC_BASE}{permalink}" if permalink else None
            is_self = post.get("is_self", False)
            content_url = post.get("url", "")

            if is_self or "reddit.com" in content_url:
                content_url = discussion_url or content_url

            items.append(
                RawItem(
                    source_type="reddit",
                    source_name=sub_config.name,
                    external_id=post.get("id", ""),
                    url=content_url,
                    title=post.get("title", ""),
                    score=score,
                    comment_count=post.get("num_comments", 0),
                    author=post.get("author"),
                    published_at=published,
                    snippet=post.get("selftext", "")[:500] or None,
                    discussion_url=discussion_url,
                    metadata={"subreddit": sub_config.name},
                )
            )

        logger.info(
            "Reddit %s: %d items (min_score=%d)",
            sub_config.name,
            len(items),
            sub_config.min_score,
        )
        return items
