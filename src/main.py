import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.config import AppConfig, AppSettings, load_digest_configs
from src.db.database import Database
from src.models import DigestOutput
from src.pipeline import run_digest_pipeline
from src.publishing.epub_generator import epub_filename, generate_epub
from src.scheduler import is_digest_due

logger = logging.getLogger(__name__)

db: Database | None = None
app_config: AppConfig | None = None


async def _run_due_digests(settings: AppSettings, database: Database) -> None:
    """Run fetch-only for digests where fetching is due, then synth for those where synth is due."""
    from src.pipeline import fetch_for_digest
    from src.scheduler import is_fetch_due

    _app_config = load_digest_configs(Path("config.yaml"))
    for digest_id, digest_config in _app_config.digests.items():
        window = digest_config.window_days or _app_config.window_days

        # Fetch (daily)
        try:
            if await is_fetch_due(digest_id, database, interval_hours=24):
                logger.info("Fetch due for '%s' — running fetch_for_digest", digest_id)
                await fetch_for_digest(digest_id, digest_config, settings, database, window)
        except Exception:
            logger.exception("Fetch failed for '%s'", digest_id)

        # Synth (weekly)
        try:
            if not await is_digest_due(digest_id, digest_config, database):
                continue
            logger.info("Synth due for '%s' — running pipeline", digest_id)
            await run_digest_pipeline(
                digest_id, digest_config, settings, database, window_days=window
            )
        except Exception:
            logger.exception("Synth failed for '%s'", digest_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db, app_config
    settings = AppSettings()
    db = Database(settings.database_path)
    await db.initialize()
    logger.info("Database initialized at %s", settings.database_path)
    app_config = load_digest_configs(Path("config.yaml"))
    asyncio.create_task(_run_due_digests(settings, db))
    yield
    if db:
        await db.close()


app = FastAPI(title="Ketchup", description="AI-generated news digests", lifespan=lifespan)

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


from src.publishing.html_generator import _format_date_range, _nl2br, _urlhost
templates.env.filters["urlhost"] = _urlhost
templates.env.filters["nl2br"] = _nl2br
templates.env.filters["format_date_range"] = _format_date_range


def _feeds() -> list[dict]:
    """Return list of {id, name} for all configured digests."""
    if app_config is None:
        return []
    return [{"id": k, "name": v.name} for k, v in app_config.digests.items()]


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Redirect to latest digest of default type."""
    row = await db.execute_fetchall(
        "SELECT digest_type, number FROM digests ORDER BY created_at DESC LIMIT 1"
    )
    if not row:
        return templates.TemplateResponse(
            request, "archive.html", {"digests": [], "feeds": _feeds(), "active_feed": None}
        )
    return await get_digest(request, row[0]["digest_type"], row[0]["number"])


@app.get("/archive", response_class=HTMLResponse)
async def archive(request: Request, feed: str | None = None):
    """List digests for the given feed (defaults to first configured)."""
    active_feed = feed or (
        list(app_config.digests.keys())[0]
        if app_config is not None and app_config.digests
        else None
    )
    if active_feed:
        rows = await db.execute_fetchall(
            "SELECT digest_type, number, period_end, items_selected "
            "FROM digests WHERE digest_type = ? ORDER BY created_at DESC",
            (active_feed,),
        )
    else:
        rows = []
    return templates.TemplateResponse(
        request, "archive.html", {"digests": rows, "feeds": _feeds(), "active_feed": active_feed}
    )


@app.get("/{digest_type}/latest", response_class=HTMLResponse)
async def get_latest_digest(request: Request, digest_type: str):
    """Render the latest digest of a given type."""
    rows = await db.execute_fetchall(
        "SELECT number FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
        (digest_type,),
    )
    if not rows:
        return templates.TemplateResponse(
            request, "archive.html",
            {"digests": [], "feeds": _feeds(), "active_feed": digest_type},
        )
    return await get_digest(request, digest_type, rows[0]["number"])


def _epub_response(row: dict) -> Response:
    content = json.loads(row["content"])
    digest_output = DigestOutput(**content)
    epub_bytes = generate_epub(
        digest_type=row["digest_type"],
        number=row["number"],
        period_end=row["period_end"],
        digest=digest_output,
    )
    filename = epub_filename(row["digest_type"], row["number"])
    return Response(
        content=epub_bytes,
        media_type="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/{digest_type}/latest/epub")
async def get_latest_epub(digest_type: str):
    """Download latest digest as epub."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
        (digest_type,),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No digests found")
    return _epub_response(dict(rows[0]))


@app.get("/{digest_type}/{number}/epub")
async def get_digest_epub(digest_type: str, number: int):
    """Download a specific digest as epub."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? AND number = ?",
        (digest_type, number),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Digest not found")
    return _epub_response(dict(rows[0]))


@app.get("/debug/items", response_class=HTMLResponse)
async def debug_items(request: Request, days: int = 7, source: str | None = None):
    """Hidden debug page — all fetched items with scores and source metadata."""
    query = """
        SELECT id, url, title, score, comment_count, author,
               published_at, fetched_at, snippet, metadata
        FROM items
        WHERE fetched_at >= datetime('now', ? || ' days')
        ORDER BY score DESC NULLS LAST, fetched_at DESC
    """
    rows = await db.execute_fetchall(query, (f"-{days}",))

    items = []
    for row in rows:
        item = dict(row)
        meta = json.loads(item.get("metadata") or "{}")
        sources = meta.get("sources", [])
        source_type = sources[0].get("source_type", "") if sources else ""
        source_name = sources[0].get("source_name", "") if sources else ""
        item["source_type"] = source_type
        item["source_name"] = source_name
        items.append(item)

    if source:
        items = [i for i in items if i["source_type"] == source]

    source_types = sorted({i["source_type"] for i in items if i["source_type"]})

    return templates.TemplateResponse(
        request,
        "debug_items.html",
        {
            "items": items,
            "days": days,
            "source_filter": source,
            "source_types": source_types,
            "total": len(items),
        },
    )


@app.get("/{digest_type}/{number}", response_class=HTMLResponse)
async def get_digest(request: Request, digest_type: str, number: int):
    """Render a specific digest."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? AND number = ?",
        (digest_type, number),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Digest not found")

    digest = dict(rows[0])
    digest["content"] = json.loads(digest["content"])

    digest_config = (app_config.digests.get(digest_type) if app_config else None)
    digest["description"] = digest_config.description if digest_config else None
    digest["name"] = digest_config.name if digest_config else digest_type

    return templates.TemplateResponse(
        request, "digest.html", {"digest": digest, "feeds": _feeds(), "active_feed": digest_type}
    )


@app.get("/api/digest/{digest_type}/latest")
async def api_latest_digest(digest_type: str):
    """Return latest digest as JSON."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
        (digest_type,),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No digests found")

    digest = dict(rows[0])
    digest["content"] = json.loads(digest["content"])
    return digest


@app.get("/styleguide", response_class=HTMLResponse)
async def styleguide(request: Request):
    return templates.TemplateResponse(request, "styleguide.html", {})


@app.get("/alt", response_class=HTMLResponse)
async def alt_index(request: Request):
    """Experimental masonry headline layout."""
    all_items = []
    if app_config is None:
        return templates.TemplateResponse(request, "alt.html", {"items": []})
    for digest_id in app_config.digests:
        rows = await db.execute_fetchall(
            "SELECT * FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
            (digest_id,),
        )
        if not rows:
            continue
        digest = dict(rows[0])
        content = json.loads(digest["content"])
        for section in content.get("sections", []):
            for item in section.get("items", []):
                item["_digest_type"] = digest_id
                all_items.append(item)
    return templates.TemplateResponse(
        request, "alt.html",
        {"items": all_items, "feeds": _feeds(), "active_feed": None},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
