#!/usr/bin/env python3
"""Generate digests.

python scripts/run_pipeline.py              # every digest that is due by its schedule
python scripts/run_pipeline.py -d design    # one digest now, regardless of schedule
python scripts/run_pipeline.py -d design --fetch-only   # test sources, no LLM, no DB write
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
from src.pipeline import fetch_all, run_digest_pipeline  # noqa: E402
from src.scheduler import is_digest_due  # noqa: E402

logger = logging.getLogger("ketchup")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Run digest pipeline")
    parser.add_argument("-d", "--digest", help="Digest ID from config.yaml; runs it now.")
    parser.add_argument(
        "--fetch-only", action="store_true", help="Only fetch sources and print counts."
    )
    args = parser.parse_args()

    settings = AppSettings()
    configs = load_digest_configs(settings.config_path)

    if args.digest and args.digest not in configs:
        logger.error("Digest '%s' not found in config.yaml (have: %s)", args.digest, list(configs))
        return 1

    if args.fetch_only:
        for digest_id in [args.digest] if args.digest else list(configs):
            items = await fetch_all(configs[digest_id], settings)
            print(f"{digest_id}: {len(items)} items")
            for name, count in Counter(i.source_name for i in items).most_common():
                print(f"  {count:4d}  {name}")
        return 0

    if not settings.llm_api_key and not settings.llm_base_url:
        logger.error("No LLM configured: set LLM_API_KEY (OpenAI) or LLM_BASE_URL (local server)")
        return 1

    db = Database(settings.database_path)
    await db.initialize()
    failed = False
    try:
        if args.digest:
            await run_digest_pipeline(args.digest, configs[args.digest], settings, db)
        else:
            for digest_id, digest_config in configs.items():
                try:
                    if await is_digest_due(digest_id, digest_config, db):
                        await run_digest_pipeline(digest_id, digest_config, settings, db)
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
