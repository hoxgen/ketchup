# Medium Fetcher + epub Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Medium publications/tag feeds as a new source (with clap-count enrichment) and enable downloading any digest as an epub file.

**Architecture:** Two independent features. `MediumFetcher` extends the existing fetcher pattern — feedparser for RSS parsing, httpx for per-article clap enrichment. The epub publisher is a new `generate_epub()` function that converts a `DigestOutput` to bytes via `ebooklib`, wired into two new FastAPI endpoints and a download link in the digest template.

**Tech Stack:** Python 3.12, feedparser (already installed), httpx (already installed), ebooklib (new dependency), FastAPI, Jinja2.

---

## File Map

| File | Action | Purpose |
|---|---|---|
| `src/config.py` | Modify | Add `MediumFeedConfig`, `MediumSourceConfig`; extend `SourcesConfig` |
| `src/fetchers/medium.py` | Create | `MediumFetcher` — RSS parse + clap enrichment |
| `src/pipeline.py` | Modify | Instantiate `MediumFetcher` when medium sources configured |
| `config.yaml` | Modify | Add `sources.medium` to design digest |
| `src/publishing/epub_generator.py` | Create | `generate_epub()` — `DigestOutput` → epub bytes |
| `src/main.py` | Modify | Add epub download endpoints, import `generate_epub` |
| `templates/digest.html` | Modify | Add epub download button |
| `static/style.css` | Modify | Add `.source-medium` badge colour |
| `pyproject.toml` | Modify | Add `ebooklib>=0.18` dependency |
| `tests/test_medium_fetcher.py` | Create | Unit tests with mocked feedparser + httpx |
| `tests/test_epub_generator.py` | Create | Unit test — epub bytes contain expected content |

---

## Part A — Medium Fetcher

### Task 1: Config models for Medium source

**Files:**
- Modify: `src/config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py — add to existing file (or run after adding the new models)
# We'll verify the new config models parse correctly from a dict.
```

Open `tests/test_config.py` and add at the end:

```python
def test_medium_source_config_parses():
    from src.config import MediumSourceConfig, MediumFeedConfig
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        max_items_per_feed=15,
        fetch_claps=False,
    )
    assert config.feeds[0].name == "UX Collective"
    assert config.max_items_per_feed == 15
    assert config.fetch_claps is False


def test_sources_config_medium_optional():
    from src.config import SourcesConfig
    config = SourcesConfig()
    assert config.medium is None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_config.py::test_medium_source_config_parses -v
```

Expected: `FAILED` — `ImportError: cannot import name 'MediumSourceConfig'`

- [ ] **Step 3: Add models to `src/config.py`**

After the `RSSSourceConfig` class, add:

```python
class MediumFeedConfig(BaseModel):
    url: str
    name: str


class MediumSourceConfig(BaseModel):
    feeds: list[MediumFeedConfig] = []
    max_items_per_feed: int = 20
    fetch_claps: bool = True
```

Then update `SourcesConfig`:

```python
class SourcesConfig(BaseModel):
    reddit: RedditSourceConfig = RedditSourceConfig()
    hackernews: Optional[HackerNewsSourceConfig] = None
    rss: RSSSourceConfig = RSSSourceConfig()
    medium: Optional[MediumSourceConfig] = None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_config.py -v
```

Expected: all config tests pass.

- [ ] **Step 5: Commit**

```bash
git add src/config.py tests/test_config.py
git commit -m "feat(config): add MediumFeedConfig and MediumSourceConfig models"
```

---

### Task 2: MediumFetcher — RSS parsing (without clap enrichment)

**Files:**
- Create: `src/fetchers/medium.py`
- Create: `tests/test_medium_fetcher.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_medium_fetcher.py`:

```python
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.config import MediumFeedConfig, MediumSourceConfig


MEDIUM_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>UX Collective</title>
    <link>https://uxdesign.cc</link>
    <item>
      <title>Companies want three types of designers in 2026</title>
      <link>https://uxdesign.cc/companies-want-three-types-abc123</link>
      <guid>https://uxdesign.cc/companies-want-three-types-abc123</guid>
      <author>Nurkhon</author>
      <pubDate>Tue, 08 Apr 2026 10:00:00 GMT</pubDate>
      <description>The head of design at Claude named three archetypes</description>
    </item>
    <item>
      <title>Old article from last month</title>
      <link>https://uxdesign.cc/old-article-xyz</link>
      <guid>https://uxdesign.cc/old-article-xyz</guid>
      <pubDate>Mon, 01 Mar 2026 10:00:00 GMT</pubDate>
      <description>Old content</description>
    </item>
  </channel>
</rss>"""


def _parsed_feed(xml: str):
    import feedparser
    return feedparser.parse(xml)


async def test_medium_fetcher_returns_raw_items():
    import feedparser
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        since = datetime(2026, 4, 1, tzinfo=UTC)
        items = await fetcher.fetch(since)

    assert len(items) == 1
    item = items[0]
    assert item.source_type == "medium"
    assert item.source_name == "UX Collective"
    assert item.title == "Companies want three types of designers in 2026"
    assert item.url == "https://uxdesign.cc/companies-want-three-types-abc123"
    assert item.score is None
    assert item.comment_count is None


async def test_medium_fetcher_filters_by_since():
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        since = datetime(2026, 4, 1, tzinfo=UTC)
        items = await fetcher.fetch(since)

    # Only the April article should pass the since filter
    assert len(items) == 1
    assert "2026" in items[0].title or "three types" in items[0].title


async def test_medium_fetcher_handles_broken_feed():
    broken = MagicMock()
    broken.entries = []
    broken.bozo = True

    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://broken.example.com/feed", name="Broken")],
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=broken):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert items == []


async def test_medium_fetcher_respects_max_items_per_feed():
    # Feed with 3 entries but max_items_per_feed=2
    xml = """<?xml version="1.0"?><rss version="2.0"><channel><title>Test</title>
    <item><title>A</title><link>https://medium.com/a</link><guid>a</guid><pubDate>Thu, 09 Apr 2026 10:00:00 GMT</pubDate></item>
    <item><title>B</title><link>https://medium.com/b</link><guid>b</guid><pubDate>Thu, 09 Apr 2026 11:00:00 GMT</pubDate></item>
    <item><title>C</title><link>https://medium.com/c</link><guid>c</guid><pubDate>Thu, 09 Apr 2026 12:00:00 GMT</pubDate></item>
    </channel></rss>"""
    parsed = _parsed_feed(xml)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://medium.com/feed/tag/ux", name="UX tag")],
        max_items_per_feed=2,
        fetch_claps=False,
    )

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed):
        from src.fetchers.medium import MediumFetcher
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert len(items) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_medium_fetcher.py -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'src.fetchers.medium'`

- [ ] **Step 3: Create `src/fetchers/medium.py`**

```python
import asyncio
import calendar
import logging
import re
from datetime import UTC, datetime

import feedparser
import httpx

from src.config import MediumFeedConfig, MediumSourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)


class MediumFetcher(BaseFetcher):
    def __init__(self, config: MediumSourceConfig):
        self.config = config

    async def fetch(self, since: datetime) -> list[RawItem]:
        items: list[RawItem] = []
        for feed_config in self.config.feeds:
            feed_items = self._parse_feed(feed_config, since)
            items.extend(feed_items)

        if self.config.fetch_claps and items:
            items = await self._enrich_with_claps(items)

        logger.info("Medium: fetched %d items from %d feeds", len(items), len(self.config.feeds))
        return items

    def _parse_feed(self, feed_config: MediumFeedConfig, since: datetime) -> list[RawItem]:
        feed = feedparser.parse(feed_config.url)

        if feed.bozo and not feed.entries:
            logger.warning("Medium feed error for %s: %s", feed_config.url,
                           getattr(feed, "bozo_exception", "unknown"))
            return []

        items: list[RawItem] = []
        for entry in feed.entries[: self.config.max_items_per_feed]:
            published = self._parse_date(entry)
            if published and published < since:
                continue
            url = entry.get("link", "")
            if not url:
                continue
            items.append(RawItem(
                source_type="medium",
                source_name=feed_config.name,
                external_id=entry.get("id", url),
                url=url,
                title=entry.get("title", ""),
                score=None,
                comment_count=None,
                author=entry.get("author"),
                published_at=published,
                snippet=entry.get("summary", "")[:500] or None,
                discussion_url=None,
            ))

        logger.info("Medium %s: %d items", feed_config.name, len(items))
        return items

    async def _enrich_with_claps(self, items: list[RawItem]) -> list[RawItem]:
        """Fetch each article page and extract clap count. Failures are non-fatal."""
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            for item in items:
                try:
                    response = await client.get(
                        item.url, headers={"User-Agent": "ketchup/0.1"}
                    )
                    claps = self._extract_clap_count(response.text)
                    if claps is not None:
                        item.score = claps
                        logger.debug("Medium claps for %s: %d", item.url, claps)
                except Exception as exc:
                    logger.warning("Failed to fetch claps for %s: %s", item.url, exc)
                await asyncio.sleep(0.5)

        return items

    @staticmethod
    def _extract_clap_count(html: str) -> int | None:
        match = re.search(r'"clapCount"\s*:\s*(\d+)', html)
        if match:
            return int(match.group(1))
        return None

    @staticmethod
    def _parse_date(entry) -> datetime | None:
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.published_parsed), tz=UTC)
        if hasattr(entry, "updated_parsed") and entry.updated_parsed:
            return datetime.fromtimestamp(calendar.timegm(entry.updated_parsed), tz=UTC)
        return None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_medium_fetcher.py -v
```

Expected: all 4 tests pass.

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/medium.py tests/test_medium_fetcher.py
git commit -m "feat(fetchers): add MediumFetcher with RSS parsing"
```

---

### Task 3: Clap count enrichment tests

**Files:**
- Modify: `tests/test_medium_fetcher.py`

- [ ] **Step 1: Add clap enrichment tests**

Append to `tests/test_medium_fetcher.py`:

```python
from unittest.mock import AsyncMock


async def test_extract_clap_count_found():
    from src.fetchers.medium import MediumFetcher
    html = '...some page..."clapCount":387,"responseCount":5...'
    assert MediumFetcher._extract_clap_count(html) == 387


async def test_extract_clap_count_not_found():
    from src.fetchers.medium import MediumFetcher
    html = "<html><body>No claps here</body></html>"
    assert MediumFetcher._extract_clap_count(html) is None


async def test_medium_fetcher_enriches_claps():
    from src.fetchers.medium import MediumFetcher
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=True,
    )

    mock_response = MagicMock()
    mock_response.text = '"clapCount":160,"responseCount":5'

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed), \
         patch("src.fetchers.medium.httpx.AsyncClient", return_value=mock_client), \
         patch("src.fetchers.medium.asyncio.sleep", new_callable=AsyncMock):
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert len(items) == 1
    assert items[0].score == 160


async def test_medium_fetcher_clap_failure_keeps_item():
    """Item is kept with score=None when clap fetch fails."""
    from src.fetchers.medium import MediumFetcher
    parsed = _parsed_feed(MEDIUM_RSS_XML)
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        fetch_claps=True,
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(side_effect=Exception("connection refused"))

    with patch("src.fetchers.medium.feedparser.parse", return_value=parsed), \
         patch("src.fetchers.medium.httpx.AsyncClient", return_value=mock_client), \
         patch("src.fetchers.medium.asyncio.sleep", new_callable=AsyncMock):
        fetcher = MediumFetcher(config)
        items = await fetcher.fetch(datetime(2026, 4, 1, tzinfo=UTC))

    assert len(items) == 1
    assert items[0].score is None
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
pytest tests/test_medium_fetcher.py -v
```

Expected: all 8 tests pass.

- [ ] **Step 3: Commit**

```bash
git add tests/test_medium_fetcher.py
git commit -m "test(fetchers): add clap enrichment tests for MediumFetcher"
```

---

### Task 4: Wire MediumFetcher into pipeline + update config.yaml

**Files:**
- Modify: `src/pipeline.py`
- Modify: `config.yaml`

- [ ] **Step 1: Add Medium fetching block to `src/pipeline.py`**

Add import at the top of `src/pipeline.py`:

```python
from src.fetchers.medium import MediumFetcher
```

Then add after the existing RSS block (after `if digest_config.sources.rss.feeds:`):

```python
    if digest_config.sources.medium is not None and digest_config.sources.medium.feeds:
        fetcher = MediumFetcher(config=digest_config.sources.medium)
        items = await fetcher.fetch(since)
        all_items.extend(items)
```

- [ ] **Step 2: Add Medium badge colour to `static/style.css`**

Find the section in `static/style.css` where source badges are defined (look for `.source-hackernews` or `.source-reddit`) and add:

```css
.source-medium { background: #02b875; color: #fff; }
```

- [ ] **Step 3: Add medium sources to `config.yaml`**

In the `design` digest, add a `medium` block under `sources`:

```yaml
      medium:
        feeds:
          - url: "https://uxdesign.cc/feed"
            name: "UX Collective"
          - url: "https://uxplanet.org/feed"
            name: "UX Planet"
          - url: "https://bootcamp.uxdesign.cc/feed"
            name: "Bootcamp"
          - url: "https://medium.com/feed/tag/ux-design"
            name: "Medium: ux-design"
          - url: "https://medium.com/feed/tag/artificial-intelligence"
            name: "Medium: AI"
        max_items_per_feed: 20
        fetch_claps: true
```

- [ ] **Step 4: Run full test suite**

```bash
pytest -v
```

Expected: all tests pass (pipeline test uses mocked fetchers so no real HTTP calls).

- [ ] **Step 5: Commit**

```bash
git add src/pipeline.py config.yaml static/style.css
git commit -m "feat(pipeline): wire MediumFetcher into pipeline, add Medium sources to design digest"
```

---

## Part B — epub Export

### Task 5: Install ebooklib and create epub generator

**Files:**
- Modify: `pyproject.toml`
- Create: `src/publishing/epub_generator.py`
- Create: `tests/test_epub_generator.py`

- [ ] **Step 1: Add ebooklib dependency**

In `pyproject.toml`, add to the `dependencies` list:

```toml
"ebooklib>=0.18",
```

Install it:

```bash
pip install ebooklib>=0.18
```

- [ ] **Step 2: Write failing test**

Create `tests/test_epub_generator.py`:

```python
from src.models import DigestItem, DigestMeta, DigestOutput, DigestSection, DigestSource, HonorableMention


def _make_digest() -> DigestOutput:
    return DigestOutput(
        intro="This week was dominated by design and AI news.",
        sections=[
            DigestSection(
                title="AI & Design",
                items=[
                    DigestItem(
                        headline="Companies want three types of designers in 2026",
                        summary="The head of design at Claude named three archetypes that companies now seek.",
                        why_it_matters="Designers need to understand which archetype fits their career goals.",
                        tags=["design", "ai", "career"],
                        difficulty="quick_read",
                        sources=[
                            DigestSource(
                                platform="medium",
                                url="https://uxdesign.cc/companies-want-abc123",
                                score=160,
                                comment_count=None,
                                published_relative="2 days ago",
                            )
                        ],
                        original_url="https://uxdesign.cc/companies-want-abc123",
                    )
                ],
            )
        ],
        honorable_mentions=[
            HonorableMention(
                headline="Vibe Design is here",
                url="https://uxdesign.cc/vibe-design",
                platform="medium",
            )
        ],
        meta=DigestMeta(
            sources_processed=5,
            items_fetched=80,
            items_selected=1,
            model="gpt-4o-mini",
            generated_at="2026-04-10T18:00:00Z",
        ),
    )


def test_generate_epub_returns_bytes():
    from src.publishing.epub_generator import generate_epub
    result = generate_epub(
        digest_type="design",
        number=7,
        period_end="2026-04-10",
        digest=_make_digest(),
    )
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_generate_epub_is_valid_epub():
    """epub files start with the PK zip magic bytes."""
    from src.publishing.epub_generator import generate_epub
    result = generate_epub(
        digest_type="design",
        number=7,
        period_end="2026-04-10",
        digest=_make_digest(),
    )
    # epub is a ZIP archive — starts with PK\x03\x04
    assert result[:4] == b"PK\x03\x04"


def test_generate_epub_filename():
    """Verify the suggested filename helper returns a predictable name."""
    from src.publishing.epub_generator import epub_filename
    assert epub_filename("design", 7) == "ketchup-design-7.epub"
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
pytest tests/test_epub_generator.py -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'src.publishing.epub_generator'`

- [ ] **Step 4: Create `src/publishing/epub_generator.py`**

```python
import os
import tempfile

from ebooklib import epub

from src.models import DigestOutput


def epub_filename(digest_type: str, number: int) -> str:
    return f"ketchup-{digest_type}-{number}.epub"


def generate_epub(
    digest_type: str,
    number: int,
    period_end: str,
    digest: DigestOutput,
) -> bytes:
    """Convert a DigestOutput to epub bytes."""
    book = epub.EpubBook()
    book.set_identifier(f"{digest_type}-{number}")
    book.set_title(f"Ketchup #{number} — {digest_type}")
    book.set_language("en")

    chapters: list[epub.EpubHtml] = []

    # Chapter 0: Introduction
    intro_ch = epub.EpubHtml(title="Introduction", file_name="intro.xhtml", lang="en")
    intro_ch.content = (
        f"<html><body>"
        f"<h1>Ketchup #{number}</h1>"
        f"<p><em>Week of {period_end}</em></p>"
        f"<p>{digest.intro}</p>"
        f"<p>Sources: {digest.meta.sources_processed} · "
        f"Items fetched: {digest.meta.items_fetched} · "
        f"Selected: {digest.meta.items_selected} · "
        f"Model: {digest.meta.model}</p>"
        f"</body></html>"
    )
    book.add_item(intro_ch)
    chapters.append(intro_ch)

    # One chapter per section
    for i, section in enumerate(digest.sections):
        items_html = ""
        for item in section.items:
            sources_parts = []
            for s in item.sources:
                score_str = f" ({s.score} claps)" if s.score else ""
                sources_parts.append(f'<a href="{s.url}">{s.platform}{score_str}</a>')
            sources_html = " · ".join(sources_parts)

            items_html += (
                f"<article style='margin-bottom:2em;'>"
                f"<h2><a href='{item.original_url}'>{item.headline}</a></h2>"
                f"<p>{item.summary}</p>"
                f"<p><em>Why it matters:</em> {item.why_it_matters}</p>"
                f"<p>{sources_html}</p>"
                f"</article>"
            )

        ch = epub.EpubHtml(title=section.title, file_name=f"section-{i}.xhtml", lang="en")
        ch.content = f"<html><body><h1>{section.title}</h1>{items_html}</body></html>"
        book.add_item(ch)
        chapters.append(ch)

    # Honorable Mentions chapter
    if digest.honorable_mentions:
        mentions_html = "<ul>" + "".join(
            f'<li><a href="{m.url}">{m.headline}</a> <em>({m.platform})</em></li>'
            for m in digest.honorable_mentions
        ) + "</ul>"
        mentions_ch = epub.EpubHtml(
            title="Honorable Mentions", file_name="mentions.xhtml", lang="en"
        )
        mentions_ch.content = (
            f"<html><body><h1>Honorable Mentions</h1>{mentions_html}</body></html>"
        )
        book.add_item(mentions_ch)
        chapters.append(mentions_ch)

    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + chapters

    # Write to temp file and read back as bytes
    with tempfile.NamedTemporaryFile(suffix=".epub", delete=False) as f:
        tmp_path = f.name
    try:
        epub.write_epub(tmp_path, book)
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        os.unlink(tmp_path)
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/test_epub_generator.py -v
```

Expected: all 3 tests pass.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml src/publishing/epub_generator.py tests/test_epub_generator.py
git commit -m "feat(publishing): add epub generator using ebooklib"
```

---

### Task 6: epub download endpoints in FastAPI

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: Add imports to `src/main.py`**

Add to the existing imports at the top of `src/main.py`:

```python
from fastapi.responses import Response

from src.models import DigestOutput
from src.publishing.epub_generator import epub_filename, generate_epub
```

- [ ] **Step 2: Add `_epub_response` helper and endpoints**

Add the helper function and two endpoints **before** the `/{digest_type}/{number}` route (to avoid routing ambiguity with the `epub` path segment):

```python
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
```

- [ ] **Step 3: Run tests to verify nothing is broken**

```bash
pytest tests/test_web.py -v
```

Expected: all existing web tests pass.

- [ ] **Step 4: Commit**

```bash
git add src/main.py
git commit -m "feat(web): add epub download endpoints"
```

---

### Task 7: Download button in digest template

**Files:**
- Modify: `templates/digest.html`

- [ ] **Step 1: Add download link to `templates/digest.html`**

In `templates/digest.html`, find the `<footer class="digest-meta">` block and add the download link before the closing `</footer>` tag:

```html
    <footer class="digest-meta">
        <p>
            Processed {{ digest.content.meta.sources_processed }} sources ·
            {{ digest.content.meta.items_fetched }} items ·
            {{ digest.content.meta.items_selected }} selected ·
            Generated by {{ digest.content.meta.model }}
        </p>
        <a href="/{{ digest.digest_type }}/{{ digest.number }}/epub" class="btn-epub">Download epub</a>
    </footer>
```

- [ ] **Step 2: Add `.btn-epub` styles to `static/style.css`**

Find an appropriate place in `static/style.css` (e.g., near button styles) and add:

```css
.btn-epub {
    display: inline-block;
    margin-top: 0.75rem;
    padding: 0.4rem 0.9rem;
    border: 1px solid var(--color-border, #ddd);
    border-radius: 4px;
    font-size: 0.85rem;
    color: var(--color-text-secondary, #555);
    text-decoration: none;
}
.btn-epub:hover {
    border-color: var(--color-text, #333);
    color: var(--color-text, #333);
}
```

- [ ] **Step 3: Smoke-test the server locally**

```bash
uvicorn src.main:app --reload
```

Open `http://localhost:8000` in a browser. Verify:
- Download epub link appears in the digest footer
- Clicking it downloads a `.epub` file
- The epub opens correctly in a reader (Calibre, Apple Books, etc.)

- [ ] **Step 4: Run full test suite one final time**

```bash
pytest -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add templates/digest.html static/style.css
git commit -m "feat(web): add epub download button to digest page"
```
