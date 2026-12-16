from datetime import UTC, datetime

import httpx
import respx

from src.config import SubredditConfig
from src.fetchers.reddit import RedditFetcher, reddit_timeframe_for_window


def _mock_oauth_token():
    respx.post("https://www.reddit.com/api/v1/access_token").mock(
        return_value=httpx.Response(200, json={"access_token": "tok123", "expires_in": 86400})
    )


def test_reddit_timeframe_mapping():
    assert reddit_timeframe_for_window(1) == "week"
    assert reddit_timeframe_for_window(7) == "week"
    assert reddit_timeframe_for_window(8) == "month"
    assert reddit_timeframe_for_window(30) == "month"
    assert reddit_timeframe_for_window(31) == "year"
    assert reddit_timeframe_for_window(90) == "year"


@respx.mock
async def test_reddit_fetcher_returns_raw_items(reddit_response_data):
    _mock_oauth_token()
    respx.get("https://oauth.reddit.com/r/webdev/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=10)],
        user_agent="test/0.1",
        client_id="cid",
        client_secret="csec",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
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
    _mock_oauth_token()
    respx.get("https://oauth.reddit.com/r/webdev/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        client_id="cid",
        client_secret="csec",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
    items = await fetcher.fetch(since)

    self_post = [i for i in items if i.external_id == "def456"][0]
    assert "reddit.com" in self_post.url


@respx.mock
async def test_reddit_fetcher_handles_api_error():
    _mock_oauth_token()
    respx.get("https://oauth.reddit.com/r/webdev/top").mock(return_value=httpx.Response(503))

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        client_id="cid",
        client_secret="csec",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
    items = await fetcher.fetch(since)

    assert items == []


@respx.mock
async def test_reddit_fetcher_multiple_subreddits(reddit_response_data):
    _mock_oauth_token()
    respx.get("https://oauth.reddit.com/r/webdev/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )
    respx.get("https://oauth.reddit.com/r/javascript/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[
            SubredditConfig(name="r/webdev", min_score=10),
            SubredditConfig(name="r/javascript", min_score=10),
        ],
        user_agent="test/0.1",
        client_id="cid",
        client_secret="csec",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
    items = await fetcher.fetch(since)

    assert len(items) == 2
    sources = {i.source_name for i in items}
    assert sources == {"r/webdev", "r/javascript"}


async def test_reddit_fetcher_missing_credentials_returns_empty():
    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        client_id="",
        client_secret="",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
    items = await fetcher.fetch(since)
    assert items == []


@respx.mock
async def test_reddit_fetcher_token_cached_across_subreddits(reddit_response_data):
    token_route = respx.post("https://www.reddit.com/api/v1/access_token").mock(
        return_value=httpx.Response(200, json={"access_token": "tok123", "expires_in": 86400})
    )
    respx.get("https://oauth.reddit.com/r/webdev/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )
    respx.get("https://oauth.reddit.com/r/javascript/top").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[
            SubredditConfig(name="r/webdev", min_score=0),
            SubredditConfig(name="r/javascript", min_score=0),
        ],
        user_agent="test/0.1",
        client_id="cid",
        client_secret="csec",
        fetch_limit=50,
        window_days=7,
    )
    since = datetime(2026, 3, 20, tzinfo=UTC)
    await fetcher.fetch(since)

    # Token fetched exactly once, then cached
    assert token_route.call_count == 1
