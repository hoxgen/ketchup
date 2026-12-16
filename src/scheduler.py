"""Schedule checking: determines if a digest is due based on its config schedule."""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from src.config import DigestConfig
from src.db.database import Database

logger = logging.getLogger(__name__)

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

CET = ZoneInfo("Europe/Prague")


def last_scheduled_occurrence(schedule: str) -> datetime:
    """Return the most recent past occurrence of a schedule string.

    Supported format: ``weekly:<day>:<HH>:<MM>``
    Example: ``weekly:sunday:20:00``

    Returned datetime is timezone-aware (Europe/Prague).
    """
    parts = schedule.split(":")
    if len(parts) != 4 or parts[0] != "weekly":
        raise ValueError(
            f"Unsupported schedule format: {schedule!r}. Expected 'weekly:<day>:<HH>:<MM>'."
        )

    _, day_name, hour_str, minute_str = parts
    target_weekday = _WEEKDAYS.get(day_name.lower())
    if target_weekday is None:
        raise ValueError(f"Unknown day: {day_name!r}")

    now = datetime.now(CET)
    days_back = (now.weekday() - target_weekday) % 7
    candidate = (now - timedelta(days=days_back)).replace(
        hour=int(hour_str), minute=int(minute_str), second=0, microsecond=0
    )

    # If candidate is still in the future (same weekday but not yet that hour), go back one week
    if candidate > now:
        candidate -= timedelta(weeks=1)

    return candidate


async def is_digest_due(digest_id: str, config: DigestConfig, db: Database) -> bool:
    """Return True if a new digest should be generated.

    A digest is due when:
    - It has never been generated, OR
    - The last digest was created before the most recent scheduled occurrence.
    """
    try:
        scheduled_at = last_scheduled_occurrence(config.schedule)
    except ValueError:
        logger.warning("Cannot parse schedule for '%s', skipping due check", digest_id)
        return False

    rows = await db.execute_fetchall(
        "SELECT created_at FROM digests WHERE digest_type = ? ORDER BY created_at DESC LIMIT 1",
        (digest_id,),
    )

    if not rows:
        logger.info("Digest '%s' has never been generated — marking as due", digest_id)
        return True

    raw = rows[0]["created_at"]
    last_created = datetime.fromisoformat(raw)
    if last_created.tzinfo is None:
        last_created = last_created.replace(tzinfo=UTC)

    due = last_created < scheduled_at
    logger.info(
        "Digest '%s': last_created=%s, scheduled_at=%s → %s",
        digest_id,
        last_created.isoformat(),
        scheduled_at.isoformat(),
        "DUE" if due else "up to date",
    )
    return due


async def is_fetch_due(digest_id: str, db: Database, interval_hours: int = 24) -> bool:
    """Return True if the digest hasn't been fetched within interval_hours."""
    rows = await db.execute_fetchall(
        "SELECT last_run_at FROM fetch_runs WHERE digest_type = ?",
        (digest_id,),
    )
    if not rows:
        return True

    last = datetime.fromisoformat(rows[0]["last_run_at"])
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)

    return (datetime.now(UTC) - last) >= timedelta(hours=interval_hours)


async def mark_fetch_run(digest_id: str, db: Database) -> None:
    """Record a successful fetch for the given digest_id."""
    now = datetime.now(UTC).isoformat()
    await db.execute(
        """INSERT INTO fetch_runs (digest_type, last_run_at) VALUES (?, ?)
           ON CONFLICT(digest_type) DO UPDATE SET last_run_at = excluded.last_run_at""",
        (digest_id, now),
    )
