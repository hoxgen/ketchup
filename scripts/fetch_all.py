#!/usr/bin/env python3
"""Fetch-only runner. Populates the items table without running synthesis.

Usage:
  python scripts/fetch_all.py              # fetch all configured digests
  python scripts/fetch_all.py --digest design
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import AppSettings, load_digest_configs
from src.db.database import Database
from src.pipeline import fetch_for_digest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch items for digest(s) without running synthesis")
    parser.add_argument("--digest", help="Digest ID (e.g. 'design'). Omit to fetch all.")
    args = parser.parse_args()

    settings = AppSettings()
    app_config = load_digest_configs(Path("config.yaml"))

    db = Database(settings.database_path)
    await db.initialize()
    try:
        if args.digest:
            if args.digest not in app_config.digests:
                logger.error("Digest '%s' not found in config.yaml", args.digest)
                sys.exit(1)
            cfg = app_config.digests[args.digest]
            window = cfg.window_days or app_config.window_days
            await fetch_for_digest(args.digest, cfg, settings, db, window)
        else:
            for digest_id, cfg in app_config.digests.items():
                window = cfg.window_days or app_config.window_days
                try:
                    await fetch_for_digest(digest_id, cfg, settings, db, window)
                except Exception:
                    logger.exception("Fetch failed for '%s'", digest_id)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
