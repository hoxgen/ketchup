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


async def _add_czech(test_db):
    cs = json.loads(json.dumps(SAMPLE_CONTENT))
    cs["intro"] = "Tento týden ovládl vývoj AI."
    cs["sections"][0]["items"][0]["why_it_matters"] = "Menší modely dohánějí větší."
    await test_db.execute(
        "UPDATE digests SET translations = ? WHERE number = 1", (json.dumps({"cs": cs}),)
    )


async def test_language_switch_shows_czech_and_remembers_it(client, test_db):
    await _add_czech(test_db)
    resp = await client.get("/ux-tech/1?lang=cs")
    assert resp.status_code == 200
    assert '<html lang="cs">' in resp.text
    assert "Tento týden ovládl vývoj AI." in resp.text
    assert "Proč na tom záleží:" in resp.text
    assert "do hloubky" in resp.text  # difficulty badge
    assert "20.–27. března 2026" in resp.text
    assert resp.cookies.get("lang") == "cs"

    # Next page without ?lang uses the cookie.
    client.cookies.set("lang", "cs")
    resp = await client.get("/ux-tech/1")
    assert "Tento týden ovládl vývoj AI." in resp.text
    assert 'href="/ux-tech/1?lang=en"' in resp.text


async def test_missing_translation_falls_back_to_english_with_notice(client):
    resp = await client.get("/ux-tech/1?lang=cs")
    assert "This week was dominated by AI developments." in resp.text
    assert "nemá český překlad" in resp.text


async def test_english_is_default(client, test_db):
    await _add_czech(test_db)
    resp = await client.get("/ux-tech/1")
    assert '<html lang="en">' in resp.text
    assert "This week was dominated by AI developments." in resp.text
    assert "notice" not in resp.text


async def test_czech_epub(client, test_db):
    await _add_czech(test_db)
    resp = await client.get("/ux-tech/1/epub?lang=cs")
    assert resp.status_code == 200
    assert "ketchup-ux-tech-1-cs.epub" in resp.headers["content-disposition"]


async def test_archive_in_czech_uses_plural(client):
    resp = await client.get("/archive?feed=ux-tech&lang=cs")
    assert "<h1>Archiv</h1>" in resp.text
    assert "1 článek" in resp.text


async def test_model_variants_switch(client, test_db):
    cs = json.loads(json.dumps(SAMPLE_CONTENT))
    cs["intro"] = "Překlad hlavním modelem."
    cs["meta"]["translated_by"] = "gpt-5.5"
    local = json.loads(json.dumps(cs))
    local["intro"] = "Překlad lokálním modelem."
    local["meta"]["translated_by"] = "gemma3:12b"
    await test_db.execute(
        "UPDATE digests SET translations = ? WHERE number = 1",
        (json.dumps({"cs": cs, "cs@gemma3:12b": local}),),
    )

    resp = await client.get("/ux-tech/1?lang=cs")
    assert "Překlad hlavním modelem." in resp.text
    assert "variant-switch" in resp.text and "gemma3:12b" in resp.text

    resp = await client.get("/ux-tech/1?lang=cs&v=cs%40gemma3%3A12b")
    assert "Překlad lokálním modelem." in resp.text

    # A variant of the other language is ignored; English has one variant, so no switch.
    resp = await client.get("/ux-tech/1?lang=en&v=cs%40gemma3%3A12b")
    assert "This week was dominated" in resp.text
    assert "variant-switch" not in resp.text
