import httpx
import respx
import pytest
from datetime import datetime, timezone

from src.fetchers.hackernews import HackerNewsFetcher


@respx.mock
async def test_hn_fetcher_returns_raw_items(hn_search_response_data):
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(200, json=hn_search_response_data)
    )

    fetcher = HackerNewsFetcher(min_points=20, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    # Only one item has points >= 20 (312 pts; the other has 8)
    assert len(items) == 1
    item = items[0]
    assert item.source_type == "hackernews"
    assert item.source_name == "Hacker News"
    assert item.title == "Show HN: A new approach to LLM fine-tuning"
    assert item.url == "https://example.com/llm-finetuning"
    assert item.score == 312
    assert item.comment_count == 145
    assert item.external_id == "99001"
    assert item.discussion_url == "https://news.ycombinator.com/item?id=99001"


@respx.mock
async def test_hn_fetcher_null_url_uses_discussion_url(hn_search_response_data):
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(200, json=hn_search_response_data)
    )

    fetcher = HackerNewsFetcher(min_points=0, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    ask_hn = [i for i in items if i.external_id == "99002"][0]
    assert "news.ycombinator.com" in ask_hn.url


@respx.mock
async def test_hn_fetcher_handles_api_error():
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(500)
    )

    fetcher = HackerNewsFetcher(min_points=20, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    assert items == []
