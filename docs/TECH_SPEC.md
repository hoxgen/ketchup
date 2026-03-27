# Zprávy pro mě — Technical Specification

## Overview

AI-generated digest pipeline: collect → deduplicate → synthesize → publish → notify.

Multi-digest architecture from day one. Each digest has its own sources, schedule, LLM prompt, language, and output. MVP ships with one digest (`ux-tech`), but adding a new digest = config block + prompt file, zero code changes.

Single-user MVP. No auth, no multi-tenancy, no personalization UI.

---

## 1. Architecture

```
┌──────────────────────────────────────────────────────────┐
│              ORCHESTRATOR (cron / CLI)                    │
│  Reads config → selects digests due today → runs each    │
│                                                          │
│  ┌────────────────────────────────────────────────────┐  │
│  │              PER-DIGEST PIPELINE                    │  │
│  │                                                    │  │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐            │  │
│  │  │ Reddit  │  │   HN    │  │  RSS    │            │  │
│  │  │ Fetcher │  │ Fetcher │  │ Fetcher │            │  │
│  │  └────┬────┘  └────┬────┘  └────┬────┘            │  │
│  │       │            │            │                  │  │
│  │       └────────────┼────────────┘                  │  │
│  │                    ▼                               │  │
│  │          ┌─────────────────┐                       │  │
│  │          │   Aggregator    │                       │  │
│  │          │  (dedup + norm) │                       │  │
│  │          └────────┬────────┘                       │  │
│  │                   ▼                                │  │
│  │          ┌─────────────────┐                       │  │
│  │          │  LLM Synthesis  │                       │  │
│  │          │  (per-digest    │                       │  │
│  │          │   prompt file)  │                       │  │
│  │          └────────┬────────┘                       │  │
│  │                   ▼                                │  │
│  │          ┌─────────────────┐                       │  │
│  │          │   Publisher     │                       │  │
│  │          │  (HTML gen +    │                       │  │
│  │          │   Telegram)     │                       │  │
│  │          └─────────────────┘                       │  │
│  └────────────────────────────────────────────────────┘  │
│                                                          │
└──────────────────────────────────────────────────────────┘

┌─────────────────┐     ┌─────────────────┐
│    SQLite DB     │     │   FastAPI Web    │
│  (items, digests,│     │  (serves HTML,   │
│   seen URLs)     │     │   digest archive)│
└─────────────────┘     └─────────────────┘
```

---

## 2. Project Structure

```
zpravy-pro-me/
├── README.md
├── pyproject.toml
├── .env.example
├── .env                          # local only, gitignored
│
├── src/
│   ├── __init__.py
│   ├── main.py                   # FastAPI app entry point
│   ├── config.py                 # Settings from env vars
│   │
│   ├── fetchers/                 # Data collection modules
│   │   ├── __init__.py
│   │   ├── base.py               # Abstract base fetcher
│   │   ├── reddit.py             # Reddit API client
│   │   ├── hackernews.py         # HN Algolia API client
│   │   └── rss.py                # RSS/Atom feed parser
│   │
│   ├── processing/               # Data processing
│   │   ├── __init__.py
│   │   ├── aggregator.py         # Cross-source dedup + normalization
│   │   ├── url_normalizer.py     # URL canonicalization
│   │   └── synthesizer.py        # LLM digest generation
│   │
│   ├── publishing/               # Output delivery
│   │   ├── __init__.py
│   │   ├── html_generator.py     # Jinja2 template rendering
│   │   └── telegram.py           # Telegram bot notification
│   │
│   ├── db/                       # Database layer
│   │   ├── __init__.py
│   │   ├── models.py             # SQLite schema + queries
│   │   └── database.py           # Connection management
│   │
│   └── pipeline.py               # Orchestrates per-digest pipeline run
│
├── templates/                    # Jinja2 HTML templates
│   ├── base.html
│   ├── digest.html               # Single digest page
│   └── archive.html              # Digest listing
│
├── static/                       # CSS, minimal JS
│   ├── style.css
│   └── share.js                  # Web Share API + copy fallback
│
├── config.yaml                   # Multi-digest configuration
│
├── prompts/                      # LLM prompt templates (one per digest)
│   ├── ux-tech.md                # UX & AI Weekly prompt
│   ├── ceske-zpravy.md           # České zprávy prompt (post-MVP)
│   └── eu-legislativa.md         # EU Tech Legislativa prompt (post-MVP)
│
├── tests/
│   ├── test_fetchers.py
│   ├── test_aggregator.py
│   ├── test_synthesizer.py
│   └── test_url_normalizer.py
│
├── scripts/
│   └── run_pipeline.py           # CLI entry: python scripts/run_pipeline.py [--digest ID]
│
└── data/
    ├── zpravy.db                 # SQLite database
    └── digests/                  # Generated HTML files (per-digest subdirs)
        ├── ux-tech/
        ├── ceske-zpravy/
        └── eu-legislativa/
```

---

## 3. Data Model (SQLite)

### Table: `sources`

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| name | TEXT NOT NULL | Human-readable name (e.g., "r/webdev") |
| type | TEXT NOT NULL | "reddit" / "hackernews" / "rss" |
| config | TEXT (JSON) | Source-specific config (subreddit name, feed URL, etc.) |
| active | BOOLEAN | Enable/disable without deletion |
| created_at | DATETIME | |

### Table: `items`

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| source_id | INTEGER FK | Reference to sources |
| external_id | TEXT | Original ID from source (Reddit ID, HN ID, etc.) |
| url | TEXT NOT NULL | Original URL of the content |
| normalized_url | TEXT NOT NULL | Canonicalized URL for dedup |
| title | TEXT NOT NULL | Original title |
| score | INTEGER | Upvotes/points at fetch time |
| comment_count | INTEGER | Number of comments at fetch time |
| author | TEXT | Original author |
| published_at | DATETIME | When the original was published |
| fetched_at | DATETIME | When we fetched it |
| snippet | TEXT | First ~500 chars of content if available |
| metadata | TEXT (JSON) | Source-specific extra data |

**Index:** UNIQUE on `normalized_url` for dedup.

### Table: `digests`

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| digest_type | TEXT NOT NULL | Digest ID from config (`ux-tech`, `ceske-zpravy`, etc.) |
| number | INTEGER | Sequential per digest_type (#1, #2, ...) |
| period_start | DATE | Start of the covered period |
| period_end | DATE | End of the covered period |
| intro | TEXT | LLM-generated intro paragraph |
| content | TEXT (JSON) | Full structured digest (see JSON schema below) |
| llm_model | TEXT | Model used for synthesis |
| llm_tokens_in | INTEGER | Input tokens consumed |
| llm_tokens_out | INTEGER | Output tokens consumed |
| items_fetched | INTEGER | Total items before filtering |
| items_selected | INTEGER | Items included in digest |
| published_at | DATETIME | When the HTML was generated |
| created_at | DATETIME | |

**Index:** UNIQUE on `(digest_type, number)`.

### Table: `digest_items`

| Column | Type | Description |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| digest_id | INTEGER FK | Reference to digests |
| item_id | INTEGER FK | Reference to items |
| position | INTEGER | Order in digest |
| section | TEXT | Section name ("AI & LLM", "UX & Frontend", etc.) |
| is_honorable_mention | BOOLEAN | True if in honorable mentions |

---

## 4. Digest JSON Schema

The LLM outputs this structure. Stored in `digests.content`.

```json
{
  "intro": "This week was dominated by...",
  "sections": [
    {
      "title": "AI & LLM",
      "items": [
        {
          "headline": "Max 150 chars headline",
          "summary": "300-1000 chars summary of the topic",
          "why_it_matters": "Max 200 chars — why this is relevant",
          "tags": ["ai", "llm", "openai"],
          "difficulty": "quick_read",
          "sources": [
            {
              "platform": "hackernews",
              "url": "https://news.ycombinator.com/item?id=...",
              "score": 247,
              "comment_count": 89,
              "published_relative": "3 days ago"
            },
            {
              "platform": "reddit",
              "subreddit": "r/MachineLearning",
              "url": "https://reddit.com/r/...",
              "score": 156,
              "published_relative": "2 days ago"
            }
          ],
          "original_url": "https://example.com/the-actual-article"
        }
      ]
    }
  ],
  "honorable_mentions": [
    {
      "headline": "Short headline",
      "url": "https://...",
      "platform": "hackernews"
    }
  ],
  "meta": {
    "sources_processed": 8,
    "items_fetched": 347,
    "items_selected": 9,
    "model": "gpt-4o-mini",
    "generated_at": "2026-03-27T18:00:00Z"
  }
}
```

### Difficulty enum

- `quick_read` — short article, announcement, tool launch
- `deep_dive` — long-form, research paper, detailed analysis
- `technical` — code-heavy, requires domain knowledge
- `discussion` — primarily valuable for the community discussion, not the link itself

---

## 5. API Contracts

### 5.1 Data Fetchers

Each fetcher implements:

```python
class BaseFetcher(ABC):
    @abstractmethod
    async def fetch(self, since: datetime) -> list[RawItem]:
        """Fetch items published since `since`. Returns normalized RawItem list."""
        pass

@dataclass
class RawItem:
    source_type: str          # "reddit" | "hackernews" | "rss"
    source_name: str          # "r/webdev" | "Hacker News" | "Simon Willison"
    external_id: str          # platform-specific ID
    url: str                  # original content URL
    title: str
    score: int | None         # not available for RSS
    comment_count: int | None
    author: str | None
    published_at: datetime
    snippet: str | None       # body text excerpt if available
    discussion_url: str | None  # HN/Reddit discussion page (distinct from content URL)
    metadata: dict            # anything source-specific
```

### 5.2 Reddit Fetcher

```
GET https://www.reddit.com/r/{subreddit}/top.json?t=week&limit=50
Headers: User-Agent: zpravy-pro-me/0.1
```

Parse `data.children[].data` → map to RawItem.

### 5.3 Hacker News Fetcher (Algolia)

```
GET https://hn.algolia.com/api/v1/search
Params:
  tags=story
  numericFilters=created_at_i>{unix_timestamp_week_ago}
  hitsPerPage=100
  query=              (empty = all stories)
```

Sort by points client-side. Map `hits[]` → RawItem.

### 5.4 RSS Fetcher

```python
import feedparser
feed = feedparser.parse(url)
# Map feed.entries[] → RawItem
# Score and comment_count = None for RSS items
```

### 5.5 URL Normalization

```python
def normalize_url(url: str) -> str:
    """
    1. Parse URL
    2. Remove tracking params: utm_*, ref, source, fbclid, gclid, etc.
    3. Remove trailing slashes
    4. Lowercase scheme and host
    5. Sort remaining query params
    6. Follow redirects for known shorteners (t.co, bit.ly) — optional for MVP
    7. Return normalized string
    """
```

Known tracking params to strip:
`utm_source, utm_medium, utm_campaign, utm_term, utm_content, ref, source, fbclid, gclid, mc_cid, mc_eid`

### 5.6 LLM Synthesis

Input: list of RawItems (serialized as JSON)
System prompt: loaded from per-digest prompt file (e.g. `prompts/ux-tech.md`)
Output: Digest JSON (schema in section 4)

```python
async def synthesize(items: list[RawItem], digest_config: DigestConfig) -> DigestJSON:
    prompt = load_prompt(digest_config.llm.system_prompt_file)

    items_payload = serialize_items(items)  # JSON string

    response = await llm_client.chat(
        model=config.model,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": items_payload}
        ],
        response_format={"type": "json_object"},
        temperature=0.3,  # low creativity, high consistency
    )

    return parse_and_validate(response)
```

### 5.7 Web Endpoints (FastAPI)

```
GET /                              → Latest digest of default type (HTML)
GET /{digest_type}                 → Latest digest of given type (HTML)
GET /{digest_type}/{number}        → Specific digest by type and number (HTML)
GET /archive                       → List of all digests, all types (HTML)
GET /api/digest/{digest_type}/latest → Latest digest (JSON)
GET /health                        → Pipeline status
```

---

## 6. LLM Prompt Strategy

Each digest has its own prompt file in `prompts/` (referenced by `llm.system_prompt_file` in config). This allows independent iteration on prompts without touching code.

### 6.1 Common prompt structure

Every prompt file instructs the LLM to:

1. **Select** the most significant items from the input (count defined by `max_items`)
2. **Merge** items that discuss the same topic from different sources
3. **Group** selected items into thematic sections
4. **Generate** for each item: headline, summary, why_it_matters, tags, difficulty
5. **Write** an intro paragraph for the whole digest
6. **Pick** 3–5 honorable mentions from remaining items
7. **Output** strictly valid JSON matching the schema

### 6.2 Common prompt principles

- Selection criteria: impact > novelty > engagement
- Tone: informative, concise, no hype. "X released Y" not "X just dropped a GAME-CHANGING Y"
- Summaries must add value beyond the headline — explain *what happened* and *why it matters*
- Tags should be specific and reusable (not one-off)
- Never fabricate facts or URLs — only reference content from the provided input

### 6.3 Per-digest specifics

| Digest | Language | Reader persona | Relevance filter |
|---|---|---|---|
| `ux-tech` | EN | UX designer & product owner | Impact > novelty > engagement |
| `ceske-zpravy` | CS | Tech professional tracking CZ news | Define 3–5 "beat" topics (ekonomika, tech, EU politika); ignore celebrity, sport, kriminálka |
| `eu-legislativa` | CS | Tech professional tracking EU regulation | Only legislative/regulatory items with tech impact |

### 6.4 Relevance challenge for news digests

Unlike tech digests where community engagement (upvotes) pre-filters content, news feeds (iROZHLAS, ČT24) deliver 200+ items/week with no engagement signal. The prompt must compensate by defining explicit topic beats and exclusion rules to cut ~70% of content.

---

## 7. Configuration

### 7.1 Secrets and infra — environment variables (`.env`)

```bash
# LLM
LLM_PROVIDER=openai            # openai | anthropic
LLM_MODEL=gpt-4o-mini          # model name
LLM_API_KEY=sk-...             # API key

# Reddit
REDDIT_USER_AGENT=zpravy-pro-me/0.1 by /u/youruser

# Telegram
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHANNEL_ID=-100...

# App
DATABASE_PATH=data/zpravy.db
DIGEST_OUTPUT_DIR=data/digests
HOST=0.0.0.0
PORT=8000
```

### 7.2 Digest definitions — `config.yaml`

Each digest has its own sources, schedule, prompt, and language. Adding a new digest = new config block + prompt file, no code changes.

```yaml
digests:
  ux-tech:                          # ← digest ID, used in CLI, DB, output paths
    name: "UX & AI Weekly"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 12
    sources:
      reddit:
        subreddits:
          - { name: "r/userexperience", min_score: 10 }
          - { name: "r/webdev", min_score: 10 }
          - { name: "r/javascript", min_score: 15 }
          - { name: "r/LocalLLaMA", min_score: 10 }
          - { name: "r/MachineLearning", min_score: 10 }
      hackernews:
        min_points: 20
      rss:
        feeds:
          - url: "https://simonwillison.net/atom/everything/"
          - url: "https://css-tricks.com/feed/"
    llm:
      system_prompt_file: prompts/ux-tech.md

  # ── Post-MVP digests (add config block + prompt file to enable) ──

  ceske-zpravy:
    name: "České zprávy týdne"
    language: cs
    schedule: "weekly:sunday:20:00"
    max_items: 8
    sources:
      rss:
        feeds:
          - url: "https://www.irozhlas.cz/rss/irozhlas"
          - url: "https://ct24.ceskatelevize.cz/rss/hlavni-zpravy"
    llm:
      system_prompt_file: prompts/ceske-zpravy.md

  eu-legislativa:
    name: "EU Tech Legislativa"
    language: cs
    schedule: "monthly:1:10:00"
    max_items: 6
    sources:
      rss:
        feeds: []                   # TBD: EU legislative RSS sources
    llm:
      system_prompt_file: prompts/eu-legislativa.md
```

### 7.3 Schedule format

- `weekly:<day>:<HH:MM>` — runs once a week on the given day
- `monthly:<day_of_month>:<HH:MM>` — runs once a month

The orchestrator checks which digests are due and runs their pipelines. CLI override: `python scripts/run_pipeline.py --digest ux-tech` runs a specific digest regardless of schedule.

### 7.4 Deduplication scope

Deduplication is per-digest — each digest tracks its own seen URLs independently. Cross-digest dedup is unnecessary because sources don't overlap between digests.

---

## 8. Deployment

### MVP: Single EC2 instance (existing)

```
EC2 instance (already running Ant Media Server)
├── zpravy-pro-me/              # app directory
│   ├── .env
│   └── ...
├── crontab                     # weekly trigger
└── systemd service             # FastAPI web server
```

Cron entry (runs orchestrator which checks all digest schedules):
```
0 * * * * cd /path/to/zpravy-pro-me && python scripts/run_pipeline.py >> logs/pipeline.log 2>&1
```

The orchestrator reads `config.yaml`, checks which digests are due based on their schedule, and runs only those. Hourly cron ensures both weekly and monthly schedules are covered.

Systemd unit for FastAPI:
```ini
[Unit]
Description=Zpravy pro me web
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/path/to/zpravy-pro-me
ExecStart=/path/to/venv/bin/uvicorn src.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

### Alternative: GitHub Actions (if EC2 overhead too high)

- Weekly Action runs pipeline, commits generated HTML to repo
- Serve via GitHub Pages (free)
- Telegram notification as final Action step
- Pro: zero infra cost. Con: no dynamic web server, no JSON API.

---

## 9. Dependencies

```
# Core
fastapi>=0.110
uvicorn>=0.29
jinja2>=3.1
python-dotenv>=1.0

# Data fetching
httpx>=0.27              # async HTTP client (replaces requests)
feedparser>=6.0

# LLM
openai>=1.30             # OpenAI SDK (swap to anthropic SDK if needed)

# Database
aiosqlite>=0.20          # async SQLite

# Telegram
python-telegram-bot>=21

# Utils
pydantic>=2.7            # data validation
pyyaml>=6.0              # config.yaml parsing
```

---

## 10. Error Handling & Resilience

| Scenario | Handling |
|---|---|
| Reddit API down | Log warning, skip Reddit, proceed with other sources |
| HN API down | Log warning, skip HN, proceed with other sources |
| RSS feed unreachable | Log warning, skip that feed |
| LLM API failure | Retry 2× with exponential backoff. If still failing, abort and send Telegram error alert |
| LLM returns invalid JSON | Retry once with stricter prompt. If still invalid, abort with error alert |
| Telegram API down | Log error, publish web only. Retry Telegram in 15 min |
| All sources fail | Abort pipeline, send error notification |
| Fewer than 5 items after dedup | Publish shorter digest with warning note |

---

## 11. Testing Strategy

| Layer | Approach |
|---|---|
| URL normalizer | Unit tests with known URL pairs |
| Fetchers | Integration tests with recorded API responses (pytest-recording or manual fixtures) |
| Aggregator | Unit tests with synthetic RawItem lists, edge cases for dedup |
| Synthesizer | Snapshot tests — save LLM output, verify schema compliance |
| HTML generator | Render with sample data, visual check |
| Full pipeline | End-to-end test with mocked APIs |
