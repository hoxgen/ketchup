import asyncio
import hashlib
import html
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from src.config import XSearchQuery, XSourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

X_API_BASE = "https://api.twitter.com/2"
SEARCH_MAX_AGE = timedelta(days=7) - timedelta(minutes=5)
CACHE_DIR = Path("data/cache/x_api")  # default; the pipeline passes settings.data_dir


class UserIDCache:
    """Persist username → user_id mapping to disk. Handles are case-insensitive."""

    def __init__(self, path: Path):
        self.path = path
        self._ids: dict[str, str] = {}
        if path.exists():
            try:
                raw = json.loads(path.read_text())
                self._ids = {k.lower(): v for k, v in raw.items()}
            except json.JSONDecodeError:
                logger.warning("X: corrupted user_ids cache, ignoring")

    async def resolve(
        self,
        client: httpx.AsyncClient,
        handles: list[str],
        bearer_token: str,
    ) -> dict[str, str]:
        missing = [h for h in handles if h.lower() not in self._ids]
        if missing:
            usernames = ",".join(missing)
            resp = await client.get(
                f"{X_API_BASE}/users/by",
                params={"usernames": usernames},
                headers={"Authorization": f"Bearer {bearer_token}"},
                timeout=15.0,
            )
            resp.raise_for_status()
            for user in resp.json().get("data", []):
                self._ids[user["username"].lower()] = user["id"]
            self._persist()
        return {h: self._ids[h.lower()] for h in handles if h.lower() in self._ids}

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._ids, indent=2))


def _cache_key(method: str, url: str, params: dict) -> str:
    key_src = f"{method}|{url}|{json.dumps(params, sort_keys=True)}"
    return hashlib.sha256(key_src.encode()).hexdigest()[:32]


class ResponseCache:
    """Disk-backed cache of X API JSON responses with TTL."""

    def __init__(self, root: Path, ttl_hours: int):
        self.root = root
        self.ttl = timedelta(hours=ttl_hours)

    def get(self, key: str) -> dict | None:
        path = self.root / f"{key}.json"
        if not path.exists():
            return None
        mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        if datetime.now(UTC) - mtime > self.ttl:
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    def set(self, key: str, data: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / f"{key}.json").write_text(json.dumps(data))


def _tweet_to_raw_item(
    tweet: dict,
    handle: str,
    author_name: str,
    source_name: str | None = None,
) -> RawItem:
    metrics = tweet.get("public_metrics", {})
    # Posts over 280 chars come truncated in `text`; the full text is in note_tweet.
    text = html.unescape((tweet.get("note_tweet") or {}).get("text") or tweet.get("text", ""))
    return RawItem(
        source_type="x",
        source_name=source_name or f"@{handle}",
        external_id=tweet["id"],
        url=f"https://x.com/{handle}/status/{tweet['id']}",
        title=text[:120],
        score=metrics.get("like_count", 0),
        comment_count=metrics.get("reply_count", 0),
        author=f"@{handle}",
        published_at=datetime.strptime(tweet["created_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(
            tzinfo=UTC
        ),
        snippet=text,
        metadata={
            "tweet_id": tweet["id"],
            "author_handle": handle,
            "author_name": author_name,
            "retweet_count": metrics.get("retweet_count", 0),
            "quote_count": metrics.get("quote_count", 0),
            "bookmark_count": metrics.get("bookmark_count", 0),
            "impression_count": metrics.get("impression_count", 0),
        },
    )


class XFetcher(BaseFetcher):
    def __init__(
        self,
        config: XSourceConfig,
        bearer_token: str,
        window_days: int = 7,
        cache_dir: Path | None = None,
    ):
        self.config = config
        self.bearer_token = bearer_token
        self.window_days = window_days
        self.cache_dir = cache_dir

    async def _cached_get(
        self,
        client: httpx.AsyncClient,
        url: str,
        params: dict,
        cache: ResponseCache,
    ) -> dict:
        key = _cache_key("GET", url, params)
        cached = cache.get(key)
        if cached is not None:
            return cached
        resp = await client.get(
            url,
            params=params,
            headers={"Authorization": f"Bearer {self.bearer_token}"},
        )
        resp.raise_for_status()
        data = resp.json()
        cache.set(key, data)
        return data

    async def _fetch_timeline(
        self,
        client: httpx.AsyncClient,
        handle: str,
        user_id: str,
        since: datetime,
        cache: ResponseCache,
    ) -> list[RawItem]:
        params = {
            "exclude": "replies,retweets",
            "max_results": str(self.config.max_tweets_per_handle),
            "start_time": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tweet.fields": "public_metrics,created_at,lang,note_tweet",
            "expansions": "author_id",
            "user.fields": "username,name",
        }
        try:
            payload = await self._cached_get(
                client, f"{X_API_BASE}/users/{user_id}/tweets", params, cache
            )
        except httpx.HTTPError as e:
            logger.warning("X timeline error for @%s: %s", handle, e)
            return []

        users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
        author_name = users.get(user_id, {}).get("name", handle)
        return [_tweet_to_raw_item(t, handle, author_name) for t in payload.get("data", [])]

    async def _fetch_search(
        self,
        client: httpx.AsyncClient,
        search: XSearchQuery,
        since: datetime,
        cache: ResponseCache,
    ) -> list[RawItem]:
        # `min_faves:` is a premium (Enterprise/Academic) operator; filter client-side instead.
        q = f"{search.query} lang:en -is:retweet -is:reply"
        # search/recent rejects start_time older than 7 days (400). `since` is computed at
        # the start of the run, so by now it may be a few seconds past that limit.
        since = max(since, datetime.now(UTC) - SEARCH_MAX_AGE)
        params = {
            "query": q,
            "max_results": str(self.config.max_tweets_per_search),
            "start_time": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tweet.fields": "public_metrics,created_at,lang,note_tweet",
            "expansions": "author_id",
            "user.fields": "username,name",
        }
        try:
            payload = await self._cached_get(
                client, f"{X_API_BASE}/tweets/search/recent", params, cache
            )
        except httpx.HTTPStatusError as e:
            logger.warning(
                "X search error for %r: %s %s",
                search.query,
                e.response.status_code,
                e.response.text[:300],
            )
            return []
        except httpx.HTTPError as e:
            logger.warning("X search error for %r: %s", search.query, e)
            return []

        users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
        items: list[RawItem] = []
        for tweet in payload.get("data", []):
            likes = tweet.get("public_metrics", {}).get("like_count", 0)
            if likes < search.min_faves:
                continue
            author = users.get(tweet["author_id"], {})
            handle = author.get("username", "unknown")
            name = author.get("name", handle)
            item = _tweet_to_raw_item(tweet, handle, name)
            item.metadata["search"] = search.query
            items.append(item)
        return items

    async def fetch(self, since: datetime) -> list[RawItem]:
        if not self.config.enabled:
            logger.info("X: disabled, skipping")
            return []
        if not self.bearer_token:
            logger.warning("X: X_API_BEARER_TOKEN missing, skipping")
            return []

        all_items: list[RawItem] = []
        cache_dir = self.cache_dir or CACHE_DIR
        cache_dir.mkdir(parents=True, exist_ok=True)
        response_cache = ResponseCache(cache_dir / "responses", self.config.cache_ttl_hours)

        async with httpx.AsyncClient(timeout=15.0) as client:
            cache = UserIDCache(cache_dir / "user_ids.json")
            try:
                user_ids = await cache.resolve(client, self.config.handles, self.bearer_token)
            except httpx.HTTPError as e:
                logger.warning("X: user lookup failed, skipping timelines: %s", e)
                user_ids = {}

            for handle in self.config.handles:
                if handle not in user_ids:
                    continue
                items = await self._fetch_timeline(
                    client, handle, user_ids[handle], since, response_cache
                )
                all_items.extend(items)
                if self.config.sleep_seconds_between_calls:
                    await asyncio.sleep(self.config.sleep_seconds_between_calls)

            for search in self.config.searches:
                items = await self._fetch_search(client, search, since, response_cache)
                all_items.extend(items)
                if self.config.sleep_seconds_between_calls:
                    await asyncio.sleep(self.config.sleep_seconds_between_calls)

        logger.info(
            "X: fetched %d tweets from %d handles and %d searches",
            len(all_items),
            len(user_ids),
            len(self.config.searches),
        )
        return all_items
