#!/usr/bin/env python3
"""Fetch sources and generate digests. The systemd timer runs it hourly with no arguments.

python scripts/run_pipeline.py              # fetch if not done in 24 h, digest if due
python scripts/run_pipeline.py -d design    # one digest now, regardless of schedule
python scripts/run_pipeline.py -d design --fetch-only   # test sources: no LLM, no DB
python scripts/run_pipeline.py -d design --translate 3  # (re)translate issue 3
# extra variant to compare in the UI (stored as cs@gemma3:12b next to cs):
python scripts/run_pipeline.py -d design --translate 3 --model gemma3:12b \
    --base-url http://127.0.0.1:11434/v1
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
    add_compare_variants,
    fetch_all,
    fetch_for_digest,
    rewrite_variant,
    row_to_item,
    run_digest_pipeline,
    translate_all,
    translate_variant,
)
from src.processing.abstracts import abstract_for, add_abstracts, make_local_client  # noqa: E402
from src.processing.llm import make_client  # noqa: E402
from src.processing.url_normalizer import normalize_url  # noqa: E402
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
    parser.add_argument(
        "--abstracts",
        type=int,
        metavar="NUMBER",
        help="Add local-model abstracts to honorable mentions of an existing issue.",
    )
    parser.add_argument(
        "--rewrite",
        type=int,
        metavar="NUMBER",
        help="With --model: variant of an issue with summaries and abstracts by that model.",
    )
    parser.add_argument(
        "--variants",
        type=int,
        metavar="NUMBER",
        help="Comparison variants of an issue (EN + translations) by --model or compare_models.",
    )
    parser.add_argument("--model", help="With --translate/--rewrite/--variants: the model.")
    parser.add_argument(
        "--base-url", help="With --model: OpenAI-compatible server, e.g. Ollama's /v1."
    )
    parser.add_argument(
        "--chunk", type=int, default=12, help="With --model: texts per request (default 12)."
    )
    args = parser.parse_args()
    if (args.translate or args.abstracts or args.rewrite or args.variants) and not args.digest:
        parser.error("--translate, --abstracts, --rewrite and --variants need --digest")
    if args.rewrite and not args.model:
        parser.error("--rewrite needs --model")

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
        if args.variants:
            return await variants_existing(args, digests, settings, db)
        if args.rewrite:
            return await rewrite_existing(args, digests, settings, db)
        if args.abstracts:
            return await abstracts_existing(args, digests, db)
        if args.translate:
            return await translate_existing(args, digests, settings, db)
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


async def rewrite_existing(args, digests, settings, db) -> int:
    """Variant en@<model>: same selection and headlines, texts by the local model."""
    try:
        await rewrite_variant(
            args.digest,
            args.rewrite,
            args.model,
            digests[args.digest],
            settings,
            db,
            base_url=args.base_url,
        )
    except LookupError as e:
        logger.error("%s", e)
        return 1
    return 0


async def variants_existing(args, digests, settings, db) -> int:
    """All comparison variants of an issue: --model, or llm.compare_models from config."""
    config = digests[args.digest]
    if args.model:
        config = config.model_copy(deep=True)
        config.llm.compare_models = [args.model]
    if not config.llm.compare_models:
        logger.error("No --model and no llm.compare_models in config.yaml")
        return 1
    try:
        await add_compare_variants(args.digest, args.variants, config, settings, db)
    except LookupError as e:
        logger.error("%s", e)
        return 1
    return 0


async def abstracts_existing(args, digests, db) -> int:
    """Abstracts for honorable mentions of an older issue, from article text in the DB.

    Without --model (or with the configured one) they go into the issue itself and the
    items cache. With another --model they form a variant (en@<model>) to compare in the UI.
    """
    digest_id, number = args.digest, args.abstracts
    config = digests[digest_id].llm.abstracts
    if not config:
        logger.error("No llm.abstracts in config.yaml for '%s'", digest_id)
        return 1
    rows = await db.execute_fetchall(
        "SELECT content, translations FROM digests WHERE digest_type = ? AND number = ?",
        (digest_id, number),
    )
    if not rows:
        logger.error("Digest '%s' #%d not found", digest_id, number)
        return 1
    digest = DigestOutput.model_validate_json(rows[0]["content"])
    items = []
    for mention in digest.honorable_mentions:
        found = await db.execute_fetchall(
            "SELECT * FROM items WHERE normalized_url = ?", (normalize_url(mention.url),)
        )
        items.append(row_to_item(found[0]) if found else None)

    variant = args.model and args.model != config.model
    if variant:
        config = config.model_copy(update={"model": args.model})
        client = make_local_client(config)
        for item in items:
            if item and item.content:
                item.abstract = await abstract_for(client, config, item)
    else:
        await add_abstracts([i for i in items if i], db, config)

    for mention, item in zip(digest.honorable_mentions, items, strict=True):
        mention.abstract = item.abstract if item else None
    digest.meta.abstracts_by = config.model
    done = sum(1 for m in digest.honorable_mentions if m.abstract)
    if variant:
        translations = json.loads(rows[0]["translations"] or "{}")
        translations[f"en@{config.model}"] = digest.model_dump(mode="json")
        sql, value = "UPDATE digests SET translations = ?", json.dumps(translations)
    else:
        sql, value = "UPDATE digests SET content = ?", digest.model_dump_json()
    await db.execute(f"{sql} WHERE digest_type = ? AND number = ?", (value, digest_id, number))
    logger.info(
        "Digest '%s' #%d: %d of %d mentions have an abstract by %s%s",
        digest_id,
        number,
        done,
        len(digest.honorable_mentions),
        config.model,
        " (variant)" if variant else "",
    )
    return 0


async def translate_existing(args, digests, settings, db) -> int:
    """Translate an existing issue. Without --model: the configured translations (replaced).
    With --model: one variant per language, stored as e.g. cs@gemma3:12b next to the others."""
    digest_id, number = args.digest, args.translate
    config = digests[digest_id]
    rows = await db.execute_fetchall(
        "SELECT content, translations FROM digests WHERE digest_type = ? AND number = ?",
        (digest_id, number),
    )
    if not rows:
        logger.error("Digest '%s' #%d not found", digest_id, number)
        return 1
    digest = DigestOutput.model_validate_json(rows[0]["content"])
    translations = json.loads(rows[0]["translations"] or "{}")

    if args.model:
        await translate_variant(
            digest_id,
            number,
            args.model,
            config,
            settings,
            db,
            base_url=args.base_url,
            chunk_size=args.chunk,
        )
        return 0
    new = await translate_all(digest, config, settings, make_client(settings))
    if not new:
        logger.error("No translation produced (languages: %s)", config.translations)
        return 1
    translations.update(new)
    await db.execute(
        "UPDATE digests SET translations = ? WHERE digest_type = ? AND number = ?",
        (json.dumps(translations), digest_id, number),
    )
    logger.info("Digest '%s' #%d translated: %s", digest_id, number, ", ".join(new))
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sys.exit(asyncio.run(main()))
