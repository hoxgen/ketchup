from datetime import UTC, datetime

import httpx
import pytest
import respx

from src.config import XSearchQuery, XSourceConfig
from src.fetchers.x import UserIDCache, XFetcher


@pytest.fixture
def tmp_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("src.fetchers.x.CACHE_DIR", tmp_path / "x_api")
    return tmp_path / "x_api"


@respx.mock
async def test_user_id_cache_resolves_and_persists(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "111", "username": "lukew", "name": "Luke W"},
                    {"id": "222", "username": "figma", "name": "Figma"},
                ]
            },
        )
    )
    cache = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids = await cache.resolve(client, ["lukew", "figma"], bearer_token="TOKEN")
    assert ids == {"lukew": "111", "figma": "222"}

    # Re-instantiate cache — no additional HTTP call, data comes from disk
    cache2 = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids2 = await cache2.resolve(client, ["lukew"], bearer_token="TOKEN")
    assert ids2 == {"lukew": "111"}
    assert len(respx.calls) == 1  # second call served from cache


def _tweet(
    tid: str,
    text: str,
    author_id: str = "111",
    likes: int = 42,
    replies: int = 3,
    retweets: int = 5,
):
    return {
        "id": tid,
        "text": text,
        "author_id": author_id,
        "created_at": "2026-04-14T10:00:00.000Z",
        "lang": "en",
        "public_metrics": {
            "like_count": likes,
            "reply_count": replies,
            "retweet_count": retweets,
            "quote_count": 0,
            "bookmark_count": 0,
            "impression_count": 1000,
        },
    }


@respx.mock
async def test_x_fetcher_timeline_maps_to_raw_items(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": "111", "username": "lukew", "name": "Luke W"}]}
        )
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [_tweet("T1", "On interaction design cost")],
                "includes": {"users": [{"id": "111", "username": "lukew", "name": "Luke W"}]},
            },
        )
    )

    cfg = XSourceConfig(
        enabled=True,
        handles=["lukew"],
        searches=[],
        max_tweets_per_handle=15,
        sleep_seconds_between_calls=0,
    )
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    assert len(items) == 1
    i = items[0]
    assert i.source_type == "x"
    assert i.source_name == "@lukew"
    assert i.external_id == "T1"
    assert i.url == "https://x.com/lukew/status/T1"
    assert i.title.startswith("On interaction design cost")
    assert i.score == 42
    assert i.comment_count == 3
    assert i.author == "@lukew"
    assert i.metadata["tweet_id"] == "T1"
    assert i.metadata["author_name"] == "Luke W"
    assert i.metadata["retweet_count"] == 5


@respx.mock
async def test_x_fetcher_search_returns_raw_items(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get("https://api.twitter.com/2/tweets/search/recent").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [_tweet("S1", "Thread on design tools", author_id="999")],
                "includes": {"users": [{"id": "999", "username": "designer", "name": "Des"}]},
            },
        )
    )

    cfg = XSourceConfig(
        enabled=True,
        handles=[],
        searches=[XSearchQuery(query='"design tools"', min_faves=10)],
        max_tweets_per_search=30,
        sleep_seconds_between_calls=0,
    )
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    assert len(items) == 1
    i = items[0]
    assert i.source_name == f"@{i.metadata['author_handle']}"
    assert i.metadata["search"] == '"design tools"'
    assert i.author == "@designer"
    assert i.external_id == "S1"
    # Verify query was properly built (search is the only call; handles=[] skips /users/by)
    # `min_faves:` is a premium operator, so we filter client-side; only lang filter is on the wire.
    search_call = next(c for c in respx.calls if "search/recent" in str(c.request.url))
    call_url = str(search_call.request.url)
    assert "lang%3Aen" in call_url or "lang:en" in call_url
    assert "min_faves" not in call_url


@respx.mock
async def test_x_fetcher_search_filters_min_faves_client_side(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get("https://api.twitter.com/2/tweets/search/recent").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    _tweet("KEEP", "high-like tweet", author_id="999", likes=50),
                    _tweet("DROP", "low-like tweet", author_id="999", likes=5),
                ],
                "includes": {"users": [{"id": "999", "username": "d", "name": "D"}]},
            },
        )
    )
    cfg = XSourceConfig(
        enabled=True,
        handles=[],
        searches=[XSearchQuery(query="design", min_faves=10)],
        sleep_seconds_between_calls=0,
    )
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert [i.external_id for i in items] == ["KEEP"]


@respx.mock
async def test_x_fetcher_user_id_cache_is_case_insensitive(tmp_cache_dir):
    # X returns usernames with original casing (e.g. "LukeW") while config may use lowercase.
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": "111", "username": "LukeW", "name": "Luke W"}]}
        )
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(200, json={"data": [_tweet("T1", "hi")]})
    )
    cfg = XSourceConfig(enabled=True, handles=["lukew"], searches=[], sleep_seconds_between_calls=0)
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert len(items) == 1
    assert items[0].source_name == "@lukew"


@respx.mock
async def test_x_fetcher_401_returns_empty(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": "111", "username": "lukew", "name": "X"}]}
        )
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(401, json={"error": "unauthorized"})
    )
    cfg = XSourceConfig(enabled=True, handles=["lukew"], searches=[], sleep_seconds_between_calls=0)
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []


@respx.mock
async def test_x_fetcher_one_failing_handle_does_not_abort(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "111", "username": "a", "name": "A"},
                    {"id": "222", "username": "b", "name": "B"},
                ]
            },
        )
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(429, json={"error": "rate limited"})
    )
    respx.get("https://api.twitter.com/2/users/222/tweets").mock(
        return_value=httpx.Response(200, json={"data": [_tweet("X1", "ok", author_id="222")]})
    )
    cfg = XSourceConfig(
        enabled=True, handles=["a", "b"], searches=[], sleep_seconds_between_calls=0
    )
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert len(items) == 1
    assert items[0].source_name == "@b"


async def test_x_fetcher_disabled_returns_empty(tmp_cache_dir):
    cfg = XSourceConfig(enabled=False, handles=["lukew"])
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []


async def test_x_fetcher_missing_token_returns_empty(tmp_cache_dir):
    cfg = XSourceConfig(enabled=True, handles=["lukew"])
    fetcher = XFetcher(cfg, bearer_token="", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []


@respx.mock
async def test_x_fetcher_caches_responses_within_ttl(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": "111", "username": "lukew", "name": "Luke W"}]}
        )
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(200, json={"data": [_tweet("T1", "hi")]})
    )

    cfg = XSourceConfig(
        enabled=True,
        handles=["lukew"],
        searches=[],
        sleep_seconds_between_calls=0,
        cache_ttl_hours=24,
    )

    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items1 = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    calls_after_first = len(respx.calls)

    fetcher2 = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items2 = await fetcher2.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    assert len(items1) == len(items2) == 1
    assert len(respx.calls) == calls_after_first


@respx.mock
async def test_search_start_time_stays_within_seven_days(tmp_path):
    from datetime import timedelta

    route = respx.get("https://api.twitter.com/2/tweets/search/recent").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    cfg = XSourceConfig(enabled=True, searches=[XSearchQuery(query="css")])
    fetcher = XFetcher(cfg, bearer_token="TOKEN", cache_dir=tmp_path)
    await fetcher.fetch(datetime.now(UTC) - timedelta(days=7, minutes=1))

    start = datetime.strptime(route.calls[0].request.url.params["start_time"], "%Y-%m-%dT%H:%M:%SZ")
    assert datetime.now(UTC) - start.replace(tzinfo=UTC) < timedelta(days=7)


def test_long_post_uses_note_tweet_text():
    from src.fetchers.x import _tweet_to_raw_item

    tweet = {
        "id": "1",
        "text": "short version…",
        "note_tweet": {"text": "the whole long post"},
        "created_at": "2026-12-15T10:00:00.000Z",
        "public_metrics": {"like_count": 5},
    }
    item = _tweet_to_raw_item(tweet, "lukew", "Luke")
    assert item.snippet == "the whole long post"


def test_tweet_text_is_unescaped():
    from src.fetchers.x import _tweet_to_raw_item

    tweet = {"id": "1", "text": "@nvidia &amp; friends", "created_at": "2026-12-15T10:00:00.000Z"}
    assert _tweet_to_raw_item(tweet, "rauchg", "G").snippet == "@nvidia & friends"
