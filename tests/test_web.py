import json

import pytest
from httpx import ASGITransport, AsyncClient

from src.db.database import Database
from src.main import app

SAMPLE_CONTENT = {
    "intro": "This week was dominated by AI developments.",
    "sections": [
        {
            "title": "AI & LLM",
            "items": [
                {
                    "headline": "New LLM Breakthrough",
                    "summary": "Researchers achieved a major breakthrough.",
                    "why_it_matters": "Smaller models can now match larger ones.",
                    "tags": ["ai", "llm"],
                    "difficulty": "deep_dive",
                    "sources": [
                        {
                            "platform": "hackernews",
                            "url": "https://news.ycombinator.com/item?id=1",
                            "score": 500,
                            "comment_count": 200,
                            "published_relative": "2 days ago",
                        }
                    ],
                    "original_url": "https://example.com/llm",
                }
            ],
        }
    ],
    "honorable_mentions": [
        {"headline": "Cool Tool", "url": "https://example.com/tool", "platform": "reddit"}
    ],
    "meta": {
        "sources_processed": 5,
        "items_fetched": 100,
        "items_selected": 1,
        "model": "gpt-4o-mini",
        "generated_at": "2026-03-27T00:00:00",
    },
}


@pytest.fixture
async def test_db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.initialize()
    await database.execute(
        """INSERT INTO digests (digest_type, number, period_start, period_end, intro, content,
           llm_model, items_fetched, items_selected, published_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "ux-tech",
            1,
            "2026-03-20",
            "2026-03-27",
            "This week was dominated by AI developments.",
            json.dumps(SAMPLE_CONTENT),
            "gpt-4o-mini",
            100,
            1,
            "2026-03-27T20:00:00",
            "2026-03-27T20:00:00",
        ),
    )
    yield database
    await database.close()


@pytest.fixture
async def client(test_db, monkeypatch):
    import src.main as main_module

    monkeypatch.setattr(main_module, "db", test_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_index_shows_latest_digest(client):
    r = await client.get("/", follow_redirects=True)
    assert r.status_code == 200
    assert "Ketchup #1" in r.text
    assert "New LLM Breakthrough" in r.text


async def test_get_specific_digest(client):
    r = await client.get("/ux-tech/1")
    assert r.status_code == 200
    assert "New LLM Breakthrough" in r.text


async def test_get_nonexistent_digest(client):
    r = await client.get("/ux-tech/999")
    assert r.status_code == 404


async def test_archive(client):
    r = await client.get("/archive?feed=ux-tech")
    assert r.status_code == 200
    assert "Ketchup #1" in r.text


async def test_api_latest(client):
    r = await client.get("/api/digest/ux-tech/latest")
    assert r.status_code == 200
    data = r.json()
    assert data["digest_type"] == "ux-tech"
    assert data["content"]["intro"] == "This week was dominated by AI developments."


async def test_api_nonexistent(client):
    r = await client.get("/api/digest/nonexistent/latest")
    assert r.status_code == 404


async def test_archive_empty(tmp_path, monkeypatch):
    empty_db = Database(tmp_path / "empty.db")
    await empty_db.initialize()
    import src.main as main_module

    monkeypatch.setattr(main_module, "db", empty_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/archive")
        assert r.status_code == 200
        assert "No digests yet" in r.text
    await empty_db.close()
