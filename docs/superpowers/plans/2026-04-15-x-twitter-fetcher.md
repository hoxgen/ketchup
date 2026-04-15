# X (Twitter) Fetcher — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an `x` source type that pulls tweets from 18 curated design-focused accounts plus 8 keyword searches, feeds them through the existing triage + synthesis pipeline, and renders a dedicated "Voices from X" section in the weekly digest. Also replace the hardcoded `days=7` pipeline window with a configurable `window_days` shared across all fetchers.

**Architecture:** New `XFetcher` in `src/fetchers/x.py` implementing `BaseFetcher`; maps tweets to `RawItem(source_type="x")`. No schema changes. Global `window_days` added to `config.yaml` as a top-level key (Reddit's coarse `t=` bucket is derived from it). Synthesizer prompt extended with a `voices_from_x` JSON block; Jinja template renders tweet-style cards between `sections` and `honorable_mentions`.

**Tech Stack:** Python 3.12+, httpx (async), pydantic v2, pydantic-settings, aiosqlite, Jinja2, pytest + respx, OpenAI API (`gpt-4o-mini` triage, `gpt-4.1` synthesis).

**Source spec:** `docs/superpowers/specs/2026-04-15-x-twitter-fetcher-design.md` (authoritative; any conflict with this plan should be resolved in favor of the spec).

---

## File Structure

New files:
- `src/fetchers/x.py` — `XFetcher` class, user-ID cache helpers, 24h response cache helpers.
- `tests/test_x_fetcher.py` — unit tests with mocked httpx.
- `data/cache/x_api/` — runtime cache directory (gitignored via existing `data/` rules).

Modified files:
- `src/config.py` — add `AppConfig` (yaml root), `XSourceConfig`, `XSearchQuery`; wire into `SourcesConfig`; drop `timeframe` from `RedditSourceConfig`; update `load_digest_configs()` to return `AppConfig`.
- `src/pipeline.py` — consume `window_days` from `AppConfig`; pass to fetchers; remove hardcoded `days=7` in three places.
- `src/fetchers/reddit.py` — accept `window_days` and derive `t=` bucket; remove `timeframe` constructor arg.
- `src/models.py` — add `TweetCard`, `TweetMetrics`; extend `DigestOutput` with optional `voices_from_x` list.
- `prompts/design.md` — extend output schema with `voices_from_x` + selection rules.
- `src/publishing/html_generator.py` — expose escape-friendly context; no major changes expected.
- `templates/digest.html` — insert "Voices from X" section between sections and honorable mentions.
- `static/style.css` — add tweet-card styles.
- `config.yaml` — add top-level `window_days`, the `x` source block, and expanded HN searches / Reddit subreddits.
- `.env.example` — add `X_API_BEARER_TOKEN`.
- `scripts/run_pipeline.py` — adapt to new `load_digest_configs()` return shape if needed.
- `src/main.py` (or wherever configs are loaded) — same adapter.
- Existing test files (`tests/test_config.py`, `tests/test_reddit_fetcher.py`, `tests/test_pipeline.py`) — update to new signatures.

---

## Task 1: Add top-level `AppConfig` with `window_days`

**Files:**
- Modify: `src/config.py`
- Modify: `tests/test_config.py`

- [ ] **Step 1: Write failing test for AppConfig defaults**

Append to `tests/test_config.py`:

```python
def test_load_digest_configs_returns_app_config_with_window_days_default(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
digests:
  test-digest:
    name: "Test"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      rss:
        feeds: []
    llm:
      system_prompt_file: "prompts/test.md"
""")
    app = load_digest_configs(config_file)
    assert app.window_days == 7
    assert "test-digest" in app.digests


def test_load_digest_configs_respects_window_days_override(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
window_days: 14
digests:
  test-digest:
    name: "Test"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      rss:
        feeds: []
    llm:
      system_prompt_file: "prompts/test.md"
""")
    app = load_digest_configs(config_file)
    assert app.window_days == 14


def test_load_digest_configs_rejects_invalid_window_days(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
window_days: 0
digests: {}
""")
    with pytest.raises(Exception):  # pydantic ValidationError
        load_digest_configs(config_file)
```

- [ ] **Step 2: Run tests — expect failure**

Run: `pytest tests/test_config.py -v -k window_days`
Expected: `AttributeError: ... has no attribute 'window_days'` or `TypeError` on return value — because `load_digest_configs` returns `dict` today.

- [ ] **Step 3: Implement AppConfig + update loader**

Replace the bottom of `src/config.py` (from `class DigestConfig` onward):

```python
class DigestConfig(BaseModel):
    name: str
    language: str
    schedule: str
    max_items: int = 12
    sources: SourcesConfig
    llm: LLMConfig


class AppConfig(BaseModel):
    """Top-level configuration loaded from config.yaml."""

    window_days: int = 7
    digests: dict[str, DigestConfig] = {}

    @classmethod
    def from_yaml(cls, path: Path) -> "AppConfig":
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        with open(path) as f:
            raw = yaml.safe_load(f) or {}
        return cls(**raw)

    def __post_init__(self):
        pass


def load_digest_configs(config_path: Path) -> AppConfig:
    """Load app-level config (window_days + digests) from config.yaml."""
    return AppConfig.from_yaml(config_path)
```

Add field validator for window_days inside `AppConfig`:

```python
from pydantic import Field, field_validator

class AppConfig(BaseModel):
    window_days: int = Field(default=7, ge=1, le=90)
    digests: dict[str, DigestConfig] = {}
    # ... from_yaml as above
```

- [ ] **Step 4: Update the existing `test_load_digest_configs` test**

The existing test in `tests/test_config.py` (line 21) asserts `"test-digest" in configs` — change to `"test-digest" in configs.digests` and `digest = configs.digests["test-digest"]`.

- [ ] **Step 5: Run tests**

Run: `pytest tests/test_config.py -v`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add src/config.py tests/test_config.py
git commit -m "feat(config): add AppConfig with top-level window_days setting"
```

---

## Task 2: Adapt call sites to new `AppConfig` return type

**Files:**
- Modify: `src/pipeline.py`
- Modify: `src/main.py` (or wherever `load_digest_configs` is called)
- Modify: `scripts/run_pipeline.py`

- [ ] **Step 1: Find all callers**

Run: `grep -rn "load_digest_configs" src/ scripts/`
Expected: list of call sites. Note each one.

- [ ] **Step 2: Update each caller**

For every caller, replace:

```python
configs = load_digest_configs(path)
# later: configs["design"]
```

with:

```python
app_config = load_digest_configs(path)
# later: app_config.digests["design"]
```

Where `AppConfig` (the return type) is also imported from `src.config`. Keep a local alias `digest_configs = app_config.digests` only if it minimizes diff noise.

- [ ] **Step 3: Run the existing test suite**

Run: `pytest -x`
Expected: existing tests pass. Fix any call sites that still treat the return as a dict.

- [ ] **Step 4: Commit**

```bash
git add src/pipeline.py src/main.py scripts/run_pipeline.py
git commit -m "refactor(config): adapt callers to AppConfig.digests shape"
```

---

## Task 3: Derive Reddit `t=` bucket from `window_days`

**Files:**
- Modify: `src/config.py` (remove `timeframe` field)
- Modify: `src/fetchers/reddit.py`
- Modify: `tests/test_reddit_fetcher.py`
- Modify: `config.yaml` (drop `timeframe: "week"` lines — bundled in Task 13, skip here)

- [ ] **Step 1: Write failing test for window_days→t mapping**

Append to `tests/test_reddit_fetcher.py`:

```python
from src.fetchers.reddit import reddit_timeframe_for_window


def test_reddit_timeframe_mapping():
    assert reddit_timeframe_for_window(1) == "week"
    assert reddit_timeframe_for_window(7) == "week"
    assert reddit_timeframe_for_window(8) == "month"
    assert reddit_timeframe_for_window(30) == "month"
    assert reddit_timeframe_for_window(31) == "year"
    assert reddit_timeframe_for_window(90) == "year"
```

- [ ] **Step 2: Run — expect ImportError**

Run: `pytest tests/test_reddit_fetcher.py::test_reddit_timeframe_mapping -v`
Expected: `ImportError: cannot import name 'reddit_timeframe_for_window'`.

- [ ] **Step 3: Add helper to `src/fetchers/reddit.py`**

At the top of the file after the imports:

```python
def reddit_timeframe_for_window(window_days: int) -> str:
    """Map integer window_days to the nearest-wider Reddit t= bucket.

    Reddit's API only accepts: hour | day | week | month | year | all.
    The local `published_at > since` filter trims to the exact window.
    """
    if window_days <= 7:
        return "week"
    if window_days <= 30:
        return "month"
    return "year"
```

- [ ] **Step 4: Replace `timeframe` constructor arg with `window_days`**

In `RedditFetcher.__init__`, replace the signature:

```python
def __init__(
    self,
    subreddits: list[SubredditConfig],
    user_agent: str,
    fetch_limit: int = 50,
    window_days: int = 7,
):
    self.subreddits = subreddits
    self.user_agent = user_agent
    self.fetch_limit = fetch_limit
    self.timeframe = reddit_timeframe_for_window(window_days)
```

Also add a `since`-based filter inside `_fetch_subreddit` so results from a coarser bucket get trimmed:

After the `published = datetime.fromtimestamp(...)` line, insert:

```python
if published < since:
    continue
```

(Drop items older than the requested window, since Reddit returned `t=month` or `t=year`.)

- [ ] **Step 5: Remove `timeframe` from `RedditSourceConfig`**

In `src/config.py`:

```python
class RedditSourceConfig(BaseModel):
    subreddits: list[SubredditConfig] = []
    fetch_limit: int = 50
    # timeframe removed — derived from AppConfig.window_days
```

- [ ] **Step 6: Update existing Reddit fetcher tests**

In `tests/test_reddit_fetcher.py`, replace all `timeframe="week"` constructor args with `window_days=7`. Keep existing mocks; they don't care about the `t=` query string.

- [ ] **Step 7: Run all Reddit tests**

Run: `pytest tests/test_reddit_fetcher.py -v`
Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add src/fetchers/reddit.py src/config.py tests/test_reddit_fetcher.py
git commit -m "feat(reddit): derive t= bucket from window_days, drop timeframe config"
```

---

## Task 4: Use `window_days` in pipeline.py

**Files:**
- Modify: `src/pipeline.py`
- Modify: `tests/test_pipeline.py`

- [ ] **Step 1: Update signature**

`run_digest_pipeline` currently takes `digest_config, settings, db`. Add `window_days: int`:

```python
async def run_digest_pipeline(
    digest_id: str,
    digest_config: DigestConfig,
    settings: AppSettings,
    db: Database,
    window_days: int = 7,
) -> None:
```

Replace the three hardcoded `timedelta(days=7)` occurrences:

```python
since = datetime.now(UTC) - timedelta(days=window_days)
# ...
(now - timedelta(days=window_days)).strftime("%Y-%m-%d"),  # line 109
# ...
"period_start": (now - timedelta(days=window_days)).strftime("%Y-%m-%d"),  # line 125
```

Update Reddit fetcher construction:

```python
fetcher = RedditFetcher(
    subreddits=digest_config.sources.reddit.subreddits,
    user_agent=settings.reddit_user_agent,
    fetch_limit=digest_config.sources.reddit.fetch_limit,
    window_days=window_days,
)
```

- [ ] **Step 2: Update the pipeline caller**

In `scripts/run_pipeline.py` (and anywhere else `run_digest_pipeline` is invoked), pass `window_days=app_config.window_days`.

- [ ] **Step 3: Update / add a pipeline test**

In `tests/test_pipeline.py` inspect the existing test and adjust to pass `window_days=7` explicitly where it constructs/calls the pipeline.

- [ ] **Step 4: Run all tests**

Run: `pytest -x`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/pipeline.py scripts/run_pipeline.py tests/test_pipeline.py
git commit -m "feat(pipeline): parametrize lookback window with window_days"
```

---

## Task 5: Add `XSourceConfig` pydantic model

**Files:**
- Modify: `src/config.py`
- Modify: `tests/test_config.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_config.py`:

```python
def test_x_source_config_parses():
    from src.config import XSourceConfig, XSearchQuery
    cfg = XSourceConfig(
        enabled=True,
        handles=["lukew", "figma"],
        searches=[
            XSearchQuery(query="design tool", min_faves=10),
            XSearchQuery(query='"design skills"', min_faves=3),
        ],
        max_tweets_per_handle=15,
        max_tweets_per_search=30,
        digest_section_size=10,
    )
    assert cfg.enabled is True
    assert cfg.handles == ["lukew", "figma"]
    assert cfg.searches[0].min_faves == 10
    assert cfg.digest_section_size == 10


def test_x_source_config_defaults_disabled():
    from src.config import XSourceConfig
    cfg = XSourceConfig()
    assert cfg.enabled is False
    assert cfg.handles == []
    assert cfg.searches == []


def test_sources_config_x_optional():
    from src.config import SourcesConfig
    assert SourcesConfig().x is None
```

- [ ] **Step 2: Run — expect ImportError**

Run: `pytest tests/test_config.py -v -k x_source`
Expected: ImportError.

- [ ] **Step 3: Add models to `src/config.py`**

Insert before `class SourcesConfig`:

```python
class XSearchQuery(BaseModel):
    query: str
    min_faves: int = 10


class XSourceConfig(BaseModel):
    enabled: bool = False
    handles: list[str] = []
    searches: list[XSearchQuery] = []
    max_tweets_per_handle: int = 15
    max_tweets_per_search: int = 30
    digest_section_size: int = 10
    sleep_seconds_between_calls: float = 1.0
    cache_ttl_hours: int = 24
```

Add `x` to `SourcesConfig`:

```python
class SourcesConfig(BaseModel):
    reddit: RedditSourceConfig = RedditSourceConfig()
    hackernews: Optional[HackerNewsSourceConfig] = None
    rss: RSSSourceConfig = RSSSourceConfig()
    medium: Optional[MediumSourceConfig] = None
    x: Optional[XSourceConfig] = None
```

Add `X_API_BEARER_TOKEN` to `AppSettings`:

```python
class AppSettings(BaseSettings):
    # ... existing fields ...
    x_api_bearer_token: str = ""
```

- [ ] **Step 4: Run**

Run: `pytest tests/test_config.py -v`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/config.py tests/test_config.py
git commit -m "feat(config): add XSourceConfig model and bearer token setting"
```

---

## Task 6: Scaffold `XFetcher` with user-ID cache

**Files:**
- Create: `src/fetchers/x.py`
- Create: `tests/test_x_fetcher.py`

- [ ] **Step 1: Write failing test for user-ID resolution + cache**

Create `tests/test_x_fetcher.py`:

```python
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from src.fetchers.x import XFetcher, UserIDCache


@pytest.fixture
def tmp_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("src.fetchers.x.CACHE_DIR", tmp_path / "x_api")
    return tmp_path / "x_api"


@respx.mock
async def test_user_id_cache_resolves_and_persists(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={
            "data": [
                {"id": "111", "username": "lukew", "name": "Luke W"},
                {"id": "222", "username": "figma", "name": "Figma"},
            ]
        })
    )
    cache = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids = await cache.resolve(client, ["lukew", "figma"], bearer_token="TOKEN")
    assert ids == {"lukew": "111", "figma": "222"}

    # Re-instantiate cache — no additional HTTP call, data comes from disk
    cache2 = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids2 = await cache2.resolve(client, ["lukew"], bearer_token="TOKEN")
    assert ids2 == {"lukew": "111"}
    assert len(respx.calls) == 1   # second call served from cache
```

- [ ] **Step 2: Run — expect ImportError**

Run: `pytest tests/test_x_fetcher.py -v`
Expected: `ImportError`.

- [ ] **Step 3: Create `src/fetchers/x.py` scaffold**

```python
import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from src.config import XSourceConfig
from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

X_API_BASE = "https://api.twitter.com/2"
CACHE_DIR = Path("data/cache/x_api")


class UserIDCache:
    """Persist username → user_id mapping to disk."""

    def __init__(self, path: Path):
        self.path = path
        self._ids: dict[str, str] = {}
        if path.exists():
            try:
                self._ids = json.loads(path.read_text())
            except json.JSONDecodeError:
                logger.warning("X: corrupted user_ids cache, ignoring")

    async def resolve(
        self,
        client: httpx.AsyncClient,
        handles: list[str],
        bearer_token: str,
    ) -> dict[str, str]:
        missing = [h for h in handles if h not in self._ids]
        if missing:
            usernames = ",".join(missing)
            resp = await client.get(
                f"{X_API_BASE}/users/by",
                params={"usernames": usernames},
                headers={"Authorization": f"Bearer {bearer_token}"},
                timeout=15.0,
            )
            resp.raise_for_status()
            for user in resp.json().get("data", []):
                self._ids[user["username"]] = user["id"]
            self._persist()
        return {h: self._ids[h] for h in handles if h in self._ids}

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._ids, indent=2))


class XFetcher(BaseFetcher):
    def __init__(self, config: XSourceConfig, bearer_token: str, window_days: int = 7):
        self.config = config
        self.bearer_token = bearer_token
        self.window_days = window_days

    async def fetch(self, since: datetime) -> list[RawItem]:
        if not self.config.enabled:
            logger.info("X: disabled, skipping")
            return []
        if not self.bearer_token:
            logger.warning("X: X_API_BEARER_TOKEN missing, skipping")
            return []

        all_items: list[RawItem] = []
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        async with httpx.AsyncClient(timeout=15.0) as client:
            cache = UserIDCache(CACHE_DIR / "user_ids.json")
            user_ids = await cache.resolve(client, self.config.handles, self.bearer_token)
            # Timeline + search fetches implemented in subsequent tasks.

        logger.info(
            "X: fetched %d tweets from %d handles and %d searches",
            len(all_items), len(user_ids), len(self.config.searches),
        )
        return all_items
```

- [ ] **Step 4: Run**

Run: `pytest tests/test_x_fetcher.py::test_user_id_cache_resolves_and_persists -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/x.py tests/test_x_fetcher.py
git commit -m "feat(fetchers/x): scaffold XFetcher with user-ID disk cache"
```

---

## Task 7: Implement timeline fetching

**Files:**
- Modify: `src/fetchers/x.py`
- Modify: `tests/test_x_fetcher.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_x_fetcher.py`:

```python
from src.config import XSearchQuery, XSourceConfig


def _tweet(tid: str, text: str, author_id: str = "111",
           likes: int = 42, replies: int = 3, retweets: int = 5):
    return {
        "id": tid,
        "text": text,
        "author_id": author_id,
        "created_at": "2026-04-14T10:00:00.000Z",
        "lang": "en",
        "public_metrics": {
            "like_count": likes,
            "reply_count": replies,
            "retweet_count": retweets,
            "quote_count": 0,
            "bookmark_count": 0,
            "impression_count": 1000,
        },
    }


@respx.mock
async def test_x_fetcher_timeline_maps_to_raw_items(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={
            "data": [{"id": "111", "username": "lukew", "name": "Luke W"}]
        })
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(200, json={
            "data": [_tweet("T1", "On interaction design cost")],
            "includes": {"users": [{"id": "111", "username": "lukew", "name": "Luke W"}]},
        })
    )

    cfg = XSourceConfig(enabled=True, handles=["lukew"], searches=[],
                        max_tweets_per_handle=15, sleep_seconds_between_calls=0)
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    assert len(items) == 1
    i = items[0]
    assert i.source_type == "x"
    assert i.source_name == "@lukew"
    assert i.external_id == "T1"
    assert i.url == "https://x.com/lukew/status/T1"
    assert i.title.startswith("On interaction design cost")
    assert i.score == 42
    assert i.comment_count == 3
    assert i.author == "@lukew"
    assert i.metadata["tweet_id"] == "T1"
    assert i.metadata["author_name"] == "Luke W"
    assert i.metadata["retweet_count"] == 5
```

- [ ] **Step 2: Run — expect failure (no tweets mapped)**

Run: `pytest tests/test_x_fetcher.py::test_x_fetcher_timeline_maps_to_raw_items -v`
Expected: `assert 0 == 1`.

- [ ] **Step 3: Implement `_fetch_timeline`**

Add to `src/fetchers/x.py`:

```python
def _tweet_to_raw_item(
    tweet: dict,
    handle: str,
    author_name: str,
    source_name: str | None = None,
) -> RawItem:
    metrics = tweet.get("public_metrics", {})
    text = tweet.get("text", "")
    return RawItem(
        source_type="x",
        source_name=source_name or f"@{handle}",
        external_id=tweet["id"],
        url=f"https://x.com/{handle}/status/{tweet['id']}",
        title=text[:120],
        score=metrics.get("like_count", 0),
        comment_count=metrics.get("reply_count", 0),
        author=f"@{handle}",
        published_at=datetime.strptime(
            tweet["created_at"], "%Y-%m-%dT%H:%M:%S.%fZ"
        ).replace(tzinfo=UTC),
        snippet=text,
        metadata={
            "tweet_id": tweet["id"],
            "author_handle": handle,
            "author_name": author_name,
            "retweet_count": metrics.get("retweet_count", 0),
            "quote_count": metrics.get("quote_count", 0),
            "bookmark_count": metrics.get("bookmark_count", 0),
            "impression_count": metrics.get("impression_count", 0),
        },
    )


class XFetcher(BaseFetcher):
    # ... existing __init__ ...

    async def _fetch_timeline(
        self,
        client: httpx.AsyncClient,
        handle: str,
        user_id: str,
        since: datetime,
    ) -> list[RawItem]:
        params = {
            "exclude": "replies,retweets",
            "max_results": str(self.config.max_tweets_per_handle),
            "start_time": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tweet.fields": "public_metrics,created_at,lang",
            "expansions": "author_id",
            "user.fields": "username,name",
        }
        try:
            resp = await client.get(
                f"{X_API_BASE}/users/{user_id}/tweets",
                params=params,
                headers={"Authorization": f"Bearer {self.bearer_token}"},
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("X timeline error for @%s: %s", handle, e)
            return []

        payload = resp.json()
        users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
        author_name = users.get(user_id, {}).get("name", handle)
        return [_tweet_to_raw_item(t, handle, author_name) for t in payload.get("data", [])]
```

Wire into `fetch()`:

```python
async def fetch(self, since: datetime) -> list[RawItem]:
    if not self.config.enabled:
        logger.info("X: disabled, skipping")
        return []
    if not self.bearer_token:
        logger.warning("X: X_API_BEARER_TOKEN missing, skipping")
        return []

    all_items: list[RawItem] = []
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=15.0) as client:
        cache = UserIDCache(CACHE_DIR / "user_ids.json")
        user_ids = await cache.resolve(client, self.config.handles, self.bearer_token)

        for handle in self.config.handles:
            if handle not in user_ids:
                continue
            items = await self._fetch_timeline(client, handle, user_ids[handle], since)
            all_items.extend(items)
            if self.config.sleep_seconds_between_calls:
                await asyncio.sleep(self.config.sleep_seconds_between_calls)

    logger.info(
        "X: fetched %d tweets from %d handles and %d searches",
        len(all_items), len(user_ids), len(self.config.searches),
    )
    return all_items
```

- [ ] **Step 4: Run**

Run: `pytest tests/test_x_fetcher.py -v`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/x.py tests/test_x_fetcher.py
git commit -m "feat(fetchers/x): fetch timeline tweets and map to RawItem"
```

---

## Task 8: Implement search fetching

**Files:**
- Modify: `src/fetchers/x.py`
- Modify: `tests/test_x_fetcher.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_x_fetcher.py`:

```python
@respx.mock
async def test_x_fetcher_search_returns_raw_items(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get("https://api.twitter.com/2/tweets/search/recent").mock(
        return_value=httpx.Response(200, json={
            "data": [_tweet("S1", "Thread on design tools", author_id="999")],
            "includes": {"users": [{"id": "999", "username": "designer", "name": "Des"}]},
        })
    )

    cfg = XSourceConfig(
        enabled=True,
        handles=[],
        searches=[XSearchQuery(query='"design tools"', min_faves=10)],
        max_tweets_per_search=30,
        sleep_seconds_between_calls=0,
    )
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    assert len(items) == 1
    i = items[0]
    assert i.source_name == 'X search: "design tools"'
    assert i.author == "@designer"
    assert i.external_id == "S1"
    # Verify query was properly built
    call_url = str(respx.calls[1].request.url)
    assert 'min_faves%3A10' in call_url or "min_faves:10" in call_url
    assert "lang%3Aen" in call_url or "lang:en" in call_url
```

- [ ] **Step 2: Run — expect failure**

Run: `pytest tests/test_x_fetcher.py::test_x_fetcher_search_returns_raw_items -v`
Expected: FAIL — no search endpoint invoked yet.

- [ ] **Step 3: Implement `_fetch_search`**

Add to `src/fetchers/x.py`:

```python
async def _fetch_search(
    self,
    client: httpx.AsyncClient,
    search: "XSearchQuery",
    since: datetime,
) -> list[RawItem]:
    q = f"{search.query} min_faves:{search.min_faves} lang:en -is:retweet -is:reply"
    params = {
        "query": q,
        "max_results": str(self.config.max_tweets_per_search),
        "start_time": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tweet.fields": "public_metrics,created_at,lang",
        "expansions": "author_id",
        "user.fields": "username,name",
    }
    try:
        resp = await client.get(
            f"{X_API_BASE}/tweets/search/recent",
            params=params,
            headers={"Authorization": f"Bearer {self.bearer_token}"},
        )
        resp.raise_for_status()
    except httpx.HTTPError as e:
        logger.warning("X search error for %r: %s", search.query, e)
        return []

    payload = resp.json()
    users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
    items: list[RawItem] = []
    for tweet in payload.get("data", []):
        author = users.get(tweet["author_id"], {})
        handle = author.get("username", "unknown")
        name = author.get("name", handle)
        items.append(_tweet_to_raw_item(
            tweet, handle, name, source_name=f"X search: {search.query}"
        ))
    return items
```

Wire into `fetch()` after the timeline loop:

```python
for search in self.config.searches:
    items = await self._fetch_search(client, search, since)
    all_items.extend(items)
    if self.config.sleep_seconds_between_calls:
        await asyncio.sleep(self.config.sleep_seconds_between_calls)
```

- [ ] **Step 4: Run**

Run: `pytest tests/test_x_fetcher.py -v`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/x.py tests/test_x_fetcher.py
git commit -m "feat(fetchers/x): add keyword-search fetching"
```

---

## Task 9: Graceful failures + empty/401/429 handling

**Files:**
- Modify: `tests/test_x_fetcher.py`

- [ ] **Step 1: Write failing tests for error paths**

Append to `tests/test_x_fetcher.py`:

```python
@respx.mock
async def test_x_fetcher_401_returns_empty(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "111", "username": "lukew", "name": "X"}]})
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(401, json={"error": "unauthorized"})
    )
    cfg = XSourceConfig(enabled=True, handles=["lukew"], searches=[],
                        sleep_seconds_between_calls=0)
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []


@respx.mock
async def test_x_fetcher_one_failing_handle_does_not_abort(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={"data": [
            {"id": "111", "username": "a", "name": "A"},
            {"id": "222", "username": "b", "name": "B"},
        ]})
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(429, json={"error": "rate limited"})
    )
    respx.get("https://api.twitter.com/2/users/222/tweets").mock(
        return_value=httpx.Response(200, json={"data": [_tweet("X1", "ok")]})
    )
    cfg = XSourceConfig(enabled=True, handles=["a", "b"], searches=[],
                        sleep_seconds_between_calls=0)
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert len(items) == 1
    assert items[0].source_name == "@b"


async def test_x_fetcher_disabled_returns_empty(tmp_cache_dir):
    cfg = XSourceConfig(enabled=False, handles=["lukew"])
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []


async def test_x_fetcher_missing_token_returns_empty(tmp_cache_dir):
    cfg = XSourceConfig(enabled=True, handles=["lukew"])
    fetcher = XFetcher(cfg, bearer_token="", window_days=7)
    items = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    assert items == []
```

- [ ] **Step 2: Run**

Run: `pytest tests/test_x_fetcher.py -v`
Expected: all pass (the existing try/except in `_fetch_timeline` already swallows errors; disabled/missing-token branches are already wired).

- [ ] **Step 3: Commit**

```bash
git add tests/test_x_fetcher.py
git commit -m "test(fetchers/x): cover disabled/401/429/missing-token paths"
```

---

## Task 10: Add 24h response cache (dev-safe re-runs)

**Files:**
- Modify: `src/fetchers/x.py`
- Modify: `tests/test_x_fetcher.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_x_fetcher.py`:

```python
@respx.mock
async def test_x_fetcher_caches_responses_within_ttl(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={
            "data": [{"id": "111", "username": "lukew", "name": "Luke W"}]
        })
    )
    respx.get("https://api.twitter.com/2/users/111/tweets").mock(
        return_value=httpx.Response(200, json={"data": [_tweet("T1", "hi")]})
    )

    cfg = XSourceConfig(enabled=True, handles=["lukew"], searches=[],
                        sleep_seconds_between_calls=0, cache_ttl_hours=24)

    # First run — hits API
    fetcher = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items1 = await fetcher.fetch(datetime(2026, 4, 8, tzinfo=UTC))
    calls_after_first = len(respx.calls)

    # Second run — cache hit, no new timeline call
    fetcher2 = XFetcher(cfg, bearer_token="TOKEN", window_days=7)
    items2 = await fetcher2.fetch(datetime(2026, 4, 8, tzinfo=UTC))

    # Only the single timeline call should have been made
    assert len(items1) == len(items2) == 1
    # One call for users/by (first run only, cached on disk), one for timeline (first run)
    # On the second run: users/by served from disk cache, timeline served from response cache
    assert len(respx.calls) == calls_after_first
```

- [ ] **Step 2: Run — expect failure**

Run: `pytest tests/test_x_fetcher.py::test_x_fetcher_caches_responses_within_ttl -v`
Expected: FAIL — the second run triggers another HTTP call.

- [ ] **Step 3: Implement response cache**

Add to `src/fetchers/x.py`:

```python
import hashlib

def _cache_key(method: str, url: str, params: dict) -> str:
    key_src = f"{method}|{url}|{json.dumps(params, sort_keys=True)}"
    return hashlib.sha256(key_src.encode()).hexdigest()[:32]


class ResponseCache:
    def __init__(self, root: Path, ttl_hours: int):
        self.root = root
        self.ttl = timedelta(hours=ttl_hours)

    def get(self, key: str) -> dict | None:
        path = self.root / f"{key}.json"
        if not path.exists():
            return None
        if datetime.now(UTC) - datetime.fromtimestamp(
            path.stat().st_mtime, tz=UTC
        ) > self.ttl:
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    def set(self, key: str, data: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / f"{key}.json").write_text(json.dumps(data))
```

Route timeline and search GETs through the cache. Extract a helper:

```python
async def _cached_get(
    self,
    client: httpx.AsyncClient,
    url: str,
    params: dict,
    cache: ResponseCache,
) -> dict | None:
    key = _cache_key("GET", url, params)
    cached = cache.get(key)
    if cached is not None:
        return cached
    resp = await client.get(
        url,
        params=params,
        headers={"Authorization": f"Bearer {self.bearer_token}"},
    )
    resp.raise_for_status()
    data = resp.json()
    cache.set(key, data)
    return data
```

Update `_fetch_timeline` and `_fetch_search` to use `_cached_get`. Instantiate the cache at the top of `fetch()`:

```python
response_cache = ResponseCache(CACHE_DIR / "responses", self.config.cache_ttl_hours)
```

Pass it down, and only call `_cached_get` inside try/except. On HTTP error, log warning and return `[]` as before.

- [ ] **Step 4: Run**

Run: `pytest tests/test_x_fetcher.py -v`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/fetchers/x.py tests/test_x_fetcher.py
git commit -m "feat(fetchers/x): cache API responses for 24h to avoid duplicate cost"
```

---

## Task 11: Wire `XFetcher` into `pipeline.py`

**Files:**
- Modify: `src/pipeline.py`
- Modify: `tests/test_pipeline.py`

- [ ] **Step 1: Add import + wiring**

In `src/pipeline.py` after the Medium fetcher block, add:

```python
if digest_config.sources.x is not None and digest_config.sources.x.enabled:
    from src.fetchers.x import XFetcher
    fetcher = XFetcher(
        config=digest_config.sources.x,
        bearer_token=settings.x_api_bearer_token,
        window_days=window_days,
    )
    items = await fetcher.fetch(since)
    all_items.extend(items)
```

- [ ] **Step 2: Update pipeline smoke test**

In `tests/test_pipeline.py`, assert that when `sources.x.enabled=True`, the pipeline invokes `XFetcher.fetch`. Use `unittest.mock.patch` on `src.fetchers.x.XFetcher`. If the existing test already mocks all fetchers, just add an X mock to the same pattern.

- [ ] **Step 3: Run**

Run: `pytest tests/test_pipeline.py -v`
Expected: pass.

- [ ] **Step 4: Commit**

```bash
git add src/pipeline.py tests/test_pipeline.py
git commit -m "feat(pipeline): wire XFetcher behind sources.x.enabled gate"
```

---

## Task 12: Extend `DigestOutput` schema + synthesizer prompt

**Files:**
- Modify: `src/models.py`
- Modify: `prompts/design.md`
- Modify: `tests/test_synthesizer.py`

- [ ] **Step 1: Add `voices_from_x` to models**

In `src/models.py`:

```python
class TweetMetrics(BaseModel):
    likes: int = 0
    reposts: int = 0
    replies: int = 0


class TweetCard(BaseModel):
    tweet_text: str
    author_handle: str
    author_name: str
    context: str
    tweet_url: str
    metrics: TweetMetrics


class DigestOutput(BaseModel):
    intro: str
    sections: list[DigestSection]
    honorable_mentions: list[HonorableMention]
    voices_from_x: list[TweetCard] = []  # optional, absent in older digests
    meta: DigestMeta
```

- [ ] **Step 2: Verify existing test fixtures still parse**

Run: `pytest tests/test_synthesizer.py -v`
Expected: pass without changes — `voices_from_x` defaults to empty list.

- [ ] **Step 3: Extend prompts/design.md**

After the `honorable_mentions` block in the JSON schema section of `prompts/design.md`, insert:

```json
  "voices_from_x": [
    {
      "tweet_text": "...full tweet text...",
      "author_handle": "lukew",
      "author_name": "Luke Wroblewski",
      "context": "Why this matters in 1 sentence, max 25 words.",
      "tweet_url": "https://x.com/lukew/status/...",
      "metrics": { "likes": 420, "reposts": 42, "replies": 15 }
    }
  ],
```

And append a new "Voices from X — selection rules" subsection under `## Rules`:

```markdown
## Voices from X

From items where `source_type == "x"`, produce a `voices_from_x` array (may be empty):

- Select 8–12 items; hard cap at 12.
- Prefer tweets that express a viewpoint, insight, or new information over announcements or memes.
- No more than 2 tweets per author (diversity).
- If a tweet effectively duplicates a story already in `sections` or `honorable_mentions`, drop it.
- `tweet_text` must be the verbatim original (use the input `snippet`, not `title`).
- `context` must be ≤ 25 words and explain relevance, not summarize — the tweet speaks for itself.
- `metrics.likes/reposts/replies` come from input `score` (likes), `metadata.retweet_count` (reposts), `comment_count` (replies).
- Tweets can still appear in `sections` or `honorable_mentions` if they're central to a story, but should then NOT appear in `voices_from_x` (avoid duplication).
```

- [ ] **Step 4: Add a synthesizer test for the new block**

Append to `tests/test_synthesizer.py` a test that checks a mocked LLM response with a `voices_from_x` block deserializes into `DigestOutput.voices_from_x` with two cards.

- [ ] **Step 5: Run**

Run: `pytest tests/test_synthesizer.py tests/test_pipeline.py -v`
Expected: pass.

- [ ] **Step 6: Commit**

```bash
git add src/models.py prompts/design.md tests/test_synthesizer.py
git commit -m "feat(synthesis): add voices_from_x block to DigestOutput schema"
```

---

## Task 13: HTML template + CSS for "Voices from X"

**Files:**
- Modify: `templates/digest.html`
- Modify: `static/style.css`

- [ ] **Step 1: Insert section in template**

In `templates/digest.html`, between the `{% endfor %}` closing the sections loop (line 26) and the `{% if digest.content.honorable_mentions %}` block:

```jinja
{% if digest.content.voices_from_x %}
<section class="voices-from-x">
    <h2 class="section-title">Voices from X</h2>
    <div class="tweet-grid">
        {% for card in digest.content.voices_from_x %}
        <article class="tweet-card">
            <header class="tweet-head">
                <span class="tweet-author">{{ card.author_name }}</span>
                <a class="tweet-handle"
                   href="https://x.com/{{ card.author_handle }}"
                   target="_blank" rel="noopener">@{{ card.author_handle }}</a>
            </header>
            <p class="tweet-text">{{ card.tweet_text }}</p>
            <p class="tweet-context"><em>{{ card.context }}</em></p>
            <footer class="tweet-meta">
                <span>♥ {{ card.metrics.likes }}</span>
                <span>↻ {{ card.metrics.reposts }}</span>
                <span>💬 {{ card.metrics.replies }}</span>
                <a href="{{ card.tweet_url }}" target="_blank" rel="noopener">View on X →</a>
            </footer>
        </article>
        {% endfor %}
    </div>
</section>
{% endif %}
```

Jinja2 `{{ ... }}` auto-escapes HTML by default — confirm `autoescape=True` in the environment (it is, per Jinja defaults when using `FileSystemLoader` with html extension autoescape). If not, wrap explicitly.

- [ ] **Step 2: Preserve tweet line breaks**

Add a small custom filter in `src/publishing/html_generator.py`:

```python
from markupsafe import escape, Markup

def _nl2br(value: str) -> Markup:
    return Markup("<br>".join(escape(line) for line in value.split("\n")))
```

And register it:

```python
env.filters["nl2br"] = _nl2br
```

Update the template to use it: `{{ card.tweet_text | nl2br }}`.

- [ ] **Step 3: Add styles**

Append to `static/style.css`:

```css
/* --- Voices from X ---------------------------------------- */

.voices-from-x {
  margin-block: var(--space-xl, 3rem);
}

.tweet-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: var(--space-md, 1rem);
}

.tweet-card {
  border: 1px solid var(--border, #e4e4e7);
  border-radius: 12px;
  padding: 1rem 1.1rem;
  background: var(--bg-card, #fff);
}

.tweet-head {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  margin-bottom: 0.5rem;
}

.tweet-author {
  font-weight: 600;
}

.tweet-handle {
  color: var(--text-muted, #666);
  font-size: 0.9em;
}

.tweet-text {
  white-space: pre-wrap;
  line-height: 1.45;
  margin-block: 0.5rem 0.75rem;
}

.tweet-context {
  color: var(--text-muted, #666);
  font-size: 0.92em;
  margin-block: 0.25rem 0.75rem;
}

.tweet-meta {
  display: flex;
  gap: 1rem;
  font-size: 0.85em;
  color: var(--text-muted, #666);
  border-top: 1px solid var(--border, #e4e4e7);
  padding-top: 0.5rem;
}

.tweet-meta a {
  margin-left: auto;
}
```

- [ ] **Step 4: Smoke test rendering**

Generate a digest JSON with a synthetic `voices_from_x` entry and confirm HTML output contains the section:

```bash
python -c "
import json
from pathlib import Path
from src.publishing.html_generator import generate_static_html
digest = {
    'digest_type': 'design', 'number': 999,
    'period_start': '2026-04-08', 'period_end': '2026-04-15',
    'content': {
        'intro': 'Test.', 'sections': [], 'honorable_mentions': [],
        'voices_from_x': [{
            'tweet_text': 'Line 1\nLine 2',
            'author_handle': 'lukew', 'author_name': 'Luke W',
            'context': 'Because.',
            'tweet_url': 'https://x.com/lukew/status/1',
            'metrics': {'likes': 10, 'reposts': 2, 'replies': 1},
        }],
        'meta': {'sources_processed': 0, 'items_fetched': 0, 'items_selected': 0,
                 'model': 'test', 'generated_at': '2026-04-15T00:00:00Z'}
    }
}
out = generate_static_html(digest, Path('/tmp/voicetest'))
html = out.read_text()
assert 'Voices from X' in html, 'section missing'
assert '@lukew' in html
assert 'Line 1<br>Line 2' in html
print('OK')
"
```

Expected: prints `OK`.

- [ ] **Step 5: Commit**

```bash
git add templates/digest.html static/style.css src/publishing/html_generator.py
git commit -m "feat(html): render Voices from X section with tweet cards"
```

---

## Task 14: `config.yaml` edits — X source, window_days, expanded HN & Reddit

**Files:**
- Modify: `config.yaml`
- Modify: `.env.example`

- [ ] **Step 1: Add `window_days` at top of config**

At the very top of `config.yaml` (before `digests:`):

```yaml
window_days: 7   # integer number of days all fetchers look back
```

- [ ] **Step 2: Drop `timeframe: "week"` from design digest's reddit block**

In `config.yaml` line 36, remove `timeframe: "week"`. (If the legacy `tech` digest block is still present at the top, strip `timeframe` there too.)

- [ ] **Step 3: Expand HN searches**

Under `digests.design.sources.hackernews.searches`, append:

```yaml
  - { query: "prototyping", min_points: 5 }
  - { query: "usability", min_points: 5 }
  - { query: "design skills", min_points: 3 }
  - { query: "paper.design OR pencil.dev", min_points: 3 }
  - { query: "Agent-Driven Interfaces OR A2UI", min_points: 3 }
```

- [ ] **Step 4: Expand Reddit subreddits**

Under `digests.design.sources.reddit.subreddits`, append:

```yaml
  - { name: "r/DesignSystems", min_score: 10 }
  - { name: "r/UXDesign", min_score: 10 }
  - { name: "r/prototyping", min_score: 5 }
  - { name: "r/paperdesign", min_score: 3 }
```

- [ ] **Step 5: Add X source block**

Under `digests.design.sources`, append:

```yaml
      x:
        enabled: true
        handles:
          # People (15)
          - lukew
          - jmspool
          - nathanacurtis
          - soleio
          - bigmediumjosh
          - brad_frost
          - danmall
          - jina
          - dylanfield
          - rauchg
          - idangazit
          - femkesvs
          - karrisaarinen
          - john_maeda
          - emollick
          # Product accounts (3)
          - figma
          - paper
          - pencildev
        searches:
          # Standard
          - { query: 'design tool OR "design tools"', min_faves: 10 }
          - { query: "ux design OR usability", min_faves: 10 }
          - { query: 'design system OR "design systems"', min_faves: 10 }
          - { query: "accessibility", min_faves: 10 }
          - { query: "css", min_faves: 10 }
          - { query: "prototyping", min_faves: 10 }
          # Niche
          - { query: '"design skills"', min_faves: 3 }
          - { query: '"Agent-Driven Interfaces" OR A2UI', min_faves: 3 }
        max_tweets_per_handle: 15
        max_tweets_per_search: 30
        digest_section_size: 10
```

- [ ] **Step 6: Remove stale RSSHub X feeds from design.rss.feeds**

In `config.yaml`, remove the four `http://localhost:1200/twitter/user/...` entries (lines 70–73) — X is now handled by the native fetcher.

- [ ] **Step 7: Update `.env.example`**

Append to `.env.example`:

```
# X / Twitter API (pay-per-use, app-only bearer)
X_API_BEARER_TOKEN=
```

- [ ] **Step 8: Validate config parses**

Run: `python -c "from pathlib import Path; from src.config import load_digest_configs; a = load_digest_configs(Path('config.yaml')); print(a.window_days, list(a.digests.keys()), a.digests['design'].sources.x.enabled)"`
Expected: `7 ['design'] True`.

- [ ] **Step 9: Commit**

```bash
git add config.yaml .env.example
git commit -m "feat(config): enable X fetcher and expand HN/Reddit topic coverage"
```

---

## Task 15: End-to-end smoke test

**Files:**
- Test only.

- [ ] **Step 1: Run the full test suite**

Run: `pytest -q`
Expected: all green. Fix any remaining test call-site issues from Tasks 1–4.

- [ ] **Step 2: Run the pipeline with X disabled (baseline)**

Temporarily set `digests.design.sources.x.enabled: false` in `config.yaml`, then:

Run: `python scripts/run_pipeline.py --digest design`
Expected: completes without errors; `voices_from_x` absent or empty in generated JSON.

Revert the enabled flag to `true`.

- [ ] **Step 3: Run the pipeline with X enabled (real API call)**

Ensure `X_API_BEARER_TOKEN` is populated in `.env`.

Run: `python scripts/run_pipeline.py --digest design`

Expected output contains:
```
INFO src.fetchers.x: X: fetched N tweets from 18 handles and 8 searches
```
Check `data/digests/design/<N>.html` for the "Voices from X" section.
Verify `data/cache/x_api/user_ids.json` exists and has 18 entries.
Verify `data/cache/x_api/responses/` contains cached JSON files.

- [ ] **Step 4: Re-run within 24h — confirm cache hit**

Re-run the same command. Expected: no `api.twitter.com` calls in the httpx log (all served from cache).

- [ ] **Step 5: Commit any test adjustments**

If the full test suite required tweaks, commit them as:

```bash
git add tests/
git commit -m "test: align suite with window_days + x fetcher integration"
```

- [ ] **Step 6: Final PR-ready commit / PR**

Offer to open a PR with `gh pr create` summarizing:
- X fetcher (18 handles + 8 searches, bearer-token auth, 24h cache, graceful failure)
- Global `window_days` setting; Reddit `t=` derived from it
- Topic expansion (HN searches + Reddit subreddits) bundled as config-only changes
- New `Voices from X` digest section with tweet cards

---

## Self-review checklist (pre-execution)

- [ ] All 15 handles + 3 product accounts from spec `### Curated handles (18)` are in Task 14's config block → present.
- [ ] All 8 search queries from spec `### Search queries (8)` are in Task 14's config → present.
- [ ] `window_days` replaces hardcoded `days=7` in spec-named three places (pipeline.py line 27, 109, 125) → Task 4.
- [ ] Reddit `t=` derivation mapping matches spec table (1–7→week, 8–30→month, 31–90→year) → Task 3 helper.
- [ ] Synthesizer output schema matches spec `voices_from_x` JSON shape → Task 12 models + prompt.
- [ ] HTML section placement: between `sections` and `honorable_mentions` per spec → Task 13 template placement confirmed.
- [ ] Graceful failure: any handle/search 4xx/5xx returns `[]` without aborting others → Task 9 test covers this.
- [ ] 24h response cache (spec "Rate limits & cost") → Task 10.
- [ ] Kill switch `enabled: false` → Task 5 default + Task 11 gate.
- [ ] `.env.example` updated → Task 14 step 7.
- [ ] No placeholders: every step has exact code or command.
