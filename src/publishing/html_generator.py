import json
import logging
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape

logger = logging.getLogger(__name__)


def _urlhost(url: str) -> str:
    try:
        host = urlparse(url).netloc
        return host.removeprefix("www.") or url
    except Exception:
        return url


def _nl2br(value: str) -> Markup:
    return Markup("<br>".join(escape(line) for line in (value or "").split("\n")))


def _format_date_range(start: str, end: str) -> str:
    try:
        s = date.fromisoformat(start)
        e = date.fromisoformat(end)
        sm, sd, sy = s.strftime("%b"), str(s.day), str(s.year)
        em, ed, ey = e.strftime("%b"), str(e.day), str(e.year)
        if s.year != e.year:
            return f"{sm} {sd}, {sy} – {em} {ed}, {ey}"
        if s.month != e.month:
            return f"{sm} {sd} – {em} {ed}, {ey}"
        return f"{sm} {sd} – {ed}, {ey}"
    except Exception:
        return f"{start} – {end}"


def generate_static_html(digest_row: dict, output_dir: Path) -> Path:
    """Render digest to static HTML file.

    Args:
        digest_row: Dict from DB with digest data (content is already parsed JSON dict)
        output_dir: Base output directory for static files

    Returns:
        Path to the generated HTML file
    """
    env = Environment(loader=FileSystemLoader("templates"), autoescape=True)
    env.filters["urlhost"] = _urlhost
    env.filters["nl2br"] = _nl2br
    env.filters["format_date_range"] = _format_date_range
    template = env.get_template("digest.html")

    # Ensure content is parsed
    digest = dict(digest_row)
    if isinstance(digest.get("content"), str):
        digest["content"] = json.loads(digest["content"])

    # Render — pass a mock request since Jinja2 template expects it for base.html
    # For static generation, we use relative paths
    html = template.render(digest=digest, request=None)

    # Fix static paths for standalone HTML
    html = html.replace('href="/static/', 'href="../../static/')
    html = html.replace('src="/static/', 'src="../../static/')
    html = html.replace('href="/', 'href="../../')

    # Save to output_dir/{digest_type}/{number}.html
    digest_dir = output_dir / digest["digest_type"]
    digest_dir.mkdir(parents=True, exist_ok=True)
    output_path = digest_dir / f"{digest['number']}.html"
    output_path.write_text(html)

    logger.info("Static HTML generated: %s", output_path)
    return output_path
