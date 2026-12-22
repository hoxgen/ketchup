import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx

from src.config import AbstractsConfig
from src.db.database import Database
from src.models import RawItem
from src.processing import abstracts
from src.processing.aggregator import aggregate


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "t.db")
    await database.initialize()
    yield database
    await database.close()


def _item(url: str, content: str | None = "Article text " * 50) -> RawItem:
    return RawItem(
        source_type="rss", source_name="B", external_id=url, url=url, title="T", content=content
    )


def _fake_openai(text: str) -> MagicMock:
    resp = MagicMock()
    resp.choices = [MagicMock(message=MagicMock(content=text))]
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=resp)
    return client


async def test_skips_when_server_is_down(db):
    items = await aggregate([_item("https://b/1")], db)
    with patch.object(abstracts, "server_up", AsyncMock(return_value=False)):
        await abstracts.add_abstracts(items, db, AbstractsConfig())
    assert items[0].abstract is None


async def test_writes_and_reuses_abstracts(db):
    items = await aggregate([_item("https://b/1"), _item("https://b/2", content=None)], db)
    fake = _fake_openai(
        "**The article** argues something concrete about design systems, tokens and their drift over time."
    )
    with (
        patch.object(abstracts, "server_up", AsyncMock(return_value=True)),
        patch.object(abstracts, "AsyncOpenAI", return_value=fake),
    ):
        await abstracts.add_abstracts(items, db, AbstractsConfig())

    by_url = {it.url: it for it in items}
    assert by_url["https://b/1"].abstract.startswith("The article argues")  # markdown removed
    assert by_url["https://b/2"].abstract is None  # no article text, no abstract
    assert fake.chat.completions.create.await_count == 1

    again = [_item("https://b/1")]
    with patch.object(abstracts, "server_up", AsyncMock(side_effect=AssertionError)):
        await abstracts.add_abstracts(again, db, AbstractsConfig())  # from DB, no server call
    assert again[0].abstract == by_url["https://b/1"].abstract


def test_clean_strips_preamble_and_markdown():
    from src.processing.abstracts import _clean

    raw = "Here’s a 2-3 sentence abstract of the article for a UX designer: **Debugging** on devices matters."
    assert _clean(raw) == "Debugging on devices matters."
    assert _clean("Figma: agents drift.") == "Figma: agents drift."


@respx.mock
async def test_local_client_unloads_model_after_each_answer():
    from src.processing.abstracts import local_client

    respx.post("http://ollama.test/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "1",
                "object": "chat.completion",
                "created": 0,
                "model": "gemma3:12b",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "hi"},
                    }
                ],
            },
        )
    )
    unload = respx.post("http://ollama.test/api/generate").mock(return_value=httpx.Response(200))

    client = local_client("http://ollama.test/v1", timeout=10)
    await client.chat.completions.create(
        model="gemma3:12b", messages=[{"role": "user", "content": "x"}]
    )

    assert unload.called
    assert json.loads(unload.calls.last.request.content) == {"model": "gemma3:12b", "keep_alive": 0}
