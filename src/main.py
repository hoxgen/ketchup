import json
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from src.config import ROOT, AppConfig, AppSettings, load_digest_configs
from src.db.database import Database
from src.i18n import LANGS, STRINGS, articles, format_date_range
from src.models import DigestOutput
from src.publishing.epub_generator import epub_filename, generate_epub

logger = logging.getLogger(__name__)

# Digest generation runs outside the web process (systemd timer → scripts/run_pipeline.py),
# so the server only reads the database.
db: Database | None = None
app_config = AppConfig()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db, app_config
    settings = AppSettings()
    db = Database(settings.database_path)
    await db.initialize()
    logger.info("Database initialized at %s", settings.database_path)
    app_config = load_digest_configs(settings.config_path)
    yield
    await db.close()


app = FastAPI(title="Ketchup", description="AI-generated news digests", lifespan=lifespan)

LANG_COOKIE = "lang"


def request_lang(request: Request) -> str:
    """UI language: ?lang= wins and is remembered in a cookie, else the cookie, else English."""
    for value in (request.query_params.get("lang"), request.cookies.get(LANG_COOKIE)):
        if value in LANGS:
            return value
    return "en"


@app.middleware("http")
async def remember_lang(request: Request, call_next):
    response = await call_next(request)
    if request.query_params.get("lang") in LANGS:
        response.set_cookie(
            LANG_COOKIE, request.query_params["lang"], max_age=365 * 24 * 3600, samesite="lax"
        )
    return response


def _i18n_context(request: Request) -> dict:
    lang = request_lang(request)
    return {
        "lang": lang,
        "t": STRINGS[lang],
        "lang_urls": {code: f"{request.url.path}?lang={code}" for code in LANGS},
    }


templates = Jinja2Templates(directory=ROOT / "templates", context_processors=[_i18n_context])
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def _urlhost(url: str) -> str:
    host = urlparse(url).netloc
    return host.removeprefix("www.") or url


def _nl2br(value: str) -> Markup:
    return Markup("<br>".join(escape(line) for line in (value or "").split("\n")))


templates.env.filters["urlhost"] = _urlhost
templates.env.filters["nl2br"] = _nl2br
templates.env.filters["format_date_range"] = format_date_range
templates.env.globals["articles"] = articles


def _feeds() -> list[dict]:
    """Return list of {id, name} for all configured digests."""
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
    active_feed = feed or (list(app_config.digests.keys())[0] if app_config.digests else None)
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
            request,
            "archive.html",
            {"digests": [], "feeds": _feeds(), "active_feed": digest_type},
        )
    return await get_digest(request, digest_type, rows[0]["number"])


def _epub_response(row: dict, lang: str, variant: str | None = None) -> Response:
    content, missing = localized_content(row, lang, variant)
    if missing:
        lang = cfg.language if (cfg := app_config.digests.get(row["digest_type"])) else "en"
    digest_output = DigestOutput(**content)
    epub_bytes = generate_epub(
        digest_type=row["digest_type"],
        number=row["number"],
        period_end=row["period_end"],
        digest=digest_output,
        language=lang,
    )
    filename = epub_filename(row["digest_type"], row["number"], lang)
    return Response(
        content=epub_bytes,
        media_type="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/{digest_type}/latest/epub")
async def get_latest_epub(request: Request, digest_type: str):
    """Download latest digest as epub."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
        (digest_type,),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No digests found")
    return _epub_response(dict(rows[0]), request_lang(request), request.query_params.get("v"))


@app.get("/{digest_type}/{number}/epub")
async def get_digest_epub(request: Request, digest_type: str, number: int):
    """Download a specific digest as epub."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? AND number = ?",
        (digest_type, number),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Digest not found")
    return _epub_response(dict(rows[0]), request_lang(request), request.query_params.get("v"))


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
    lang = request_lang(request)
    variant = request.query_params.get("v")
    content, missing = localized_content(digest, lang, variant)
    variants = content_variants(digest, lang)
    digest["content"] = content
    cfg = app_config.digests.get(digest_type)
    digest["name"] = cfg.name if cfg else digest_type
    digest["description"] = cfg.description if cfg else None

    return templates.TemplateResponse(
        request,
        "digest.html",
        {
            "digest": digest,
            "feeds": _feeds(),
            "active_feed": digest_type,
            "missing_translation": missing,
            "variants": variants if len(variants) > 1 else [],
            "current_variant": variant if variant in {v["key"] for v in variants} else lang,
        },
    )


def localized_content(row: dict, lang: str, variant: str | None = None) -> tuple[dict, bool]:
    """Digest content in the language, or the original. Second value: translation missing.

    variant picks a model variant stored next to the translations, e.g. "cs@gemma3:12b"."""
    original = json.loads(row["content"])
    source_lang = cfg.language if (cfg := app_config.digests.get(row["digest_type"])) else "en"
    translations = json.loads(row.get("translations") or "{}")
    if variant and variant.startswith(f"{lang}@") and variant in translations:
        return translations[variant], False
    if lang == source_lang:
        return original, False
    if lang in translations:
        return translations[lang], False
    return original, True


def content_variants(row: dict, lang: str) -> list[dict]:
    """Model variants of the language for the comparison switch: [{key, label}].

    The original is labelled by its synthesis model, a translation by its translating model,
    a variant by its model (it wrote the texts and, in other languages, translated them)."""
    source_lang = cfg.language if (cfg := app_config.digests.get(row["digest_type"])) else "en"
    translations = json.loads(row.get("translations") or "{}")
    base = json.loads(row["content"]) if lang == source_lang else translations.get(lang)
    out = []
    if base:
        meta = base.get("meta", {})
        out.append({"key": lang, "label": meta.get("translated_by") or meta.get("model") or "—"})
    for key in sorted(translations):
        if key.startswith(f"{lang}@"):
            out.append({"key": key, "label": key.split("@", 1)[1]})
    return out


@app.get("/api/digest/{digest_type}/latest")
async def api_latest_digest(digest_type: str, lang: str | None = None):
    """Return latest digest as JSON."""
    rows = await db.execute_fetchall(
        "SELECT * FROM digests WHERE digest_type = ? ORDER BY number DESC LIMIT 1",
        (digest_type,),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No digests found")

    digest = dict(rows[0])
    digest["content"], _ = localized_content(digest, lang or "en")
    digest["translations"] = sorted(json.loads(digest.get("translations") or "{}"))
    return digest


@app.get("/styleguide", response_class=HTMLResponse)
async def styleguide(request: Request):
    """Design kit: tokens and components."""
    return templates.TemplateResponse(request, "styleguide.html", {})


@app.get("/health")
async def health():
    return {"status": "ok"}
