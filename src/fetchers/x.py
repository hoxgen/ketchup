import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from src.config import XSourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

X_API_BASE = "https://api.twitter.com/2"
CACHE_DIR = Path("data/cache/x_api")


class UserIDCache:
    """Persist username → user_id mapping to disk."""

    def __init__(self, path: Path):
        self.path = path
        self._ids: dict[str, str] = {}
        if path.exists():
            try:
                self._ids = json.loads(path.read_text())
            except json.JSONDecodeError:
                logger.warning("X: corrupted user_ids cache, ignoring")

    async def resolve(
        self,
        client: httpx.AsyncClient,
        handles: list[str],
        bearer_token: str,
    ) -> dict[str, str]:
        missing = [h for h in handles if h not in self._ids]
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
                self._ids[user["username"]] = user["id"]
            self._persist()
        return {h: self._ids[h] for h in handles if h in self._ids}

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._ids, indent=2))


class XFetcher(BaseFetcher):
    def __init__(self, config: XSourceConfig, bearer_token: str, window_days: int = 7):
        self.config = config
        self.bearer_token = bearer_token
        self.window_days = window_days

    async def fetch(self, since: datetime) -> list[RawItem]:
        if not self.config.enabled:
            logger.info("X: disabled, skipping")
            return []
        if not self.bearer_token:
            logger.warning("X: X_API_BEARER_TOKEN missing, skipping")
            return []

        all_items: list[RawItem] = []
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        async with httpx.AsyncClient(timeout=15.0) as client:
            cache = UserIDCache(CACHE_DIR / "user_ids.json")
            user_ids = await cache.resolve(client, self.config.handles, self.bearer_token)
            # Timeline + search fetches implemented in subsequent tasks.

        logger.info(
            "X: fetched %d tweets from %d handles and %d searches",
            len(all_items), len(user_ids), len(self.config.searches),
        )
        return all_items
