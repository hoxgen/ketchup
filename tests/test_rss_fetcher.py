from unittest.mock import patch, MagicMock
from datetime import datetime, timezone
from time import mktime

import pytest

from src.fetchers.rss import RSSFetcher
from src.config import RSSFeedConfig


def _make_parsed_feed(xml_string: str):
    """Parse RSS XML using feedparser."""
    import feedparser
    return feedparser.parse(xml_string)


async def test_rss_fetcher_returns_raw_items(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[RSSFeedConfig(url="https://simonwillison.net/atom/everything/")]
        )
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert len(items) == 2
    item = items[0]
    assert item.source_type == "rss"
    assert item.title == "Building AI agents with tool use"
    assert item.url == "https://simonwillison.net/2026/Mar/25/ai-agents/"
    assert item.score is None
    assert item.comment_count is None


async def test_rss_fetcher_filters_by_since(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[RSSFeedConfig(url="https://simonwillison.net/atom/everything/")]
        )
        # Only items after March 22 — should exclude the March 20 weeknotes
        since = datetime(2026, 3, 22, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert len(items) == 1
    assert items[0].title == "Building AI agents with tool use"


async def test_rss_fetcher_handles_broken_feed():
    broken = MagicMock()
    broken.entries = []
    broken.bozo = True

    with patch("src.fetchers.rss.feedparser.parse", return_value=broken):
        fetcher = RSSFetcher(feeds=[RSSFeedConfig(url="https://broken.example.com/feed")])
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert items == []


async def test_rss_fetcher_multiple_feeds(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[
                RSSFeedConfig(url="https://feed1.example.com/rss"),
                RSSFeedConfig(url="https://feed2.example.com/rss"),
            ]
        )
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    # Same feed content mocked for both URLs → 2 items × 2 feeds = 4
    assert len(items) == 4
