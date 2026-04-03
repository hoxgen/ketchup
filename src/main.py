import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.config import AppSettings, load_digest_configs
from src.db.database import Database
from src.pipeline import run_digest_pipeline
from src.scheduler import is_digest_due

logger = logging.getLogger(__name__)

db: Database | None = None
digest_configs: dict = {}


async def _run_due_digests(settings: AppSettings, database: Database) -> None:
    """Check all digests and run any that are due. Runs as a background task."""
    configs = load_digest_configs(Path("config.yaml"))
    for digest_id, digest_config in configs.items():
        try:
            if not await is_digest_due(digest_id, digest_config, database):
                continue
            logger.info("Digest '%s' is due — starting pipeline in background", digest_id)
            await run_digest_pipeline(digest_id, digest_config, settings, database)
        except Exception:
            logger.exception("Background pipeline failed for '%s'", digest_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db, digest_configs
    settings = AppSettings()
    db = Database(settings.database_path)
    await db.initialize()
    logger.info("Database initialized at %s", settings.database_path)
    digest_configs = load_digest_configs(Path("config.yaml"))
    asyncio.create_task(_run_due_digests(settings, db))
    yield
    if db:
        await db.close()


app = FastAPI(title="Ketchup", description="AI-generated news digests", lifespan=lifespan)

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


def _feeds() -> list[dict]:
    """Return list of {id, name} for all configured digests."""
    return [{"id": k, "name": v.name} for k, v in digest_configs.items()]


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
    active_feed = feed or (list(digest_configs.keys())[0] if digest_configs else None)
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
    for digest_id in digest_configs:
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
