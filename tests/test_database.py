import pytest
from pathlib import Path
from src.db.database import Database


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.initialize()
    yield database
    await database.close()


async def test_database_creates_tables(db):
    tables = await db.execute_fetchall(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )
    table_names = [row["name"] for row in tables]
    assert "sources" in table_names
    assert "items" in table_names
    assert "digests" in table_names
    assert "digest_items" in table_names


async def test_insert_and_fetch_item(db):
    await db.execute(
        """INSERT INTO items (source_id, external_id, url, normalized_url, title, score,
           comment_count, author, published_at, fetched_at, snippet, metadata)
           VALUES (NULL, 'ext-1', 'https://example.com', 'https://example.com',
           'Test Item', 42, 10, 'author', '2026-03-27', '2026-03-27', 'snippet', '{}')"""
    )

    rows = await db.execute_fetchall("SELECT * FROM items WHERE external_id = 'ext-1'")
    assert len(rows) == 1
    assert rows[0]["title"] == "Test Item"
    assert rows[0]["score"] == 42


async def test_normalized_url_unique_constraint(db):
    insert_sql = """INSERT INTO items (source_id, external_id, url, normalized_url, title,
        score, comment_count, author, published_at, fetched_at, snippet, metadata)
        VALUES (NULL, ?, 'https://example.com', 'https://example.com',
        'Test', 1, 0, 'a', '2026-03-27', '2026-03-27', '', '{}')"""

    await db.execute(insert_sql, ("ext-1",))

    import aiosqlite
    with pytest.raises(aiosqlite.IntegrityError):
        await db.execute(insert_sql, ("ext-2",))
