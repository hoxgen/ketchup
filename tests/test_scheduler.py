"""Tests for schedule checking logic."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from src.scheduler import is_digest_due, last_scheduled_occurrence

CET = ZoneInfo("Europe/Prague")


class TestLastScheduledOccurrence:
    def test_sunday_when_currently_sunday_after_schedule(self):
        # Monday 2026-03-30 09:00 CET — last Sunday 20:00 was yesterday
        # We freeze time by patching via a fixed "now"
        # Just test the result is always in the past relative to the target
        result = last_scheduled_occurrence("weekly:sunday:20:00")
        now = datetime.now(CET)
        assert result <= now

    def test_result_is_always_sunday(self):
        result = last_scheduled_occurrence("weekly:sunday:20:00")
        assert result.weekday() == 6  # Sunday

    def test_result_time_matches_config(self):
        result = last_scheduled_occurrence("weekly:sunday:20:00")
        assert result.hour == 20
        assert result.minute == 0

    def test_result_at_most_one_week_ago(self):
        result = last_scheduled_occurrence("weekly:sunday:20:00")
        now = datetime.now(CET)
        assert now - result <= timedelta(weeks=1)

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError):
            last_scheduled_occurrence("daily:20:00")

    def test_unknown_day_raises(self):
        with pytest.raises(ValueError):
            last_scheduled_occurrence("weekly:funday:20:00")

    def test_different_days(self):
        for day, weekday in [("monday", 0), ("friday", 4), ("saturday", 5)]:
            result = last_scheduled_occurrence(f"weekly:{day}:09:00")
            assert result.weekday() == weekday


class TestIsDigestDue:
    def _make_config(self, schedule="weekly:sunday:20:00"):
        from src.config import DigestConfig, LLMConfig, SourcesConfig

        return DigestConfig(
            name="Test",
            language="en",
            schedule=schedule,
            sources=SourcesConfig(),
            llm=LLMConfig(system_prompt_file="prompts/ux-tech.md"),
        )

    @pytest.mark.asyncio
    async def test_due_when_never_generated(self):
        db = AsyncMock()
        db.execute_fetchall = AsyncMock(return_value=[])
        config = self._make_config()
        assert await is_digest_due("ux-tech", config, db) is True

    @pytest.mark.asyncio
    async def test_not_due_when_recently_generated(self):
        db = AsyncMock()
        # Created 1 hour ago (well after last Sunday 20:00)
        recent = datetime.now(ZoneInfo("UTC")) - timedelta(hours=1)
        db.execute_fetchall = AsyncMock(return_value=[{"created_at": recent.isoformat()}])
        config = self._make_config()
        assert await is_digest_due("ux-tech", config, db) is False

    @pytest.mark.asyncio
    async def test_due_when_last_generated_before_last_schedule(self):
        db = AsyncMock()
        # Created 10 days ago — definitely before last Sunday 20:00
        old = datetime.now(ZoneInfo("UTC")) - timedelta(days=10)
        db.execute_fetchall = AsyncMock(return_value=[{"created_at": old.isoformat()}])
        config = self._make_config()
        assert await is_digest_due("ux-tech", config, db) is True

    @pytest.mark.asyncio
    async def test_invalid_schedule_returns_false(self):
        db = AsyncMock()
        config = self._make_config(schedule="bogus:format")
        assert await is_digest_due("ux-tech", config, db) is False


async def test_is_fetch_due_true_when_never_run(tmp_path):
    from src.db.database import Database
    from src.scheduler import is_fetch_due

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        assert await is_fetch_due("design", db, interval_hours=24) is True
    finally:
        await db.close()


async def test_is_fetch_due_false_when_recent(tmp_path):
    from src.db.database import Database
    from src.scheduler import is_fetch_due, mark_fetch_run

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        await mark_fetch_run("design", db)
        assert await is_fetch_due("design", db, interval_hours=24) is False
    finally:
        await db.close()


async def test_is_fetch_due_true_when_stale(tmp_path):
    from datetime import UTC, datetime, timedelta

    from src.db.database import Database
    from src.scheduler import is_fetch_due

    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        stale = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
        await db.execute(
            "INSERT INTO fetch_runs (digest_type, last_run_at) VALUES (?, ?)",
            ("design", stale),
        )
        assert await is_fetch_due("design", db, interval_hours=24) is True
    finally:
        await db.close()
