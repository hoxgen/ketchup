from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.config import MediumFeedConfig, MediumSourceConfig


MEDIUM_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>UX Collective</title>
    <link>https://uxdesign.cc</link>
    <item>
      <title>Companies want three types of designers in 2026</title>
      <link>https://uxdesign.cc/companies-want-three-types-abc123</link>
      <guid>https://uxdesign.cc/companies-want-three-types-abc123</guid>
      <author>Nurkhon</author>
      <pubDate>Tue, 08 Apr 2026 10:00:00 GMT</pubDate>
      <description>The head of design at Claude named three archetypes</description>
    </item>
    <item>
      <title>Old article from last month</title>
      <link>https://uxdesign.cc/old-article-xyz</link>
      <guid>https://uxdesign.cc/old-article-xyz</guid>
      <pubDate>Mon, 01 Mar 2026 10:00:00 GMT</pubDate>
      <description>Old content</description>
    </item>
  </channel>
</rss>"""


def _parsed_feed(xml: str):
    import feedparser
    return feedparser.parse(xml)


async def test_medium_fetcher_returns_raw_items():
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        since = datetime(2026, 4, 1, tzinfo=UTC)
        items = await fetcher.fetch(since)

    assert len(items) == 1
    item = items[0]
    assert item.source_type == "medium"
    assert item.source_name == "UX Collective"
    assert item.title == "Companies want three types of designers in 2026"
    assert item.url == "https://uxdesign.cc/companies-want-three-types-abc123"
    assert item.score is None
    assert item.comment_count is None


async def test_medium_fetcher_filters_by_since():
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        since = datetime(2026, 4, 1, tzinfo=UTC)
        items = await fetcher.fetch(since)

    assert len(items) == 1
    assert "three types" in items[0].title


async def test_medium_fetcher_handles_broken_feed():
    broken = MagicMock()
    broken.entries = []
    broken.bozo = True

    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://broken.example.com/feed", name="Broken")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=broken):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert items == []


async def test_medium_fetcher_respects_max_items_per_feed():
    xml = """<?xml version="1.0"?><rss version="2.0"><channel><title>Test</title>
    <item><title>A</title><link>https://medium.com/a</link><guid>a</guid><pubDate>Thu, 09 Apr 2026 10:00:00 GMT</pubDate></item>
    <item><title>B</title><link>https://medium.com/b</link><guid>b</guid><pubDate>Thu, 09 Apr 2026 11:00:00 GMT</pubDate></item>
    <item><title>C</title><link>https://medium.com/c</link><guid>c</guid><pubDate>Thu, 09 Apr 2026 12:00:00 GMT</pubDate></item>
    </channel></rss>"""
    parsed = _parsed_feed(xml)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://medium.com/feed/tag/ux", name="UX tag")],
        max_items_per_feed=2,
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert len(items) == 2
