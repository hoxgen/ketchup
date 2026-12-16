"""Bluesky posts of selected people via the public AppView API (no account, no cost)."""

import asyncio
import logging
from datetime import datetime

import httpx

from src.config import BlueskySourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

API = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
MAX_CONCURRENT = 4


def post_to_raw_item(post: dict) -> RawItem:
    author = post.get("author", {})
    handle = author.get("handle", "unknown")
    record = post.get("record", {})
    text = record.get("text", "")
    rkey = post.get("uri", "").rsplit("/", 1)[-1]
    return RawItem(
        source_type="bluesky",
        source_name=f"@{handle}",
        external_id=post.get("uri", ""),
        url=f"https://bsky.app/profile/{handle}/post/{rkey}",
        title=text[:120],
        score=post.get("likeCount", 0),
        comment_count=post.get("replyCount", 0),
        author=f"@{handle}",
        published_at=datetime.fromisoformat(record["createdAt"].replace("Z", "+00:00")),
        snippet=text,
        metadata={
            "author_handle": handle,
            "author_name": author.get("displayName") or "",
            "retweet_count": post.get("repostCount", 0),
            "quote_count": post.get("quoteCount", 0),
        },
    )


class BlueskyFetcher(BaseFetcher):
    def __init__(self, config: BlueskySourceConfig, user_agent: str = "ketchup/0.2"):
        self.config = config
        self.user_agent = user_agent

    async def _fetch_handle(
        self, client: httpx.AsyncClient, handle: str, since: datetime
    ) -> list[RawItem]:
        try:
            resp = await client.get(
                API,
                params={
                    "actor": handle,
                    "limit": self.config.max_posts_per_handle,
                    "filter": "posts_no_replies",
                },
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Bluesky: feed of %s failed: %s", handle, e)
            return []

        items = []
        for entry in resp.json().get("feed", []):
            if "reason" in entry:  # repost of someone else's post
                continue
            post = entry.get("post", {})
            try:
                item = post_to_raw_item(post)
            except (KeyError, ValueError):
                continue
            if item.published_at and item.published_at < since:
                continue
            if (item.score or 0) < self.config.min_likes:
                continue
            items.append(item)
        return items

    async def fetch(self, since: datetime) -> list[RawItem]:
        sem = asyncio.Semaphore(MAX_CONCURRENT)
        async with httpx.AsyncClient(
            timeout=15.0, headers={"User-Agent": self.user_agent}
        ) as client:

            async def one(handle: str) -> list[RawItem]:
                async with sem:
                    return await self._fetch_handle(client, handle, since)

            results = await asyncio.gather(*(one(h) for h in self.config.handles))
        items = [it for posts in results for it in posts]
        logger.info(
            "Bluesky: fetched %d posts from %d handles", len(items), len(self.config.handles)
        )
        return items
