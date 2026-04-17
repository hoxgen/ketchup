# Ketchup

AI-generated weekly news digests from community sources (Reddit, Hacker News, RSS, Medium, X/Twitter).

Fetches posts from configured sources, deduplicates by URL, scores them for relevance with a cheap LLM (triage), synthesizes the survivors into a structured digest, and publishes it as a web page and epub download.

## Quick Start

```bash
# Clone and set up
git clone https://github.com/hoxgen/ketchup.git
cd ketchup
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env — set at minimum LLM_API_KEY (OpenAI key)

# Generate a digest
python scripts/run_pipeline.py --digest design

# View it
uvicorn src.main:app --port 8000
# Open http://localhost:8000
```

## Configuration

### `.env` — secrets and infrastructure

| Variable | Required | Description |
|---|---|---|
| `LLM_API_KEY` | Yes | OpenAI API key |
| `LLM_MODEL` | No | Model to use (default: `gpt-4o-mini`) |
| `REDDIT_USER_AGENT` | No | User-Agent for Reddit API (default: `ketchup/0.1`) |
| `DATABASE_PATH` | No | SQLite path (default: `data/ketchup.db`) |
| `DIGEST_OUTPUT_DIR` | No | Static HTML output (default: `data/digests`) |

### `config.yaml` — digest definitions

Each digest defines its sources (subreddits, HN filters, RSS feeds, Medium feeds, X handles/searches), schedule, and LLM prompts. See the included `design` digest as an example.

Each digest can override the default lookback window:

```yaml
window_days: 7   # AppConfig default

digests:
  security:
    name: "Security Weekly"
    window_days: 30    # overrides AppConfig.window_days for this digest only
    ...
```

## Debug

Hidden page listing every fetched item with scores and source metadata:

```
GET /debug/items?days=7&source=x
```

- `days` — `fetched_at` lookback window (default `7`)
- `source` — filter by `source_type`: `x`, `reddit`, `hackernews`, `rss`, `medium` (optional)

Not linked from navigation — open the URL directly after a pipeline run.

## Commands

```bash
# Fetch-only (daily) — populates items table without LLM call
python scripts/fetch_all.py                 # all digests
python scripts/fetch_all.py --digest design # one digest

# Full pipeline (weekly) — fetch + synth + publish
python scripts/run_pipeline.py --digest design
python scripts/run_pipeline.py              # all digests that are due

# Cron recipe (daily fetch at 05:00 local)
# crontab -e
# 0 5 * * * cd /path/to/ketchup && .venv/bin/python scripts/fetch_all.py >> logs/fetch.log 2>&1

# Start web server (development)
uvicorn src.main:app --reload --port 8000

# Test fetchers manually
python scripts/test_fetch.py --source hackernews
python scripts/test_fetch.py --source reddit
python scripts/test_fetch.py --source rss

# Run tests
pytest

# Lint and format
ruff check .
ruff format .
```

## Project Structure

```
src/
  config.py              # Settings (.env) + digest config (config.yaml)
  models.py              # RawItem, DigestOutput and sub-models
  main.py                # FastAPI web server
  pipeline.py            # Pipeline orchestrator
  db/
    database.py          # SQLite async wrapper
    migrations.py        # Schema definition
  fetchers/
    base.py              # BaseFetcher ABC
    reddit.py            # Reddit JSON API
    hackernews.py        # HN Algolia API
    rss.py               # RSS/Atom via feedparser
    medium.py            # Medium RSS feeds
    x.py                 # X/Twitter handles + searches
  processing/
    url_normalizer.py    # URL normalization for dedup
    aggregator.py        # Dedup + cross-source merge
    triage.py            # Cheap LLM relevance scoring (1–5), filters before synth
    synthesizer.py       # OpenAI LLM synthesis
  publishing/
    html_generator.py    # Static HTML generation
    epub_generator.py    # epub download per digest
  scheduler.py           # Daily fetch + weekly synth background tasks

templates/               # Jinja2 templates (base, digest, archive)
static/                  # CSS + JS
prompts/                 # LLM system prompts per digest
scripts/                 # CLI tools
```

## Stack

Python 3.12+, FastAPI, SQLite (aiosqlite), Jinja2, httpx, feedparser, OpenAI API, Pydantic

## License

Private project.
