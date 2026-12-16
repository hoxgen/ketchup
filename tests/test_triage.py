import json
from unittest.mock import AsyncMock, MagicMock

from src.models import RawItem
from src.processing.triage import balance_by_source, triage_items


def _item(i: int, source_type: str, score: int | None) -> RawItem:
    return RawItem(
        source_type=source_type,
        source_name=source_type,
        external_id=str(i),
        url=f"https://e.com/{i}",
        title=f"t{i}",
        score=score,
    )


def test_balance_interleaves_platforms_best_first():
    items = [_item(0, "x", 900), _item(1, "x", 800), _item(2, "rss", None), _item(3, "x", 50)]
    assert [i.title for i in balance_by_source(items)] == ["t0", "t2", "t1", "t3"]


async def test_triage_keeps_rss_when_cut(tmp_path):
    prompt = tmp_path / "t.md"
    prompt.write_text("score")
    items = [_item(i, "x", 1000 - i) for i in range(5)] + [_item(5, "rss", None)]
    scores = {"scores": [{"index": i, "relevance": 4} for i in range(6)]}
    response = MagicMock()
    response.choices = [MagicMock(message=MagicMock(content=json.dumps(scores)))]
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=response)

    passed = await triage_items(items, str(prompt), client, "m", min_relevance=3, min_pass=1)
    assert [i.source_type for i in passed[:2]] == ["x", "rss"]


async def test_triage_failure_returns_all_items(tmp_path):
    prompt = tmp_path / "t.md"
    prompt.write_text("score")
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=RuntimeError("down"))
    items = [_item(0, "x", 1), _item(1, "rss", None)]
    assert len(await triage_items(items, str(prompt), client, "m")) == 2
