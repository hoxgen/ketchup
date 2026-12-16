import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models import DigestOutput, RawItem
from src.processing.synthesizer import _serialize_items, synthesize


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
                    {"source_type": "rss", "source_name": "Some Blog", "score": None},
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


def test_serialize_items():
    items = _make_sample_items()
    result = _serialize_items(items)
    parsed = json.loads(result)

    assert len(parsed) == 2
    assert parsed[0]["title"] == "Great Article About AI"
    assert parsed[0]["score"] == 250
    assert "all_sources" in parsed[0]  # cross-source metadata included
    assert parsed[1]["score"] is None


def test_serialize_items_empty():
    assert _serialize_items([]) == "[]"


async def test_synthesize_success(tmp_path):
    # Write a prompt file
    prompt_file = tmp_path / "test-prompt.md"
    prompt_file.write_text("You are a test curator.")

    # Mock OpenAI response
    mock_message = MagicMock()
    mock_message.content = json.dumps(VALID_DIGEST_JSON)

    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 1000
    mock_usage.completion_tokens = 500

    mock_choice = MagicMock()
    mock_choice.message = mock_message

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = mock_usage

    mock_create = AsyncMock(return_value=mock_response)

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create
    if True:
        items = _make_sample_items()
        result = await synthesize(
            items=items,
            system_prompt_file=str(prompt_file),
            client=mock_client,
            model="gpt-4o-mini",
        )

    assert isinstance(result, DigestOutput)
    assert result.intro == "This week was dominated by AI developments."
    assert len(result.sections) == 1
    assert result.sections[0].title == "AI & LLM"
    assert len(result.honorable_mentions) == 1

    # Verify OpenAI was called correctly
    mock_create.assert_called_once()
    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-4o-mini"
    assert call_kwargs["temperature"] == 0.3
    assert call_kwargs["response_format"] == {"type": "json_object"}


async def test_synthesize_retries_on_invalid_json(tmp_path):
    prompt_file = tmp_path / "test-prompt.md"
    prompt_file.write_text("You are a test curator.")

    # First call returns invalid JSON, second returns valid
    mock_message_bad = MagicMock()
    mock_message_bad.content = "not valid json {"

    mock_message_good = MagicMock()
    mock_message_good.content = json.dumps(VALID_DIGEST_JSON)

    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 1000
    mock_usage.completion_tokens = 500

    mock_response_bad = MagicMock()
    mock_response_bad.choices = [MagicMock(message=mock_message_bad)]
    mock_response_bad.usage = mock_usage

    mock_response_good = MagicMock()
    mock_response_good.choices = [MagicMock(message=mock_message_good)]
    mock_response_good.usage = mock_usage

    mock_create = AsyncMock(side_effect=[mock_response_bad, mock_response_good])

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create
    if True:
        result = await synthesize(
            items=_make_sample_items(),
            system_prompt_file=str(prompt_file),
            client=mock_client,
            model="gpt-4o-mini",
            max_retries=2,
        )

    assert isinstance(result, DigestOutput)
    assert mock_create.call_count == 2


async def test_synthesize_fails_after_max_retries(tmp_path):
    prompt_file = tmp_path / "test-prompt.md"
    prompt_file.write_text("You are a test curator.")

    mock_message = MagicMock()
    mock_message.content = "invalid json"

    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 100
    mock_usage.completion_tokens = 50

    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=mock_message)]
    mock_response.usage = mock_usage

    mock_create = AsyncMock(return_value=mock_response)

    mock_client = MagicMock()
    mock_client.chat.completions.create = mock_create
    if True:
        with pytest.raises(RuntimeError, match="LLM synthesis failed"):
            await synthesize(
                items=_make_sample_items(),
                system_prompt_file=str(prompt_file),
                client=mock_client,
                model="gpt-4o-mini",
                max_retries=2,
            )


async def test_synthesize_missing_prompt_file():
    with pytest.raises(FileNotFoundError):
        await synthesize(
            items=_make_sample_items(),
            system_prompt_file="/nonexistent/prompt.md",
            client=MagicMock(),
            model="gpt-4o-mini",
        )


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
