import json
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.config import AppSettings
from src.db.database import Database

logger = logging.getLogger(__name__)

app = FastAPI(title="Ketchup", description="AI-generated news digests")

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Initialized on startup
db: Database | None = None


@app.on_event("startup")
async def startup():
    global db
    settings = AppSettings()
    db = Database(settings.database_path)
    await db.initialize()
    logger.info("Database initialized at %s", settings.database_path)


@app.on_event("shutdown")
async def shutdown():
    if db:
        await db.close()


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Redirect to latest digest of default type."""
    row = await db.execute_fetchall(
        "SELECT digest_type, number FROM digests ORDER BY created_at DESC LIMIT 1"
    )
    if not row:
        return templates.TemplateResponse(request, "archive.html", {"digests": []})
    return await get_digest(request, row[0]["digest_type"], row[0]["number"])


@app.get("/archive", response_class=HTMLResponse)
async def archive(request: Request):
    """List all digests."""
    rows = await db.execute_fetchall(
        "SELECT digest_type, number, period_end, items_selected "
        "FROM digests ORDER BY created_at DESC"
    )
    return templates.TemplateResponse(request, "archive.html", {"digests": rows})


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

    return templates.TemplateResponse(request, "digest.html", {"digest": digest})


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


@app.get("/health")
async def health():
    return {"status": "ok"}
