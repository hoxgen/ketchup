import httpx
import respx
import pytest
from datetime import datetime, timezone

from src.fetchers.reddit import RedditFetcher
from src.config import SubredditConfig


@respx.mock
async def test_reddit_fetcher_returns_raw_items(reddit_response_data):
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=10)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    # Only one item passes min_score=10 (score=247, the other has score=5)
    assert len(items) == 1
    item = items[0]
    assert item.source_type == "reddit"
    assert item.source_name == "r/webdev"
    assert item.title == "New CSS feature just dropped"
    assert item.url == "https://example.com/css-feature"
    assert item.score == 247
    assert item.comment_count == 89
    assert item.external_id == "abc123"
    assert item.discussion_url == "https://www.reddit.com/r/webdev/comments/abc123/new_css_feature/"


@respx.mock
async def test_reddit_fetcher_self_post_uses_discussion_url(reddit_response_data):
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    self_post = [i for i in items if i.external_id == "def456"][0]
    assert "reddit.com" in self_post.url


@respx.mock
async def test_reddit_fetcher_handles_api_error():
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(503)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    assert items == []


@respx.mock
async def test_reddit_fetcher_multiple_subreddits(reddit_response_data):
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )
    respx.get("https://www.reddit.com/r/javascript/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[
            SubredditConfig(name="r/webdev", min_score=10),
            SubredditConfig(name="r/javascript", min_score=10),
        ],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    assert len(items) == 2
    sources = {i.source_name for i in items}
    assert sources == {"r/webdev", "r/javascript"}
