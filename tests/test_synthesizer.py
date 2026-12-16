import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models import DigestOutput, RawItem
from src.processing.synthesizer import LLMDigest, _serialize_items, build_digest, synthesize


def _make_sample_items() -> list[RawItem]:
    return [
        RawItem(
            source_type="hackernews",
            source_name="Hacker News",
            external_id="hn-1",
            url="https://example.com/article",
            title="Great Article About AI",
            score=250,
            comment_count=80,
            published_at=datetime(2026, 3, 25, tzinfo=UTC),
            snippet="An article about AI...",
            discussion_url="https://news.ycombinator.com/item?id=1",
            metadata={
                "sources": [
                    {"source_type": "hackernews", "source_name": "Hacker News", "score": 250},
                    {
                        "source_type": "rss",
                        "source_name": "Some Blog",
                        "score": None,
                        "discussion_url": None,
                    },
                ]
            },
        ),
        RawItem(
            source_type="rss",
            source_name="Test Blog",
            external_id="rss-1",
            url="https://blog.example.com/post",
            title="Blog Post",
            score=None,
            published_at=datetime(2026, 3, 24, tzinfo=UTC),
        ),
    ]


VALID_DIGEST_JSON = {
    "intro": "This week was dominated by AI developments.",
    "sections": [
        {
            "title": "AI & LLM",
            "items": [
                {
                    "headline": "Great Article About AI",
                    "summary": "A detailed look at recent AI developments and their impact.",
                    "why_it_matters": "AI is changing how we build products.",
                    "tags": ["ai", "llm"],
                    "difficulty": "quick_read",
                    "sources": [
                        {
                            "platform": "hackernews",
                            "url": "https://news.ycombinator.com/item?id=1",
                            "score": 250,
                            "comment_count": 80,
                            "published_relative": "2 days ago",
                        }
                    ],
                    "original_url": "https://example.com/article",
                }
            ],
        }
    ],
    "honorable_mentions": [
        {
            "headline": "Blog Post",
            "url": "https://blog.example.com/post",
            "platform": "rss",
        }
    ],
    "meta": {
        "sources_processed": 2,
        "items_fetched": 2,
        "items_selected": 1,
        "model": "gpt-4o-mini",
        "generated_at": "2026-03-27T00:00:00",
    },
}


LLM_JSON = {
    "intro": "This week was dominated by AI developments.",
    "sections": [
        {
            "title": "AI & LLM",
            "items": [
                {
                    "headline": "Great Article About AI",
                    "summary": "A detailed look at recent AI developments.",
                    "why_it_matters": "AI is changing how we build products.",
                    "tags": ["ai"],
                    "difficulty": "deep_dive",
                    "item_ids": [0],
                }
            ],
        }
    ],
    "honorable_mentions": [{"headline": "Blog Post", "item_id": 1}],
    "voices_from_x": [],
}


def _client_returning(*contents: str) -> MagicMock:
    responses = []
    for content in contents:
        r = MagicMock()
        r.choices = [MagicMock(message=MagicMock(content=content))]
        r.usage = MagicMock(prompt_tokens=100, completion_tokens=50)
        responses.append(r)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=responses)
    return client


def _tweet(i: int, handle: str) -> RawItem:
    return RawItem(
        source_type="x",
        source_name=f"@{handle}",
        external_id=str(i),
        url=f"https://x.com/{handle}/status/{i}",
        title="short",
        score=10 * i,
        comment_count=i,
        author=f"@{handle}",
        snippet=f"full tweet text {i}",
        metadata={"author_handle": handle, "author_name": handle.title(), "retweet_count": i},
    )


def test_serialize_items():
    parsed = json.loads(_serialize_items(_make_sample_items()))
    assert [p["id"] for p in parsed] == [0, 1]
    assert parsed[0]["score"] == 250
    assert parsed[0]["also_on"] == ["Some Blog"]  # cross-source info
    assert parsed[1]["score"] is None


def test_serialize_items_empty():
    assert _serialize_items([]) == "[]"


async def test_synthesize_fills_facts_from_input(tmp_path):
    prompt_file = tmp_path / "p.md"
    prompt_file.write_text("You are a test curator.")
    client = _client_returning(json.dumps(LLM_JSON))

    result = await synthesize(
        items=_make_sample_items(),
        system_prompt_file=str(prompt_file),
        client=client,
        model="m",
    )

    item = result.sections[0].items[0]
    assert item.original_url == "https://example.com/article"
    assert [s.source_name for s in item.sources] == ["Hacker News", "Some Blog"]
    assert result.honorable_mentions[0].url == "https://blog.example.com/post"
    assert result.honorable_mentions[0].platform == "rss"
    assert result.meta.items_selected == 1

    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["response_format"]["type"] == "json_schema"
    assert kwargs["response_format"]["json_schema"]["strict"] is True


async def test_synthesize_retries_on_invalid_json(tmp_path):
    prompt_file = tmp_path / "p.md"
    prompt_file.write_text("x")
    client = _client_returning("not json {", json.dumps(LLM_JSON))

    result = await synthesize(
        items=_make_sample_items(), system_prompt_file=str(prompt_file), client=client, model="m"
    )
    assert isinstance(result, DigestOutput)
    assert client.chat.completions.create.call_count == 2


async def test_synthesize_fails_after_max_retries(tmp_path):
    prompt_file = tmp_path / "p.md"
    prompt_file.write_text("x")
    client = _client_returning("invalid", "invalid")

    with pytest.raises(RuntimeError, match="LLM synthesis failed"):
        await synthesize(
            items=_make_sample_items(),
            system_prompt_file=str(prompt_file),
            client=client,
            model="m",
        )


async def test_synthesize_missing_prompt_file():
    with pytest.raises(FileNotFoundError):
        await synthesize(
            items=_make_sample_items(),
            system_prompt_file="/nonexistent/prompt.md",
            client=MagicMock(),
            model="m",
        )


async def test_retries_without_temperature_when_model_rejects_it(tmp_path):
    import httpx
    from openai import BadRequestError

    prompt_file = tmp_path / "p.md"
    prompt_file.write_text("x")
    ok = next(_client_returning(json.dumps(LLM_JSON)).chat.completions.create.side_effect)
    err = BadRequestError(
        "Unsupported value: 'temperature'",
        response=httpx.Response(400, request=httpx.Request("POST", "http://x")),
        body=None,
    )
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[err, ok])

    await synthesize(
        items=_make_sample_items(), system_prompt_file=str(prompt_file), client=client, model="m"
    )
    assert "temperature" not in client.chat.completions.create.call_args.kwargs


def test_build_digest_enforces_rules():
    items = [_tweet(i, "emollick") for i in range(3)] + [_tweet(3, "lukew")]
    llm = LLMDigest(
        intro="i",
        sections=[
            {
                "title": "S",
                "items": [
                    {
                        "headline": "h",
                        "summary": "s",
                        "why_it_matters": None,
                        "tags": [],
                        "difficulty": "quick_read",
                        "item_ids": [99],  # unknown id: item dropped, section dropped
                    }
                ],
            }
        ],
        honorable_mentions=[],
        voices_from_x=[{"item_id": i, "context": "c"} for i in range(4)],
    )
    digest = build_digest(llm, items)

    assert digest.sections == []
    assert [v.author_handle for v in digest.voices_from_x] == ["emollick", "emollick", "lukew"]
    first = digest.voices_from_x[0]
    assert first.tweet_text == "full tweet text 0"
    assert first.author_name == "Emollick"
    assert digest.voices_from_x[2].metrics.reposts == 3


def test_digest_output_validates():
    """Verify our Pydantic model validates the expected JSON structure."""
    digest = DigestOutput(**VALID_DIGEST_JSON)
    assert digest.sections[0].items[0].headline == "Great Article About AI"
    assert digest.sections[0].items[0].difficulty == "quick_read"
    assert digest.honorable_mentions[0].platform == "rss"
    assert digest.voices_from_x == []


def test_tweet_card_strips_leading_at_from_handle():
    from src.models import TweetCard

    card = TweetCard(
        tweet_text="x",
        author_handle="@lukew",
        author_name="Luke W",
        context="y",
        tweet_url="https://x.com/lukew/status/1",
        metrics={"likes": 0, "reposts": 0, "replies": 0},
    )
    assert card.author_handle == "lukew"


def test_digest_output_parses_voices_from_x():
    payload = {
        **VALID_DIGEST_JSON,
        "voices_from_x": [
            {
                "tweet_text": "Design is about trade-offs.",
                "author_handle": "lukew",
                "author_name": "Luke Wroblewski",
                "context": "A useful reframing for teams arguing over pixel details.",
                "tweet_url": "https://x.com/lukew/status/1",
                "metrics": {"likes": 420, "reposts": 42, "replies": 15},
            },
            {
                "tweet_text": "Prototypes > wireframes when uncertainty is high.",
                "author_handle": "figma",
                "author_name": "Figma",
                "context": "Direct pushback on low-fi-first orthodoxy.",
                "tweet_url": "https://x.com/figma/status/2",
                "metrics": {"likes": 120, "reposts": 9, "replies": 3},
            },
        ],
    }
    digest = DigestOutput(**payload)
    assert len(digest.voices_from_x) == 2
    assert digest.voices_from_x[0].author_handle == "lukew"
    assert digest.voices_from_x[0].metrics.likes == 420
    assert digest.voices_from_x[1].metrics.reposts == 9


def test_tweet_card_without_author_name_validates():
    """Models often drop author_name; one missing field must not fail the whole digest."""
    data = dict(VALID_DIGEST_JSON)
    data["voices_from_x"] = [
        {"tweet_text": "t", "author_handle": "@lukew", "tweet_url": "https://x.com/lukew/status/1"}
    ]
    card = DigestOutput(**data).voices_from_x[0]
    assert card.author_handle == "lukew"
    assert card.author_name == ""


def test_merged_story_shows_each_source_once():
    a = RawItem(
        source_type="rss", source_name="Figma Blog", external_id="a", url="https://f/a", title="A"
    )
    b = RawItem(
        source_type="rss", source_name="Figma Blog", external_id="b", url="https://f/b", title="B"
    )
    llm = LLMDigest(
        intro="i",
        sections=[
            {
                "title": "S",
                "items": [
                    {
                        "headline": "h",
                        "summary": "s",
                        "why_it_matters": None,
                        "tags": [],
                        "difficulty": "quick_read",
                        "item_ids": [0, 1],
                    }
                ],
            }
        ],
        honorable_mentions=[],
        voices_from_x=[],
    )
    sources = build_digest(llm, [a, b]).sections[0].items[0].sources
    assert [s.source_name for s in sources] == ["Figma Blog"]


def test_content_is_sent_truncated_and_bluesky_voice_gets_platform():
    from src.processing.synthesizer import CONTENT_CHARS

    article = RawItem(
        source_type="rss",
        source_name="Blog",
        external_id="a",
        url="https://b/a",
        title="A",
        content="x" * (CONTENT_CHARS + 100),
    )
    post = _tweet(1, "bradfrost.com")
    post.source_type = "bluesky"
    post.url = "https://bsky.app/profile/bradfrost.com/post/1"

    sent = json.loads(_serialize_items([article, post]))
    assert len(sent[0]["content"]) == CONTENT_CHARS
    assert "content" not in sent[1]

    llm = LLMDigest(
        intro="i",
        sections=[],
        honorable_mentions=[],
        voices_from_x=[{"item_id": 1, "context": "c"}],
    )
    [voice] = build_digest(llm, [article, post]).voices_from_x
    assert voice.platform == "bluesky"
