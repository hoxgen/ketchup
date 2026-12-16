from datetime import UTC, datetime

import httpx
import respx

from src.config import RSSFeedConfig
from src.fetchers.rss import RSSFetcher

FEED = "https://simonwillison.net/atom/everything/"


@respx.mock
async def test_rss_fetcher_returns_raw_items(rss_feed_xml):
    respx.get(FEED).mock(return_value=httpx.Response(200, text=rss_feed_xml))
    fetcher = RSSFetcher(feeds=[RSSFeedConfig(url=FEED)])
    items = await fetcher.fetch(datetime(2026, 3, 19, tzinfo=UTC))

    assert len(items) == 2
    item = items[0]
    assert item.source_type == "rss"
    assert item.source_name == "Simon Willison's Weblog"
    assert item.title == "Building AI agents with tool use"
    assert item.url == "https://simonwillison.net/2026/Mar/25/ai-agents/"
    assert item.score is None


@respx.mock
async def test_rss_fetcher_name_override(rss_feed_xml):
    respx.get(FEED).mock(return_value=httpx.Response(200, text=rss_feed_xml))
    fetcher = RSSFetcher(feeds=[RSSFeedConfig(url=FEED, name="Simon")])
    items = await fetcher.fetch(datetime(2026, 3, 19, tzinfo=UTC))
    assert {i.source_name for i in items} == {"Simon"}


@respx.mock
async def test_rss_fetcher_filters_by_since(rss_feed_xml):
    respx.get(FEED).mock(return_value=httpx.Response(200, text=rss_feed_xml))
    fetcher = RSSFetcher(feeds=[RSSFeedConfig(url=FEED)])
    # Only items after March 22 — should exclude the March 20 weeknotes
    items = await fetcher.fetch(datetime(2026, 3, 22, tzinfo=UTC))

    assert len(items) == 1
    assert items[0].title == "Building AI agents with tool use"


@respx.mock
async def test_rss_fetcher_handles_broken_and_failing_feeds(rss_feed_xml):
    respx.get("https://broken.example.com/feed").mock(
        return_value=httpx.Response(200, text="<html>not a feed")
    )
    respx.get("https://blocked.example.com/feed").mock(return_value=httpx.Response(403))
    respx.get("https://down.example.com/feed").mock(side_effect=httpx.ConnectTimeout("t"))
    respx.get(FEED).mock(return_value=httpx.Response(200, text=rss_feed_xml))

    fetcher = RSSFetcher(
        feeds=[
            RSSFeedConfig(url="https://broken.example.com/feed"),
            RSSFeedConfig(url="https://blocked.example.com/feed"),
            RSSFeedConfig(url="https://down.example.com/feed"),
            RSSFeedConfig(url=FEED),
        ]
    )
    items = await fetcher.fetch(datetime(2026, 3, 19, tzinfo=UTC))
    assert len(items) == 2  # one bad feed never sinks the others
