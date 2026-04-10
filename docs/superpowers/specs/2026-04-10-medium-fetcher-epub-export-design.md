# Design: Medium Fetcher + epub Export

**Date:** 2026-04-10  
**Status:** Approved

---

## Overview

Two independent features added to the Ketchup digest pipeline:

1. **Medium Fetcher** — new source type that fetches articles from Medium publications and tag feeds, enriched with clap count via page scraping.
2. **epub Export** — new publisher that generates a downloadable epub from any digest, accessible via web endpoint and download button on the digest page.

---

## 1. Medium Fetcher

### Module

`src/fetchers/medium.py` — `MediumFetcher(BaseFetcher)`

### Behaviour

1. Parse RSS feed (feedparser, same as existing `RSSFetcher`)
2. Map entries → `RawItem` with `score=None`
3. For each item: HTTP GET the article page, extract clap count from Apollo state JSON embedded in a `<script>` tag
4. Set `score = clap_count`; fallback to `score=None` on scrape failure (item kept, no engagement signal)
5. Return enriched items

### Clap count extraction

Medium embeds Apollo state as JSON in a `<script>` tag. The clap count is accessible as `clapCount` within that structure. Extraction uses regex to find the script block, then `json.loads`. This is fragile by nature — scrape failure is caught and logged, item is not dropped.

### Rate limiting

- `asyncio.sleep(0.5)` between article page requests
- Configurable `max_items_per_feed` (default 20) limits how many articles get enriched per feed

### Config (`config.yaml` — `sources.medium` block, consistent with existing `sources.reddit` / `sources.rss`)

```yaml
sources:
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

`fetch_claps: false` disables page scraping (RSS only, no enrichment).

### Integration into pipeline

`MediumFetcher` is instantiated alongside `RedditFetcher`, `HackerNewsFetcher`, and `RSSFetcher` in `src/pipeline.py`. Its output flows into the existing `Aggregator` unchanged — `RawItem` schema is the same, `source_type = "medium"`.

### Error handling

| Scenario | Handling |
|---|---|
| RSS feed unreachable | Log warning, skip feed, continue |
| Article page fetch fails | Log warning, `score=None`, item kept |
| Clap count not found in page | Log debug, `score=None`, item kept |
| Rate limit / 429 from Medium | Log warning, stop enriching remaining items in feed |

---

## 2. epub Export

### Module

`src/publishing/epub_generator.py`

Uses `ebooklib`. Input: `DigestOutput` Pydantic model (already exists). Output: `bytes` (epub content).

### epub Structure

| Chapter | Content |
|---|---|
| 0 — Cover / Intro | Digest title, period, intro paragraph, meta (sources, items, model) |
| 1…N — Sections | One chapter per section (e.g. "AI & LLM", "UX & Frontend"). Each item: headline, summary, why it matters, source links with score/claps |
| Last — Honorable Mentions | List with headline and URL |

### Web endpoints (FastAPI)

```
GET /{digest_type}/latest/epub       → epub of latest digest
GET /{digest_type}/{number}/epub     → epub of specific digest
```

Response: `application/epub+zip`, `Content-Disposition: attachment; filename="ux-tech-7.epub"`.

Both endpoints load the digest from DB and call `epub_generator.generate(digest)`.

### Web UI

Download button added to `templates/digest.html`, next to the existing share button:

```html
<a href="/ux-tech/7/epub" class="btn-download">Download epub</a>
```

Plain `<a>` tag — no JavaScript required.

### New dependency

```
ebooklib>=0.18
```

Added to `pyproject.toml`.

---

## Implementation scope

| Component | Change type |
|---|---|
| `src/fetchers/medium.py` | New file |
| `src/pipeline.py` | Add MediumFetcher instantiation |
| `src/config.py` | Add Medium config model |
| `config.yaml` | Add medium section to ux-tech digest |
| `src/publishing/epub_generator.py` | New file |
| `src/main.py` | Add epub endpoints |
| `templates/digest.html` | Add download button |
| `pyproject.toml` | Add ebooklib dependency |
| `tests/test_medium_fetcher.py` | New file (mocked responses) |
| `tests/test_epub_generator.py` | New file (snapshot test) |
| `static/style.css` | Add Medium badge color (`#02b875`) |

---

## Out of scope (post-MVP)

- Automatic Kindle delivery via email (Send to Kindle)
- Clap count caching to avoid re-scraping on epub regeneration
- Medium member-only article handling (paywall)
- Cross-digest dedup for Medium articles appearing in multiple tag feeds
