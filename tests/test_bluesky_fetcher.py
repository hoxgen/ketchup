from datetime import UTC, datetime

import httpx
import respx

from src.config import BlueskySourceConfig
from src.fetchers.bluesky import API, BlueskyFetcher


def _post(rkey: str, created: str, likes: int = 5, text: str = "hello") -> dict:
    return {
        "uri": f"at://did:plc:abc/app.bsky.feed.post/{rkey}",
        "author": {"handle": "bradfrost.com", "displayName": "Brad Frost"},
        "record": {"text": text, "createdAt": created},
        "likeCount": likes,
        "replyCount": 2,
        "repostCount": 3,
    }


@respx.mock
async def test_maps_posts_and_skips_reposts_and_old():
    respx.get(API).mock(
        return_value=httpx.Response(
            200,
            json={
                "feed": [
                    {"post": _post("new", "2026-12-15T10:00:00.000Z", text="Design systems!")},
                    {
                        "post": _post("rp", "2026-12-15T11:00:00.000Z"),
                        "reason": {"$type": "repost"},
                    },
                    {"post": _post("old", "2026-11-01T10:00:00.000Z")},
                ]
            },
        )
    )
    fetcher = BlueskyFetcher(BlueskySourceConfig(handles=["bradfrost.com"]))
    items = await fetcher.fetch(datetime(2026, 12, 9, tzinfo=UTC))

    assert len(items) == 1
    item = items[0]
    assert item.source_type == "bluesky"
    assert item.url == "https://bsky.app/profile/bradfrost.com/post/new"
    assert item.snippet == "Design systems!"
    assert item.score == 5
    assert item.metadata["author_name"] == "Brad Frost"
    assert item.metadata["retweet_count"] == 3


@respx.mock
async def test_failing_handle_does_not_stop_others():
    respx.get(API, params={"actor": "gone.example"}).mock(return_value=httpx.Response(400))
    respx.get(API, params={"actor": "bradfrost.com"}).mock(
        return_value=httpx.Response(
            200, json={"feed": [{"post": _post("a", "2026-12-15T10:00:00Z")}]}
        )
    )
    fetcher = BlueskyFetcher(BlueskySourceConfig(handles=["gone.example", "bradfrost.com"]))
    items = await fetcher.fetch(datetime(2026, 12, 9, tzinfo=UTC))
    assert len(items) == 1
