#!/usr/bin/env python3
"""Fetch sources and generate digests. The systemd timer runs it hourly with no arguments.

python scripts/run_pipeline.py              # fetch if not done in 24 h, digest if due
python scripts/run_pipeline.py -d design    # one digest now, regardless of schedule
python scripts/run_pipeline.py -d design --fetch-only   # test sources: no LLM, no DB
"""

import argparse
import asyncio
import logging
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import AppSettings, load_digest_configs  # noqa: E402
from src.db.database import Database  # noqa: E402
from src.pipeline import fetch_all, fetch_for_digest, run_digest_pipeline  # noqa: E402
from src.scheduler import is_digest_due, is_fetch_due  # noqa: E402

logger = logging.getLogger("ketchup")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch sources and generate digests")
    parser.add_argument("-d", "--digest", help="Digest ID from config.yaml; runs it now.")
    parser.add_argument(
        "--fetch-only", action="store_true", help="Only fetch sources and print counts."
    )
    args = parser.parse_args()

    settings = AppSettings()
    app_config = load_digest_configs(settings.config_path)
    digests = app_config.digests

    if args.digest and args.digest not in digests:
        logger.error("Digest '%s' not found in config.yaml (have: %s)", args.digest, list(digests))
        return 1

    if args.fetch_only:
        for digest_id in [args.digest] if args.digest else list(digests):
            items = await fetch_all(digests[digest_id], settings, app_config.window_for(digest_id))
            print(f"{digest_id}: {len(items)} items")
            for name, count in Counter(i.source_name for i in items).most_common():
                print(f"  {count:4d}  {name}")
        return 0

    llm_configured = bool(settings.llm_api_key or settings.llm_base_url)
    db = Database(settings.database_path)
    await db.initialize()
    failed = False
    try:
        if args.digest:
            if not llm_configured:
                logger.error("No LLM configured: set LLM_API_KEY or LLM_BASE_URL")
                return 1
            window = app_config.window_for(args.digest)
            await run_digest_pipeline(args.digest, digests[args.digest], settings, db, window)
            return 0

        for digest_id, digest_config in digests.items():
            window = app_config.window_for(digest_id)
            try:
                if await is_digest_due(digest_id, digest_config, db):
                    if not llm_configured:
                        logger.error("Digest '%s' is due but no LLM is configured", digest_id)
                        failed = True
                    else:
                        await run_digest_pipeline(digest_id, digest_config, settings, db, window)
                        continue
                # Daily fetch keeps items that feeds and searches drop before the digest runs.
                if await is_fetch_due(digest_id, db, interval_hours=24):
                    await fetch_for_digest(digest_id, digest_config, settings, db, window)
            except Exception:
                failed = True
                logger.exception("Pipeline failed for '%s'", digest_id)
    finally:
        await db.close()
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sys.exit(asyncio.run(main()))
