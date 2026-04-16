#!/usr/bin/env python3
"""Pipeline orchestrator. Run: python scripts/run_pipeline.py --digest ux-tech"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import AppSettings, load_digest_configs
from src.db.database import Database
from src.pipeline import run_digest_pipeline
from src.scheduler import is_digest_due

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Run digest pipeline")
    parser.add_argument(
        "--digest",
        help="Digest ID to run (e.g., 'ux-tech'). If omitted, runs all due digests.",
    )
    args = parser.parse_args()

    settings = AppSettings()
    app_config = load_digest_configs(Path("config.yaml"))
    digest_configs = app_config.digests

    db = Database(settings.database_path)
    await db.initialize()

    try:
        if args.digest:
            if args.digest not in digest_configs:
                logger.error("Digest '%s' not found in config.yaml", args.digest)
                sys.exit(1)
            cfg = digest_configs[args.digest]
            window_days = cfg.window_days or app_config.window_days
            await run_digest_pipeline(
                args.digest, cfg, settings, db,
                window_days=window_days,
            )
        else:
            # Run digests that are due according to their schedule
            for digest_id, digest_config in digest_configs.items():
                try:
                    if not await is_digest_due(digest_id, digest_config, db):
                        logger.info("Digest '%s' is not due yet, skipping", digest_id)
                        continue
                    window_days = digest_config.window_days or app_config.window_days
                    await run_digest_pipeline(
                        digest_id, digest_config, settings, db,
                        window_days=window_days,
                    )
                except Exception:
                    logger.exception("Pipeline failed for '%s'", digest_id)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
