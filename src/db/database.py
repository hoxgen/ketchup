from pathlib import Path

import aiosqlite

from src.db.migrations import ADDED_COLUMNS, SCHEMA_SQL


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        """Open connection and create tables if needed."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._add_missing_columns()
        await self._conn.commit()

    async def _add_missing_columns(self) -> None:
        """Columns added after the first release; CREATE TABLE IF NOT EXISTS skips them."""
        for table, column, ddl in ADDED_COLUMNS:
            cursor = await self._conn.execute(f"PRAGMA table_info({table})")
            if column not in {row[1] for row in await cursor.fetchall()}:
                await self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    async def execute(self, sql: str, params: tuple = ()) -> aiosqlite.Cursor:
        assert self._conn is not None, "Database not initialized"
        cursor = await self._conn.execute(sql, params)
        await self._conn.commit()
        return cursor

    async def execute_fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        assert self._conn is not None, "Database not initialized"
        cursor = await self._conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
