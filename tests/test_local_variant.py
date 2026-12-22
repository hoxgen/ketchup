import json
from unittest.mock import AsyncMock, MagicMock, patch

from src.config import AbstractsConfig
from src.models import DigestOutput, RawItem
from src.processing import local_variant
from src.processing.local_variant import rewrite_with_model, source_material

DIGEST = DigestOutput.model_validate(
    {
        "intro": "Intro",
        "sections": [
            {
                "title": "S",
                "items": [
                    {
                        "headline": "With text",
                        "summary": "gpt",
                        "why_it_matters": "gpt why",
                        "original_url": "https://e/1",
                    },
                    {"headline": "No material", "summary": "gpt 2", "original_url": "https://e/2"},
                ],
            }
        ],
        "honorable_mentions": [
            {"headline": "M", "url": "https://e/3", "platform": "rss", "abstract": "old"}
        ],
        "meta": {"model": "gpt-5.5"},
    }
)


def _item(url, content=None, snippet=None):
    return RawItem(
        source_type="rss",
        source_name="Blog",
        external_id=url,
        url=url,
        title="T",
        content=content,
        snippet=snippet,
    )


def test_source_material_prefers_articles_and_respects_budget():
    post = _item("https://x/1", snippet="a post")
    article = _item("https://e/1", content="x" * 10_000)
    text = source_material([post, article])
    assert text.startswith("[Blog] T\nxxx")
    assert len(text) <= local_variant.INPUT_CHARS + 2


async def test_rewrite_keeps_structure_and_marks_model():
    resp = MagicMock()
    resp.choices = [
        MagicMock(
            message=MagicMock(
                content=json.dumps(
                    {"summary": "Local **summary** of the article.", "why_it_matters": "Local why."}
                )
            )
        )
    ]
    resp.usage = MagicMock(prompt_tokens=1, completion_tokens=1)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=resp)
    with (
        patch.object(local_variant, "make_local_client", return_value=client),
        patch.object(local_variant, "abstract_for", AsyncMock(return_value="Local abstract.")),
    ):
        out = await rewrite_with_model(
            DIGEST,
            {
                "s0.i0": [_item("https://e/1", content="article")],
                "m0": [_item("https://e/3", content="c")],
            },
            AbstractsConfig(model="gemma3:4b"),
        )

    first, second = out.sections[0].items
    assert first.summary == "Local summary of the article."
    assert first.why_it_matters == "Local why."
    assert first.headline == "With text"
    assert second.summary == "gpt 2"  # no material: original kept
    assert out.honorable_mentions[0].abstract == "Local abstract."
    assert out.meta.model == "gemma3:4b"
    assert DIGEST.sections[0].items[0].summary == "gpt"
