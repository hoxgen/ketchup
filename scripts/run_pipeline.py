#!/usr/bin/env python3
"""Fetch sources and generate digests. The systemd timer runs it hourly with no arguments.

python scripts/run_pipeline.py              # fetch if not done in 24 h, digest if due
python scripts/run_pipeline.py -d design    # one digest now, regardless of schedule
python scripts/run_pipeline.py -d design --fetch-only   # test sources: no LLM, no DB
python scripts/run_pipeline.py -d design --translate 3  # (re)translate issue 3
"""

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import AppSettings, load_digest_configs  # noqa: E402
from src.db.database import Database  # noqa: E402
from src.models import DigestOutput  # noqa: E402
from src.pipeline import (  # noqa: E402
    fetch_all,
    fetch_for_digest,
    run_digest_pipeline,
    translate_all,
)
from src.processing.llm import make_client  # noqa: E402
from src.scheduler import is_digest_due, is_fetch_due  # noqa: E402

logger = logging.getLogger("ketchup")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch sources and generate digests")
    parser.add_argument("-d", "--digest", help="Digest ID from config.yaml; runs it now.")
    parser.add_argument(
        "--fetch-only", action="store_true", help="Only fetch sources and print counts."
    )
    parser.add_argument(
        "--translate",
        type=int,
        metavar="NUMBER",
        help="Translate an existing issue of --digest into the configured languages.",
    )
    args = parser.parse_args()
    if args.translate and not args.digest:
        parser.error("--translate needs --digest")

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
        if args.translate:
            return await translate_existing(args.digest, args.translate, digests, settings, db)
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


async def translate_existing(digest_id, number, digests, settings, db) -> int:
    rows = await db.execute_fetchall(
        "SELECT content FROM digests WHERE digest_type = ? AND number = ?", (digest_id, number)
    )
    if not rows:
        logger.error("Digest '%s' #%d not found", digest_id, number)
        return 1
    digest = DigestOutput.model_validate_json(rows[0]["content"])
    translations = await translate_all(digest, digests[digest_id], settings, make_client(settings))
    if not translations:
        logger.error("No translation produced (languages: %s)", digests[digest_id].translations)
        return 1
    await db.execute(
        "UPDATE digests SET translations = ? WHERE digest_type = ? AND number = ?",
        (json.dumps(translations), digest_id, number),
    )
    logger.info("Digest '%s' #%d translated: %s", digest_id, number, ", ".join(translations))
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sys.exit(asyncio.run(main()))
