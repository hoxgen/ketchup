"""Full article text for synthesis (and later for local-LLM abstracts).

Order of preference: text already in the DB from an earlier run, full content from the
RSS feed (Medium and many blogs ship it), then a polite fetch of the article page with
text extraction by trafilatura. Pages behind bot protection, consent walls and social
or discussion sites are skipped: the snippet is used instead.
"""

import asyncio
import logging
import re
import warnings
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
import lxml.html
from urllib3.exceptions import DependencyWarning

with warnings.catch_warnings():
    # trafilatura pulls in urllib3's SOCKS support, which warns when PySocks is absent.
    warnings.simplefilter("ignore", DependencyWarning)
    import trafilatura

from src.db.database import Database
from src.models import RawItem
from src.processing.url_normalizer import normalize_url

logger = logging.getLogger(__name__)

MIN_CHARS = 400  # shorter extractions are teasers, cookie notices or errors
MAX_BYTES = 3_000_000
MAX_CONCURRENT = 6
TIMEOUT = 15.0

# Hosts whose pages are not articles (posts, threads) or need JS/consent to show one.
SKIP_HOSTS = (
    "x.com",
    "twitter.com",
    "bsky.app",
    "news.ycombinator.com",
    "reddit.com",
    "news.google.com",
    "youtube.com",
    "youtu.be",
    "github.com",
)
# Text of bot-protection and consent pages that extraction would return as "content".
CHALLENGE_MARKERS = (
    "using a security service to protect itself",
    "just a moment...",
    "enable javascript and cookies to continue",
    "verify you are human",
    "we use cookies and data",
    "access denied",
    "checking your connection",
)


def html_to_text(html: str) -> str:
    """Plain text of an HTML fragment, e.g. an RSS entry's content:encoded."""
    if not html or not html.strip():
        return ""
    try:
        text = lxml.html.fromstring(html).text_content()
    except (ValueError, lxml.etree.ParserError):
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _scrapeable_url(url: str) -> bool:
    host = _host(url)
    return bool(host) and not any(host == h or host.endswith("." + h) for h in SKIP_HOSTS)


def is_scrapeable(item: RawItem) -> bool:
    return _scrapeable_url(item.url)


def _looks_blocked(text: str) -> bool:
    head = text[:600].lower()
    return any(marker in head for marker in CHALLENGE_MARKERS)


def _forbids_ai_input(robots_txt: str) -> bool:
    """Content-Signal (contentsignals.org) in robots.txt: `ai-input=no` forbids feeding the
    page into AI models, which is what the digest does. Read conservatively: any group."""
    for line in robots_txt.splitlines():
        key, _, value = line.partition(":")
        if key.strip().lower() == "content-signal":
            signals = {
                k.strip().lower(): v.strip().lower()
                for k, _, v in (part.partition("=") for part in value.split(","))
            }
            if signals.get("ai-input") == "no":
                return True
    return False


class _Robots:
    """robots.txt per host, fetched once per run. Unreachable robots.txt means allowed."""

    def __init__(self, client: httpx.AsyncClient, user_agent: str):
        self.client = client
        self.user_agent = user_agent
        self._parsers: dict[str, RobotFileParser | None] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        async with self._locks.setdefault(base, asyncio.Lock()):
            if base not in self._parsers:
                parser: RobotFileParser | None = None
                try:
                    resp = await self.client.get(f"{base}/robots.txt", timeout=10.0)
                    if resp.status_code == 200:
                        parser = RobotFileParser()
                        parser.parse(resp.text.splitlines())
                        if _forbids_ai_input(resp.text):
                            parser = RobotFileParser()
                            parser.parse(["User-agent: *", "Disallow: /"])
                except httpx.HTTPError:
                    pass
                self._parsers[base] = parser
        parser = self._parsers[base]
        return parser is None or parser.can_fetch(self.user_agent, url)


async def _scrape(
    client: httpx.AsyncClient, robots: _Robots, item: RawItem, sem: asyncio.Semaphore
) -> str | None:
    if not await robots.allowed(item.url):
        logger.info("Full text: robots.txt disallows %s", item.url)
        return None
    async with sem:
        try:
            resp = await client.get(item.url)
        except httpx.HTTPError as e:
            logger.info("Full text: fetch failed for %s: %s", item.url, e)
            return None
    if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
        logger.info("Full text: %s for %s", resp.status_code, item.url)
        return None
    if len(resp.content) > MAX_BYTES or not _scrapeable_url(str(resp.url)):
        return None  # huge page, or redirected to a consent/social page
    text = await asyncio.to_thread(
        trafilatura.extract, resp.text, url=str(resp.url), include_comments=False
    )
    if not text or len(text) < MIN_CHARS or _looks_blocked(text):
        return None
    return re.sub(r"[ \t]+", " ", text).strip()


async def enrich_with_fulltext(items: list[RawItem], db: Database, user_agent: str) -> None:
    """Fill item.content in place for the given items and store new text in the DB."""
    todo = [it for it in items if not it.content and is_scrapeable(it)]
    if not todo:
        return

    # Reuse text stored by earlier runs.
    urls = [normalize_url(it.url) for it in todo]
    placeholders = ",".join("?" * len(urls))
    rows = await db.execute_fetchall(
        f"SELECT normalized_url, content FROM items "
        f"WHERE content IS NOT NULL AND normalized_url IN ({placeholders})",
        tuple(urls),
    )
    stored = {r["normalized_url"]: r["content"] for r in rows}
    missing = []
    for it, url in zip(todo, urls, strict=True):
        if url in stored:
            it.content = stored[url]
        else:
            missing.append((it, url))

    sem = asyncio.Semaphore(MAX_CONCURRENT)
    async with httpx.AsyncClient(
        timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": user_agent}
    ) as client:
        robots = _Robots(client, user_agent)
        texts = await asyncio.gather(*(_scrape(client, robots, it, sem) for it, _ in missing))

    got = 0
    for (it, url), text in zip(missing, texts, strict=True):
        if text:
            it.content = text
            got += 1
            await db.execute("UPDATE items SET content = ? WHERE normalized_url = ?", (text, url))
    logger.info(
        "Full text: %d from DB, %d scraped, %d without (of %d scrapeable)",
        len(stored),
        got,
        len(missing) - got,
        len(todo),
    )
