import pytest


@pytest.fixture
def reddit_response_data():
    """Realistic Reddit API response for r/webdev/top.json"""
    return {
        "data": {
            "children": [
                {
                    "data": {
                        "id": "abc123",
                        "title": "New CSS feature just dropped",
                        "url": "https://example.com/css-feature",
                        "permalink": "/r/webdev/comments/abc123/new_css_feature/",
                        "score": 247,
                        "num_comments": 89,
                        "author": "webdev_user",
                        "created_utc": 1774396800.0,
                        "selftext": "This is a great new feature...",
                        "is_self": False,
                    }
                },
                {
                    "data": {
                        "id": "def456",
                        "title": "I built a tool for testing React components",
                        "url": "https://reddit.com/r/webdev/comments/def456/i_built/",
                        "permalink": "/r/webdev/comments/def456/i_built/",
                        "score": 5,
                        "num_comments": 12,
                        "author": "react_dev",
                        "created_utc": 1774310400.0,
                        "selftext": "Check out my new tool...",
                        "is_self": True,
                    }
                },
            ]
        }
    }


@pytest.fixture
def hn_search_response_data():
    """Realistic HN Algolia API response"""
    return {
        "hits": [
            {
                "objectID": "99001",
                "title": "Show HN: A new approach to LLM fine-tuning",
                "url": "https://example.com/llm-finetuning",
                "points": 312,
                "num_comments": 145,
                "author": "hn_poster",
                "created_at_i": 1711500000,
            },
            {
                "objectID": "99002",
                "title": "Ask HN: What are you working on?",
                "url": None,
                "points": 8,
                "num_comments": 200,
                "author": "curious_dev",
                "created_at_i": 1711400000,
            },
        ]
    }


@pytest.fixture
def rss_feed_xml():
    """Realistic RSS feed XML"""
    return """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
        <channel>
            <title>Simon Willison's Weblog</title>
            <item>
                <title>Building AI agents with tool use</title>
                <link>https://simonwillison.net/2026/Mar/25/ai-agents/</link>
                <description>A deep dive into building AI agents...</description>
                <pubDate>Tue, 25 Mar 2026 10:00:00 GMT</pubDate>
                <guid>https://simonwillison.net/2026/Mar/25/ai-agents/</guid>
            </item>
            <item>
                <title>Weeknotes: LLM experiments</title>
                <link>https://simonwillison.net/2026/Mar/20/weeknotes/</link>
                <description>This week I experimented with...</description>
                <pubDate>Thu, 20 Mar 2026 10:00:00 GMT</pubDate>
                <guid>https://simonwillison.net/2026/Mar/20/weeknotes/</guid>
            </item>
        </channel>
    </rss>"""
