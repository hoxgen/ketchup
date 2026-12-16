import json
from unittest.mock import AsyncMock, MagicMock

from src.models import DigestOutput
from src.processing.translator import _texts, translate_digest

DIGEST = DigestOutput.model_validate(
    {
        "intro": "Intro text",
        "sections": [
            {
                "title": "Section",
                "items": [
                    {
                        "headline": "Head",
                        "summary": "Sum",
                        "why_it_matters": None,
                        "tags": ["ai"],
                        "original_url": "https://e/1",
                        "sources": [{"platform": "rss", "url": "https://e/1"}],
                    }
                ],
            }
        ],
        "honorable_mentions": [
            {"headline": "Mention", "url": "https://e/2", "platform": "rss", "abstract": "Abs"}
        ],
        "voices_from_x": [
            {
                "tweet_text": "original tweet",
                "author_handle": "a",
                "tweet_url": "https://x.com/a/1",
                "context": "Ctx",
            }
        ],
    }
)


def _client(texts: list[dict]) -> MagicMock:
    r = MagicMock()
    r.choices = [MagicMock(message=MagicMock(content=json.dumps({"texts": texts})))]
    r.usage = MagicMock(prompt_tokens=10, completion_tokens=10)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=r)
    return client


def test_only_prose_is_sent():
    assert set(_texts(DIGEST)) == {
        "intro",
        "s0.title",
        "s0.i0.headline",
        "s0.i0.summary",
        "m0.headline",
        "m0.abstract",
        "v0.context",
    }


async def test_translation_applies_texts_and_keeps_facts():
    client = _client(
        [
            {"id": "intro", "text": "Úvod"},
            {"id": "s0.i0.headline", "text": "Titulek"},
            {"id": "m0.abstract", "text": "Abstrakt"},
            {"id": "bogus", "text": "ignored"},
        ]
    )
    cs = await translate_digest(DIGEST, "cs", client, "m")

    assert cs.intro == "Úvod"
    assert cs.sections[0].items[0].headline == "Titulek"
    assert cs.sections[0].items[0].summary == "Sum"  # left out by the model: stays English
    assert cs.honorable_mentions[0].abstract == "Abstrakt"
    assert cs.voices_from_x[0].tweet_text == "original tweet"
    assert cs.sections[0].items[0].original_url == "https://e/1"
    assert DIGEST.intro == "Intro text"  # original untouched
    system = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "Czech" in system


async def test_chunked_translation_survives_a_broken_chunk():
    good = MagicMock()
    good.choices = [
        MagicMock(
            message=MagicMock(
                content=json.dumps(
                    {
                        "texts": [
                            {"id": "intro", "text": "Úvod"},
                            {"id": "s0.title", "text": "Sekce"},
                        ]
                    }
                )
            )
        )
    ]
    good.usage = MagicMock(prompt_tokens=1, completion_tokens=1)
    bad = MagicMock()
    bad.choices = [MagicMock(message=MagicMock(content="not json"))]
    bad.usage = good.usage
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[good, bad, bad, bad, bad])

    cs = await translate_digest(DIGEST, "cs", client, "gemma3:4b", chunk_size=2)

    assert cs.intro == "Úvod"
    assert cs.sections[0].items[0].headline == "Head"  # broken chunk stays English
    assert cs.meta.translated_by == "gemma3:4b"
    assert client.chat.completions.create.await_count == 4  # 7 texts in chunks of 2
