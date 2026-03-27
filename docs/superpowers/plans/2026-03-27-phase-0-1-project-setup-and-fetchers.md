# Phase 0–1: Project Setup & Data Fetchers

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Initialize the Python project with multi-digest config architecture, SQLite database, and three working data fetchers (Reddit, HN, RSS) with full test coverage.

**Architecture:** Config-driven pipeline where `config.yaml` defines digests (sources, schedule, LLM prompt) and `.env` holds secrets. Each fetcher implements `BaseFetcher.fetch()` returning `list[RawItem]`. SQLite stores items with URL dedup. Phase 0 builds the skeleton, Phase 1 fills it with fetchers.

**Tech Stack:** Python 3.12+, httpx (async HTTP), feedparser (RSS), aiosqlite, pydantic + pydantic-settings, pyyaml, pytest + pytest-asyncio, ruff (lint+format)

---

## File Structure

```
ketchup/
├── pyproject.toml                    # Project metadata, dependencies, tool config
├── .env.example                      # Template for secrets
├── .gitignore                        # Python-specific (replaces current Ruby template)
├── config.yaml                       # Multi-digest config (sources, schedule, prompts)
├── CLAUDE.md                         # Already exists
│
├── src/
│   ├── __init__.py
│   ├── config.py                     # Settings from .env + config.yaml parsing
│   ├── models.py                     # Pydantic models: RawItem, DigestConfig, etc.
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── database.py               # SQLite connection manager (aiosqlite)
│   │   └── migrations.py             # Schema creation script
│   │
│   └── fetchers/
│       ├── __init__.py
│       ├── base.py                   # BaseFetcher ABC + RawItem dataclass
│       ├── reddit.py                 # RedditFetcher
│       ├── hackernews.py             # HackerNewsFetcher
│       └── rss.py                    # RSSFetcher
│
├── prompts/
│   └── ux-tech.md                    # LLM system prompt for ux-tech digest
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py                   # Shared fixtures (tmp db, sample items)
│   ├── test_config.py
│   ├── test_database.py
│   ├── test_reddit_fetcher.py
│   ├── test_hackernews_fetcher.py
│   └── test_rss_fetcher.py
│
├── scripts/
│   └── test_fetch.py                 # CLI: manual fetcher test
│
└── data/                             # Runtime data (gitignored)
    └── .gitkeep
```

---

## Task 1: Python Project Initialization

**Files:**
- Create: `pyproject.toml`
- Replace: `.gitignore` (Ruby → Python)
- Create: `.env.example`
- Create: `data/.gitkeep`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "ketchup"
version = "0.1.0"
description = "AI-generated news digests from community sources"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
    "jinja2>=3.1",
    "httpx>=0.27",
    "feedparser>=6.0",
    "openai>=1.30",
    "aiosqlite>=0.20",
    "python-telegram-bot>=21",
    "pydantic>=2.7",
    "pydantic-settings>=2.2",
    "pyyaml>=6.0",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "pytest-httpx>=0.30",
    "ruff>=0.4",
    "respx>=0.21",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
target-version = "py312"
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP", "B"]
```

- [ ] **Step 2: Replace `.gitignore` with Python template**

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
dist/
build/
*.egg

# Virtual environment
.venv/
venv/
env/

# Environment variables
.env

# IDE
.vscode/
.idea/
*.swp
*.swo

# Data (runtime)
data/*.db
data/digests/

# OS
.DS_Store
Thumbs.db

# Logs
logs/
*.log
```

- [ ] **Step 3: Create `.env.example`**

```bash
# LLM
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...

# Reddit
REDDIT_USER_AGENT=ketchup/0.1

# Telegram
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHANNEL_ID=-100...

# App
DATABASE_PATH=data/ketchup.db
DIGEST_OUTPUT_DIR=data/digests
HOST=0.0.0.0
PORT=8000
```

- [ ] **Step 4: Create `data/.gitkeep`**

Empty file so git tracks the `data/` directory.

- [ ] **Step 5: Create virtual environment and install dependencies**

Run:
```bash
cd /home/lukas/Apps/ketchup
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Expected: All packages install successfully, no errors.

- [ ] **Step 6: Verify ruff and pytest work**

Run:
```bash
source .venv/bin/activate
ruff check . && echo "ruff OK"
pytest --co && echo "pytest OK"
```

Expected: ruff reports no issues (no Python files yet), pytest finds no tests.

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml .gitignore .env.example data/.gitkeep
git commit -m "chore: initialize Python project with dependencies"
```

---

## Task 2: Configuration System

**Files:**
- Create: `config.yaml`
- Create: `src/__init__.py`
- Create: `src/config.py`
- Test: `tests/__init__.py`, `tests/test_config.py`

- [ ] **Step 1: Create `config.yaml`**

```yaml
digests:
  ux-tech:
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
        fetch_limit: 50
        timeframe: "week"
      hackernews:
        min_points: 20
        hits_per_page: 100
      rss:
        feeds:
          - url: "https://simonwillison.net/atom/everything/"
          - url: "https://css-tricks.com/feed/"
    llm:
      system_prompt_file: "prompts/ux-tech.md"
```

- [ ] **Step 2: Write failing tests for config loading**

Create `tests/__init__.py` (empty) and `tests/test_config.py`:

```python
import os
from pathlib import Path
import pytest
from src.config import AppSettings, load_digest_configs, DigestConfig


def test_app_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("REDDIT_USER_AGENT", "test/0.1")
    monkeypatch.setenv("DATABASE_PATH", "data/test.db")

    settings = AppSettings()
    assert settings.llm_api_key == "sk-test-key"
    assert settings.llm_model == "gpt-4o-mini"
    assert settings.database_path == Path("data/test.db")


def test_load_digest_configs(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
digests:
  test-digest:
    name: "Test Digest"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      reddit:
        subreddits:
          - { name: "r/test", min_score: 5 }
        fetch_limit: 50
        timeframe: "week"
      hackernews:
        min_points: 10
        hits_per_page: 50
      rss:
        feeds:
          - url: "https://example.com/feed.xml"
    llm:
      system_prompt_file: "prompts/test.md"
""")

    configs = load_digest_configs(config_file)
    assert "test-digest" in configs
    digest = configs["test-digest"]
    assert digest.name == "Test Digest"
    assert digest.language == "en"
    assert digest.max_items == 10
    assert len(digest.sources.reddit.subreddits) == 1
    assert digest.sources.reddit.subreddits[0].name == "r/test"
    assert digest.sources.hackernews.min_points == 10
    assert len(digest.sources.rss.feeds) == 1


def test_load_digest_configs_missing_file():
    with pytest.raises(FileNotFoundError):
        load_digest_configs(Path("/nonexistent/config.yaml"))
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_config.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'src.config'`

- [ ] **Step 4: Create `src/__init__.py` (empty) and implement `src/config.py`**

```python
from pathlib import Path

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class AppSettings(BaseSettings):
    """Secrets and infrastructure settings from .env"""

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""

    reddit_user_agent: str = "ketchup/0.1"

    telegram_bot_token: str = ""
    telegram_channel_id: str = ""

    database_path: Path = Path("data/ketchup.db")
    digest_output_dir: Path = Path("data/digests")
    host: str = "0.0.0.0"
    port: int = 8000

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


# --- Digest config models (from config.yaml) ---


class SubredditConfig(BaseModel):
    name: str
    min_score: int = 0


class RedditSourceConfig(BaseModel):
    subreddits: list[SubredditConfig] = []
    fetch_limit: int = 50
    timeframe: str = "week"


class HackerNewsSourceConfig(BaseModel):
    min_points: int = 20
    hits_per_page: int = 100


class RSSFeedConfig(BaseModel):
    url: str


class RSSSourceConfig(BaseModel):
    feeds: list[RSSFeedConfig] = []


class SourcesConfig(BaseModel):
    reddit: RedditSourceConfig = RedditSourceConfig()
    hackernews: HackerNewsSourceConfig = HackerNewsSourceConfig()
    rss: RSSSourceConfig = RSSSourceConfig()


class LLMConfig(BaseModel):
    system_prompt_file: str


class DigestConfig(BaseModel):
    name: str
    language: str
    schedule: str
    max_items: int = 12
    sources: SourcesConfig
    llm: LLMConfig


def load_digest_configs(config_path: Path) -> dict[str, DigestConfig]:
    """Load digest definitions from config.yaml."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path) as f:
        raw = yaml.safe_load(f)

    digests = {}
    for digest_id, digest_data in raw.get("digests", {}).items():
        digests[digest_id] = DigestConfig(**digest_data)

    return digests
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_config.py -v`

Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add src/__init__.py src/config.py config.yaml tests/__init__.py tests/test_config.py
git commit -m "feat(config): add config system with .env settings and config.yaml digest definitions"
```

---

## Task 3: Database Layer

**Files:**
- Create: `src/db/__init__.py`
- Create: `src/db/database.py`
- Create: `src/db/migrations.py`
- Test: `tests/test_database.py`

- [ ] **Step 1: Write failing tests for database**

Create `tests/test_database.py`:

```python
import pytest
from pathlib import Path
from src.db.database import Database


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.initialize()
    yield database
    await database.close()


async def test_database_creates_tables(db):
    tables = await db.execute_fetchall(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )
    table_names = [row["name"] for row in tables]
    assert "sources" in table_names
    assert "items" in table_names
    assert "digests" in table_names
    assert "digest_items" in table_names


async def test_insert_and_fetch_item(db):
    await db.execute(
        """INSERT INTO items (source_id, external_id, url, normalized_url, title, score,
           comment_count, author, published_at, fetched_at, snippet, metadata)
           VALUES (NULL, 'ext-1', 'https://example.com', 'https://example.com',
           'Test Item', 42, 10, 'author', '2026-03-27', '2026-03-27', 'snippet', '{}')"""
    )

    rows = await db.execute_fetchall("SELECT * FROM items WHERE external_id = 'ext-1'")
    assert len(rows) == 1
    assert rows[0]["title"] == "Test Item"
    assert rows[0]["score"] == 42


async def test_normalized_url_unique_constraint(db):
    insert_sql = """INSERT INTO items (source_id, external_id, url, normalized_url, title,
        score, comment_count, author, published_at, fetched_at, snippet, metadata)
        VALUES (NULL, ?, 'https://example.com', 'https://example.com',
        'Test', 1, 0, 'a', '2026-03-27', '2026-03-27', '', '{}')"""

    await db.execute(insert_sql, ("ext-1",))

    import aiosqlite
    with pytest.raises(aiosqlite.IntegrityError):
        await db.execute(insert_sql, ("ext-2",))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_database.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'src.db'`

- [ ] **Step 3: Implement database layer**

Create `src/db/__init__.py` (empty).

Create `src/db/migrations.py`:

```python
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    config TEXT DEFAULT '{}',
    active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER REFERENCES sources(id),
    external_id TEXT,
    url TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    title TEXT NOT NULL,
    score INTEGER,
    comment_count INTEGER,
    author TEXT,
    published_at DATETIME,
    fetched_at DATETIME,
    snippet TEXT,
    metadata TEXT DEFAULT '{}'
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_items_normalized_url ON items(normalized_url);

CREATE TABLE IF NOT EXISTS digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_type TEXT NOT NULL,
    number INTEGER,
    period_start DATE,
    period_end DATE,
    intro TEXT,
    content TEXT,
    llm_model TEXT,
    llm_tokens_in INTEGER,
    llm_tokens_out INTEGER,
    items_fetched INTEGER,
    items_selected INTEGER,
    published_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_digests_type_number ON digests(digest_type, number);

CREATE TABLE IF NOT EXISTS digest_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_id INTEGER NOT NULL REFERENCES digests(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    position INTEGER,
    section TEXT,
    is_honorable_mention BOOLEAN DEFAULT 0
);
"""
```

Create `src/db/database.py`:

```python
from pathlib import Path

import aiosqlite

from src.db.migrations import SCHEMA_SQL


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        """Open connection and create tables if needed."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    async def execute(self, sql: str, params: tuple = ()) -> aiosqlite.Cursor:
        assert self._conn is not None, "Database not initialized"
        cursor = await self._conn.execute(sql, params)
        await self._conn.commit()
        return cursor

    async def execute_fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        assert self._conn is not None, "Database not initialized"
        cursor = await self._conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_database.py -v`

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/db/ tests/test_database.py
git commit -m "feat(db): add SQLite database layer with schema migrations"
```

---

## Task 4: Base Fetcher & RawItem Model

**Files:**
- Create: `src/fetchers/__init__.py`
- Create: `src/fetchers/base.py`
- Create: `src/models.py`

- [ ] **Step 1: Create `src/models.py` with RawItem**

```python
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawItem:
    source_type: str  # "reddit" | "hackernews" | "rss"
    source_name: str  # "r/webdev" | "Hacker News" | "Simon Willison"
    external_id: str
    url: str
    title: str
    score: int | None = None
    comment_count: int | None = None
    author: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None
    discussion_url: str | None = None
    metadata: dict = field(default_factory=dict)
```

- [ ] **Step 2: Create `src/fetchers/__init__.py` (empty) and `src/fetchers/base.py`**

```python
from abc import ABC, abstractmethod
from datetime import datetime

from src.models import RawItem


class BaseFetcher(ABC):
    @abstractmethod
    async def fetch(self, since: datetime) -> list[RawItem]:
        """Fetch items published since `since`. Returns list of RawItem."""
        ...
```

- [ ] **Step 3: Commit**

```bash
git add src/models.py src/fetchers/
git commit -m "feat(fetchers): add RawItem model and BaseFetcher ABC"
```

---

## Task 5: Reddit Fetcher

**Files:**
- Create: `src/fetchers/reddit.py`
- Test: `tests/test_reddit_fetcher.py`
- Create: `tests/conftest.py`

- [ ] **Step 1: Create shared test fixtures**

Create `tests/conftest.py`:

```python
import pytest


@pytest.fixture
def reddit_response_data():
    """Realistic Reddit API response for r/webdev/top.json"""
    return {
        "data": {
            "children": [
                {
                    "data": {
                        "id": "abc123",
                        "title": "New CSS feature just dropped",
                        "url": "https://example.com/css-feature",
                        "permalink": "/r/webdev/comments/abc123/new_css_feature/",
                        "score": 247,
                        "num_comments": 89,
                        "author": "webdev_user",
                        "created_utc": 1711500000.0,
                        "selftext": "This is a great new feature...",
                        "is_self": False,
                    }
                },
                {
                    "data": {
                        "id": "def456",
                        "title": "I built a tool for testing React components",
                        "url": "https://reddit.com/r/webdev/comments/def456/i_built/",
                        "permalink": "/r/webdev/comments/def456/i_built/",
                        "score": 5,
                        "num_comments": 12,
                        "author": "react_dev",
                        "created_utc": 1711400000.0,
                        "selftext": "Check out my new tool...",
                        "is_self": True,
                    }
                },
            ]
        }
    }


@pytest.fixture
def hn_search_response_data():
    """Realistic HN Algolia API response"""
    return {
        "hits": [
            {
                "objectID": "99001",
                "title": "Show HN: A new approach to LLM fine-tuning",
                "url": "https://example.com/llm-finetuning",
                "points": 312,
                "num_comments": 145,
                "author": "hn_poster",
                "created_at_i": 1711500000,
            },
            {
                "objectID": "99002",
                "title": "Ask HN: What are you working on?",
                "url": None,
                "points": 8,
                "num_comments": 200,
                "author": "curious_dev",
                "created_at_i": 1711400000,
            },
        ]
    }


@pytest.fixture
def rss_feed_xml():
    """Realistic RSS feed XML"""
    return """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
        <channel>
            <title>Simon Willison's Weblog</title>
            <item>
                <title>Building AI agents with tool use</title>
                <link>https://simonwillison.net/2026/Mar/25/ai-agents/</link>
                <description>A deep dive into building AI agents...</description>
                <pubDate>Tue, 25 Mar 2026 10:00:00 GMT</pubDate>
                <guid>https://simonwillison.net/2026/Mar/25/ai-agents/</guid>
            </item>
            <item>
                <title>Weeknotes: LLM experiments</title>
                <link>https://simonwillison.net/2026/Mar/20/weeknotes/</link>
                <description>This week I experimented with...</description>
                <pubDate>Thu, 20 Mar 2026 10:00:00 GMT</pubDate>
                <guid>https://simonwillison.net/2026/Mar/20/weeknotes/</guid>
            </item>
        </channel>
    </rss>"""
```

- [ ] **Step 2: Write failing tests for Reddit fetcher**

Create `tests/test_reddit_fetcher.py`:

```python
import httpx
import respx
import pytest
from datetime import datetime, timezone

from src.fetchers.reddit import RedditFetcher
from src.config import SubredditConfig


@respx.mock
async def test_reddit_fetcher_returns_raw_items(reddit_response_data):
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=10)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    # Only one item passes min_score=10 (score=247, the other has score=5)
    assert len(items) == 1
    item = items[0]
    assert item.source_type == "reddit"
    assert item.source_name == "r/webdev"
    assert item.title == "New CSS feature just dropped"
    assert item.url == "https://example.com/css-feature"
    assert item.score == 247
    assert item.comment_count == 89
    assert item.external_id == "abc123"
    assert item.discussion_url == "https://www.reddit.com/r/webdev/comments/abc123/new_css_feature/"


@respx.mock
async def test_reddit_fetcher_self_post_uses_discussion_url(reddit_response_data):
    # Lower min_score to include both items
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    self_post = [i for i in items if i.external_id == "def456"][0]
    # Self-post URL should be the Reddit discussion URL
    assert "reddit.com" in self_post.url


@respx.mock
async def test_reddit_fetcher_handles_api_error():
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(503)
    )

    fetcher = RedditFetcher(
        subreddits=[SubredditConfig(name="r/webdev", min_score=0)],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    # Should return empty list, not raise
    assert items == []


@respx.mock
async def test_reddit_fetcher_multiple_subreddits(reddit_response_data):
    respx.get("https://www.reddit.com/r/webdev/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )
    respx.get("https://www.reddit.com/r/javascript/top.json").mock(
        return_value=httpx.Response(200, json=reddit_response_data)
    )

    fetcher = RedditFetcher(
        subreddits=[
            SubredditConfig(name="r/webdev", min_score=10),
            SubredditConfig(name="r/javascript", min_score=10),
        ],
        user_agent="test/0.1",
        fetch_limit=50,
        timeframe="week",
    )
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    assert len(items) == 2
    sources = {i.source_name for i in items}
    assert sources == {"r/webdev", "r/javascript"}
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_reddit_fetcher.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'src.fetchers.reddit'`

- [ ] **Step 4: Implement Reddit fetcher**

Create `src/fetchers/reddit.py`:

```python
import logging
from datetime import datetime, timezone

import httpx

from src.config import SubredditConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

REDDIT_BASE = "https://www.reddit.com"


class RedditFetcher(BaseFetcher):
    def __init__(
        self,
        subreddits: list[SubredditConfig],
        user_agent: str,
        fetch_limit: int = 50,
        timeframe: str = "week",
    ):
        self.subreddits = subreddits
        self.user_agent = user_agent
        self.fetch_limit = fetch_limit
        self.timeframe = timeframe

    async def fetch(self, since: datetime) -> list[RawItem]:
        items: list[RawItem] = []
        async with httpx.AsyncClient(
            headers={"User-Agent": self.user_agent}, timeout=10.0
        ) as client:
            for sub_config in self.subreddits:
                sub_items = await self._fetch_subreddit(client, sub_config, since)
                items.extend(sub_items)
        logger.info("Reddit: fetched %d items from %d subreddits", len(items), len(self.subreddits))
        return items

    async def _fetch_subreddit(
        self,
        client: httpx.AsyncClient,
        sub_config: SubredditConfig,
        since: datetime,
    ) -> list[RawItem]:
        subreddit = sub_config.name.lstrip("r/")
        url = f"{REDDIT_BASE}/r/{subreddit}/top.json"
        params = {"t": self.timeframe, "limit": self.fetch_limit}

        try:
            response = await client.get(url, params=params)
            response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Reddit API error for %s: %s", sub_config.name, e)
            return []

        data = response.json()
        items: list[RawItem] = []

        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            score = post.get("score", 0)

            if score < sub_config.min_score:
                continue

            created_utc = post.get("created_utc", 0)
            published = datetime.fromtimestamp(created_utc, tz=timezone.utc)

            if published < since:
                continue

            permalink = post.get("permalink", "")
            discussion_url = f"{REDDIT_BASE}{permalink}" if permalink else None
            is_self = post.get("is_self", False)
            content_url = post.get("url", "")

            # Self-posts don't have external URLs — use the discussion URL
            if is_self or "reddit.com" in content_url:
                content_url = discussion_url or content_url

            items.append(
                RawItem(
                    source_type="reddit",
                    source_name=sub_config.name,
                    external_id=post.get("id", ""),
                    url=content_url,
                    title=post.get("title", ""),
                    score=score,
                    comment_count=post.get("num_comments", 0),
                    author=post.get("author"),
                    published_at=published,
                    snippet=post.get("selftext", "")[:500] or None,
                    discussion_url=discussion_url,
                    metadata={"subreddit": sub_config.name},
                )
            )

        logger.info("Reddit %s: %d items (min_score=%d)", sub_config.name, len(items), sub_config.min_score)
        return items
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_reddit_fetcher.py -v`

Expected: 4 passed

- [ ] **Step 6: Commit**

```bash
git add src/fetchers/reddit.py tests/conftest.py tests/test_reddit_fetcher.py
git commit -m "feat(fetchers): implement Reddit fetcher with min_score filtering"
```

---

## Task 6: Hacker News Fetcher

**Files:**
- Create: `src/fetchers/hackernews.py`
- Test: `tests/test_hackernews_fetcher.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_hackernews_fetcher.py`:

```python
import httpx
import respx
import pytest
from datetime import datetime, timezone

from src.fetchers.hackernews import HackerNewsFetcher


@respx.mock
async def test_hn_fetcher_returns_raw_items(hn_search_response_data):
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(200, json=hn_search_response_data)
    )

    fetcher = HackerNewsFetcher(min_points=20, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    # Only one item has points >= 20 (312 pts; the other has 8)
    assert len(items) == 1
    item = items[0]
    assert item.source_type == "hackernews"
    assert item.source_name == "Hacker News"
    assert item.title == "Show HN: A new approach to LLM fine-tuning"
    assert item.url == "https://example.com/llm-finetuning"
    assert item.score == 312
    assert item.comment_count == 145
    assert item.external_id == "99001"
    assert item.discussion_url == "https://news.ycombinator.com/item?id=99001"


@respx.mock
async def test_hn_fetcher_null_url_uses_discussion_url(hn_search_response_data):
    # Lower min_points to include Ask HN (which has url=None)
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(200, json=hn_search_response_data)
    )

    fetcher = HackerNewsFetcher(min_points=0, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    ask_hn = [i for i in items if i.external_id == "99002"][0]
    assert "news.ycombinator.com" in ask_hn.url


@respx.mock
async def test_hn_fetcher_handles_api_error():
    respx.get("https://hn.algolia.com/api/v1/search").mock(
        return_value=httpx.Response(500)
    )

    fetcher = HackerNewsFetcher(min_points=20, hits_per_page=100)
    since = datetime(2026, 3, 20, tzinfo=timezone.utc)
    items = await fetcher.fetch(since)

    assert items == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_hackernews_fetcher.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'src.fetchers.hackernews'`

- [ ] **Step 3: Implement HN fetcher**

Create `src/fetchers/hackernews.py`:

```python
import logging
from datetime import datetime, timezone

import httpx

from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

HN_ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"
HN_ITEM_URL = "https://news.ycombinator.com/item?id="


class HackerNewsFetcher(BaseFetcher):
    def __init__(self, min_points: int = 20, hits_per_page: int = 100):
        self.min_points = min_points
        self.hits_per_page = hits_per_page

    async def fetch(self, since: datetime) -> list[RawItem]:
        since_ts = int(since.timestamp())
        params = {
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={self.min_points}",
            "hitsPerPage": self.hits_per_page,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(HN_ALGOLIA_URL, params=params)
                response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("HN Algolia API error: %s", e)
            return []

        data = response.json()
        items: list[RawItem] = []

        for hit in data.get("hits", []):
            object_id = hit.get("objectID", "")
            discussion_url = f"{HN_ITEM_URL}{object_id}"
            content_url = hit.get("url") or discussion_url

            published = datetime.fromtimestamp(
                hit.get("created_at_i", 0), tz=timezone.utc
            )

            items.append(
                RawItem(
                    source_type="hackernews",
                    source_name="Hacker News",
                    external_id=object_id,
                    url=content_url,
                    title=hit.get("title", ""),
                    score=hit.get("points"),
                    comment_count=hit.get("num_comments"),
                    author=hit.get("author"),
                    published_at=published,
                    snippet=None,
                    discussion_url=discussion_url,
                )
            )

        logger.info("HN: fetched %d items (min_points=%d)", len(items), self.min_points)
        return items
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_hackernews_fetcher.py -v`

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/hackernews.py tests/test_hackernews_fetcher.py
git commit -m "feat(fetchers): implement Hacker News fetcher via Algolia API"
```

---

## Task 7: RSS Fetcher

**Files:**
- Create: `src/fetchers/rss.py`
- Test: `tests/test_rss_fetcher.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_rss_fetcher.py`:

```python
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone
import time

import pytest

from src.fetchers.rss import RSSFetcher
from src.config import RSSFeedConfig


def _make_parsed_feed(xml_string: str):
    """Parse RSS XML using feedparser."""
    import feedparser
    return feedparser.parse(xml_string)


async def test_rss_fetcher_returns_raw_items(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[RSSFeedConfig(url="https://simonwillison.net/atom/everything/")]
        )
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert len(items) == 2
    item = items[0]
    assert item.source_type == "rss"
    assert item.title == "Building AI agents with tool use"
    assert item.url == "https://simonwillison.net/2026/Mar/25/ai-agents/"
    assert item.score is None
    assert item.comment_count is None


async def test_rss_fetcher_filters_by_since(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[RSSFeedConfig(url="https://simonwillison.net/atom/everything/")]
        )
        # Only items after March 22 — should exclude the March 20 weeknotes
        since = datetime(2026, 3, 22, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert len(items) == 1
    assert items[0].title == "Building AI agents with tool use"


async def test_rss_fetcher_handles_broken_feed():
    broken = MagicMock()
    broken.entries = []
    broken.bozo = True

    with patch("src.fetchers.rss.feedparser.parse", return_value=broken):
        fetcher = RSSFetcher(feeds=[RSSFeedConfig(url="https://broken.example.com/feed")])
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    assert items == []


async def test_rss_fetcher_multiple_feeds(rss_feed_xml):
    parsed = _make_parsed_feed(rss_feed_xml)

    with patch("src.fetchers.rss.feedparser.parse", return_value=parsed):
        fetcher = RSSFetcher(
            feeds=[
                RSSFeedConfig(url="https://feed1.example.com/rss"),
                RSSFeedConfig(url="https://feed2.example.com/rss"),
            ]
        )
        since = datetime(2026, 3, 19, tzinfo=timezone.utc)
        items = await fetcher.fetch(since)

    # Same feed content mocked for both URLs → 2 items × 2 feeds = 4
    assert len(items) == 4
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_rss_fetcher.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'src.fetchers.rss'`

- [ ] **Step 3: Implement RSS fetcher**

Create `src/fetchers/rss.py`:

```python
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import mktime

import feedparser

from src.config import RSSFeedConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)


class RSSFetcher(BaseFetcher):
    def __init__(self, feeds: list[RSSFeedConfig]):
        self.feeds = feeds

    async def fetch(self, since: datetime) -> list[RawItem]:
        items: list[RawItem] = []
        for feed_config in self.feeds:
            feed_items = self._fetch_feed(feed_config, since)
            items.extend(feed_items)
        logger.info("RSS: fetched %d items from %d feeds", len(items), len(self.feeds))
        return items

    def _fetch_feed(self, feed_config: RSSFeedConfig, since: datetime) -> list[RawItem]:
        feed = feedparser.parse(feed_config.url)

        if feed.bozo and not feed.entries:
            logger.warning("RSS feed error for %s: %s", feed_config.url, getattr(feed, "bozo_exception", "unknown"))
            return []

        feed_title = getattr(feed.feed, "title", feed_config.url)
        items: list[RawItem] = []

        for entry in feed.entries:
            published = self._parse_date(entry)
            if published and published < since:
                continue

            url = entry.get("link", "")
            if not url:
                continue

            items.append(
                RawItem(
                    source_type="rss",
                    source_name=feed_title,
                    external_id=entry.get("id", url),
                    url=url,
                    title=entry.get("title", ""),
                    score=None,
                    comment_count=None,
                    author=entry.get("author"),
                    published_at=published,
                    snippet=entry.get("summary", "")[:500] or None,
                    discussion_url=None,
                )
            )

        logger.info("RSS %s: %d items", feed_title, len(items))
        return items

    @staticmethod
    def _parse_date(entry) -> datetime | None:
        """Extract publication date from a feed entry."""
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime.fromtimestamp(mktime(entry.published_parsed), tz=timezone.utc)
        if hasattr(entry, "updated_parsed") and entry.updated_parsed:
            return datetime.fromtimestamp(mktime(entry.updated_parsed), tz=timezone.utc)
        return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_rss_fetcher.py -v`

Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/rss.py tests/test_rss_fetcher.py
git commit -m "feat(fetchers): implement RSS fetcher with feedparser"
```

---

## Task 8: LLM Prompt File & Test Fetch Script

**Files:**
- Create: `prompts/ux-tech.md`
- Create: `scripts/test_fetch.py`

- [ ] **Step 1: Create `prompts/ux-tech.md`**

```markdown
# UX & AI Weekly — Synthesis Prompt

You are a tech digest curator for UX designers and product engineers.

## Your task

From the provided list of items (JSON), select the **5–12 most significant** and produce a structured digest.

## Selection criteria (in priority order)

1. **Impact** — Will this change how people work or build products?
2. **Novelty** — Is this genuinely new, or a rehash?
3. **Engagement** — High scores/comments signal community interest

## Rules

- Merge items that discuss the same topic from different sources into one entry
- Group selected items into 3–4 thematic sections
- Pick 3–5 honorable mentions from remaining items
- Output language: English
- Tone: informative, concise, no hype. "X released Y" not "X just dropped a GAME-CHANGING Y"
- Summaries must add value beyond the headline — explain what happened and why it matters
- Never fabricate facts or URLs — only reference content from the provided input
- Tags should be specific and reusable

## Output format

Return strictly valid JSON matching this schema:

```json
{
  "intro": "2-3 sentences: what dominated, what surprised, what's gaining momentum",
  "sections": [
    {
      "title": "Section Name",
      "items": [
        {
          "headline": "Max 150 chars",
          "summary": "300-1000 chars explaining what happened",
          "why_it_matters": "Max 200 chars — relevance to UX/product people",
          "tags": ["specific", "reusable", "tags"],
          "difficulty": "quick_read|deep_dive|technical|discussion",
          "sources": [
            {
              "platform": "hackernews|reddit|rss",
              "url": "original discussion/article URL",
              "score": 247,
              "comment_count": 89,
              "published_relative": "3 days ago"
            }
          ],
          "original_url": "https://the-actual-article.com"
        }
      ]
    }
  ],
  "honorable_mentions": [
    {
      "headline": "Short headline",
      "url": "https://...",
      "platform": "hackernews|reddit|rss"
    }
  ],
  "meta": {
    "sources_processed": 8,
    "items_fetched": 347,
    "items_selected": 9,
    "model": "model-name",
    "generated_at": "ISO 8601 timestamp"
  }
}
```
```

- [ ] **Step 2: Create `scripts/test_fetch.py`**

```python
#!/usr/bin/env python3
"""Manual test script for fetchers. Run: python scripts/test_fetch.py --source reddit"""

import argparse
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import AppSettings, load_digest_configs

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Test data fetchers")
    parser.add_argument("--source", choices=["reddit", "hackernews", "rss", "all"], default="all")
    parser.add_argument("--digest", default="ux-tech", help="Digest ID from config.yaml")
    args = parser.parse_args()

    settings = AppSettings()
    configs = load_digest_configs(Path("config.yaml"))

    if args.digest not in configs:
        logger.error("Digest '%s' not found in config.yaml", args.digest)
        return

    digest = configs[args.digest]
    since = datetime.now(timezone.utc) - timedelta(days=7)

    if args.source in ("reddit", "all"):
        from src.fetchers.reddit import RedditFetcher
        fetcher = RedditFetcher(
            subreddits=digest.sources.reddit.subreddits,
            user_agent=settings.reddit_user_agent,
            fetch_limit=digest.sources.reddit.fetch_limit,
            timeframe=digest.sources.reddit.timeframe,
        )
        items = await fetcher.fetch(since)
        logger.info("Reddit: %d items", len(items))
        for item in items[:3]:
            logger.info("  [%d pts] %s", item.score or 0, item.title)

    if args.source in ("hackernews", "all"):
        from src.fetchers.hackernews import HackerNewsFetcher
        fetcher = HackerNewsFetcher(
            min_points=digest.sources.hackernews.min_points,
            hits_per_page=digest.sources.hackernews.hits_per_page,
        )
        items = await fetcher.fetch(since)
        logger.info("HN: %d items", len(items))
        for item in items[:3]:
            logger.info("  [%d pts] %s", item.score or 0, item.title)

    if args.source in ("rss", "all"):
        from src.fetchers.rss import RSSFetcher
        fetcher = RSSFetcher(feeds=digest.sources.rss.feeds)
        items = await fetcher.fetch(since)
        logger.info("RSS: %d items", len(items))
        for item in items[:3]:
            logger.info("  %s", item.title)


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 3: Commit**

```bash
git add prompts/ux-tech.md scripts/test_fetch.py
git commit -m "feat: add ux-tech LLM prompt and manual fetch test script"
```

---

## Task 9: Full Test Suite Run & Verification

- [ ] **Step 1: Run entire test suite**

Run: `pytest tests/ -v`

Expected: All 14 tests pass:
- `test_config.py`: 3 passed
- `test_database.py`: 3 passed
- `test_reddit_fetcher.py`: 4 passed
- `test_hackernews_fetcher.py`: 3 passed
- `test_rss_fetcher.py`: 4 passed (note: 1 test was removed — adjusted count)

- [ ] **Step 2: Run linter**

Run: `ruff check . && ruff format --check .`

Expected: No errors. If there are formatting issues, fix with `ruff format .` and commit.

- [ ] **Step 3: Verify manual fetch script works (optional — requires network)**

Run: `python scripts/test_fetch.py --source hackernews`

Expected: Logs showing HN items fetched from real API.

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A
git commit -m "chore: fix lint issues from full test run"
```
