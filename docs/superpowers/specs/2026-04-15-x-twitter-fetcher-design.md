# X (Twitter) Fetcher — Design Spec

**Date:** 2026-04-15
**Status:** Draft — pending user review
**Target digest:** `design`

## Goal

Add a new source type `x` that fetches curated tweets from a list of design-focused accounts and keyword searches, feeds them through the existing triage + synthesis pipeline, and renders a dedicated "Voices from X" section in the weekly digest.

## Non-goals

- Media attachments (images/video from tweets)
- Real-time streaming; this is a batch, weekly pull
- Thread detection / assembly
- User-context OAuth 2.0 flow — app-only bearer is sufficient
- Writing tweets or any non-read operations

## High-level approach

- New fetcher `src/fetchers/x.py` implementing `BaseFetcher`, returning `RawItem` — same pattern as Reddit / HN / RSS / Medium fetchers.
- Zero changes in `aggregator`, `triage`, or database schema (the existing `source_type` + `metadata` columns are sufficient).
- New synthesis target: a `voices_from_x` block in the digest JSON, rendered as tweet-style cards between `sections` and `honorable_mentions` in the HTML template.
- New top-level `window_days` config value replaces hardcoded `days=7` throughout the pipeline — affects all fetchers, not only X.

## Sources

### Curated handles (18)

**People (15)** — personal accounts, high-signal opinion/insight:

| Handle | Group |
|---|---|
| @lukew | UX & product thinking |
| @jmspool | UX & product thinking |
| @nathanacurtis | UX & product thinking |
| @soleio | UX & product thinking |
| @bigmediumjosh | UX & product thinking |
| @brad_frost | Design systems |
| @danmall | Design systems |
| @jina | Design systems |
| @dylanfield | Design tools & engineering |
| @rauchg | Design tools & engineering |
| @idangazit | Design tools & engineering |
| @femkesvs | Design tools & engineering |
| @karrisaarinen | AI & creativity |
| @john_maeda | AI & creativity |
| @emollick | AI & creativity |

**Product accounts (3)** — announcements, demos, changelogs:

| Handle | Product |
|---|---|
| @figma | Figma |
| @paper | paper.design |
| @pencildev | pencil.dev |

(Groups are documentation-only; the fetcher treats handles as a flat list. People and product accounts share the same `voices_from_x` section — mix is intentional; LLM triage + synthesis decide the balance.)

### Search queries (8)

Two engagement tiers — niche topics have low tweet volume, so a lower `min_faves` floor prevents the bucket from being empty.

**Standard (`min_faves: 10`):**

| Query |
|---|
| `design tool OR "design tools"` |
| `ux design OR usability` |
| `design system OR "design systems"` |
| `accessibility` |
| `css` |
| `prototyping` |

**Niche (`min_faves: 3`):**

| Query |
|---|
| `"design skills"` |
| `"Agent-Driven Interfaces" OR A2UI` |

Note: `figma`, `paper.design`, and `pencil.dev` are handled via curated handles above, not as search queries.

## API contract

**Authentication:** Bearer token (app-only) via `X_API_BEARER_TOKEN` in `.env`.

**Endpoints:**

- Handles: `GET /2/users/by?usernames=<csv>` → resolve usernames to IDs once (cache in SQLite or a JSON map in `data/cache/x_api/user_ids.json`).
- Timelines: `GET /2/users/:id/tweets?exclude=replies,retweets&max_results=15&start_time=<since>&tweet.fields=public_metrics,created_at,lang&expansions=author_id&user.fields=username,name`
- Searches: `GET /2/tweets/search/recent?query=<q> min_faves:<n> lang:en -is:retweet -is:reply&max_results=30&start_time=<since>&tweet.fields=...&expansions=author_id&user.fields=...`

`<since>` is derived from the **global `window_days` setting** (see "Global time window" section below), not hardcoded.

**Rate limits & cost:**

- X API is pay-per-use with credit deduction; identical resource fetched twice in the same UTC day is charged once (built-in dedup).
- Expected weekly request volume: **~26 calls** (18 timelines + 8 searches), running once per week.
- Spending limit set in Developer Console (recommended: `$5/mo` as hard cap).
- Local response cache in `data/cache/x_api/` keyed by endpoint + params, 24h TTL, to avoid duplicate cost when pipeline runs multiple times per day during development.

## Fetch behavior

Per handle (sequential, with a 1-second sleep between API calls to stay polite — X API allows much higher rates but we are not in a hurry):

1. Resolve user ID (cached).
2. Fetch tweets published since `since` (derived from `window_days`, default 7d), `exclude=replies,retweets`, up to `max_tweets_per_handle` (default 15).
3. Map each tweet to `RawItem`:
   - `source_type = "x"`
   - `source_name = "@<handle>"`
   - `external_id = <tweet_id>`
   - `url = https://x.com/<handle>/status/<tweet_id>`
   - `title = <first 120 chars of tweet text>` (triage needs something short to reason about)
   - `score = public_metrics.like_count`
   - `comment_count = public_metrics.reply_count`
   - `author = @<handle>`
   - `published_at = created_at`
   - `snippet = <full tweet text>` (used by synthesizer for verbatim rendering)
   - `metadata = { "tweet_id", "author_name", "retweet_count", "quote_count", "bookmark_count", "impression_count" }`

Per search (same mapping, but `source_name = "X search: <query>"`).

**Dedup:** Aggregator already dedupes by `(source_type, external_id)` and by `normalized_url`. Tweet ID is globally unique, so a tweet appearing both in a timeline and a search result will dedupe correctly.

**Graceful failure:** Any X API error (401, 403, 429, 5xx) logs a warning and returns `[]` for that specific call. A failure in one handle must not prevent the rest of the pipeline from running — consistent with existing fetcher behavior (see `reddit.py:53`).

## Global time window

Replace the currently hardcoded `days=7` in `pipeline.py` with a top-level config value `window_days: int` (default: `7`), shared by **all fetchers and all digests**.

**Config placement** — top of `config.yaml`:

```yaml
window_days: 7   # integer number of days all fetchers look back

digests:
  design: ...
```

**Pydantic model:** new top-level `AppConfig` (or extend the existing yaml loader) with `window_days: int = 7` and validation `>= 1, <= 90`.

**Pipeline changes (`src/pipeline.py`):**

- Compute `since = datetime.now(UTC) - timedelta(days=app_config.window_days)` once at the top of `run_digest_pipeline`.
- Use the same `since` when writing `digests.period_start` to DB (currently hardcoded `now - timedelta(days=7)` in two places — replace both).
- Pass `since` to every fetcher (unchanged signature — they already accept `since: datetime`).

**Reddit timeframe derivation:**

Reddit's API accepts only `hour | day | week | month | year | all` for its `t=` parameter. Map `window_days` to the **nearest wider** Reddit bucket, then rely on the local `published_at > since` filter to trim to the exact window:

| `window_days` | Reddit `t=` |
|---|---|
| 1–7 | `week` |
| 8–30 | `month` |
| 31–90 | `year` |

Remove the explicit `timeframe: "week"` field from `RedditSourceConfig` — it becomes derived. (If per-source override is ever needed, re-introduce as optional.)

**HN / RSS / Medium / X:** no change — they already filter by `since` timestamp. Pass-through.

**Scope:** global only, no per-digest override (YAGNI; reconsider when a second digest with different cadence exists).

## Triage integration

No changes to `src/processing/triage.py`. Tweets flow through the same `gpt-4o-mini` relevance scoring (1–5) with `min_relevance = 2, min_pass = 25`. Because the design-digest triage prompt already evaluates items on topical relevance to UX / design / AI, we do not need tweet-specific prompting.

## Synthesis integration

Extend `prompts/design.md` so the synthesizer knows how to produce a `voices_from_x` block in its JSON output, using only items where `source_type = "x"`. The existing `sections` + `honorable_mentions` remain for non-X content.

**New output schema section:**

```json
{
  "voices_from_x": [
    {
      "tweet_text": "...",
      "author_handle": "lukew",
      "author_name": "Luke Wroblewski",
      "context": "Why this matters in 1 sentence.",
      "tweet_url": "https://x.com/lukew/status/...",
      "metrics": { "likes": 420, "reposts": 42, "replies": 15 }
    }
  ]
}
```

**Selection rules (in the prompt):**

- Prefer tweets that express a viewpoint, insight, or new information over announcements/memes.
- Target 8–12 items (hard cap via `digest_section_size` in config; synthesizer MUST NOT exceed).
- No more than 2 tweets per author (diversity).
- If a tweet effectively duplicates a story already in `sections` or `honorable_mentions`, drop it.
- `context` must be ≤ 25 words and explain relevance, not summarize — the tweet speaks for itself.

## HTML rendering

Extend `src/publishing/html_generator.py` and the Jinja template:

- Add a section titled "Voices from X" between `sections` and `honorable_mentions`.
- Render each item as a tweet-like card: author + handle, full tweet text (preserve line breaks), metrics row, 1-line italic context, link to original.
- Escape HTML; strip/render links inside tweet text conservatively.
- Hidden if `voices_from_x` is empty or missing (pipeline must tolerate older digests without the field).

Small visual adjustments to CSS to match existing digest styling — this is not a redesign, just a new block that fits in.

## Config changes

Extend `config.yaml` for `digests.design.sources`:

```yaml
x:
  enabled: true
  handles:
    # People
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
    # Product accounts
    - figma
    - paper
    - pencildev
  searches:
    # Standard — high-volume topics
    - { query: 'design tool OR "design tools"', min_faves: 10 }
    - { query: "ux design OR usability", min_faves: 10 }
    - { query: 'design system OR "design systems"', min_faves: 10 }
    - { query: "accessibility", min_faves: 10 }
    - { query: "css", min_faves: 10 }
    - { query: "prototyping", min_faves: 10 }
    # Niche — low-volume, lower threshold
    - { query: '"design skills"', min_faves: 3 }
    - { query: '"Agent-Driven Interfaces" OR A2UI', min_faves: 3 }
  max_tweets_per_handle: 15
  max_tweets_per_search: 30
  digest_section_size: 10   # hard cap on items in the "Voices from X" section
```

Extend `src/config.py` with a `XSourceConfig` pydantic model matching this shape.

Extend `.env.example`:

```
X_API_BEARER_TOKEN=
```

## Ops & safety

- **Kill switch:** `digests.design.sources.x.enabled = false` disables the fetcher without removing config.
- **Spending cap:** User configures $5/mo (or chosen) hard cap in X Developer Console.
- **Usage logging:** Fetcher logs at INFO level: `X: fetched N tweets from H handles and S searches (K API calls)`.
- **Secret handling:** Bearer token only in `.env` (gitignored). Never logged.

## Out-of-scope but bundled: expand HN searches & Reddit subreddits

User confirmed the new topic areas (prototyping, usability, design skills, paper.design / pencil.dev, Agent-Driven Interfaces) should also be tracked on HN and Reddit, not just X. These are **pure `config.yaml` edits** — no code changes — but belong in the same PR for topical coherence.

**Add to `digests.design.sources.hackernews.searches`:**

```yaml
- { query: "prototyping", min_points: 5 }
- { query: "usability", min_points: 5 }
- { query: "design skills", min_points: 3 }
- { query: "paper.design OR pencil.dev", min_points: 3 }
- { query: "Agent-Driven Interfaces OR A2UI", min_points: 3 }
```

(Lower `min_points` for niche terms matches the X tiering logic.)

**Add to `digests.design.sources.reddit.subreddits`:**

```yaml
- { name: "r/DesignSystems", min_score: 10 }
- { name: "r/UXDesign", min_score: 10 }
- { name: "r/prototyping", min_score: 5 }
- { name: "r/paperdesign", min_score: 3 }
```

(r/paperdesign confirmed to exist — linked from paper.design footer.)

## Testing

- Unit tests with mocked `httpx` responses for: timeline fetch, search fetch, user-id resolution, graceful 401/429/5xx handling, empty response, rate-limit backoff.
- Golden-path integration test: run the fetcher against a recorded fixture and verify output `RawItem` shape + counts.
- Pipeline smoke test: run the full `design` digest with X fetcher enabled against fixtures, confirm `voices_from_x` present in JSON output.

## Open questions

None. All decisions approved by user in brainstorming session on 2026-04-15.

## Decisions log (from brainstorming)

- Approach: **A3 + D1** — curated accounts (18 handles: 15 people + 3 product accounts) + search queries covering expanded topic set.
- Volume: **S3** — large pool (~510 tweets/week: 18 handles × 15 + 8 searches × 30), 8–12 items in final digest.
- Format: **F3 hybrid** — verbatim tweet text + 1-sentence LLM-authored context.
- X output split: **B (single mixed section)** — people + product accounts share one `voices_from_x` block; triage and synthesis handle the balance.
- Handles verified via Playwright against live x.com on 2026-04-15:
  - corrected @ppk → @bigmediumjosh (@ppk is Peter-Paul Koch, not Josh Clark)
  - corrected @femkevdv → @femkesvs (@femkevdv is inactive account)
  - removed @svpino (Santiago Valdarrama, ML engineering — off-topic for design digest)
  - added product handles @figma, @paper, @pencildev (resolved @paper from paper.design footer; @pencildev resolved directly).
- Global time window: **integer `window_days`, top-level in `config.yaml`, default 7** — replaces hardcoded `days=7` in `pipeline.py`. Reddit `t=` derived from window. No per-digest override for now.
- Topical expansion applies to HN searches and Reddit subreddits too — bundled as config-only changes in same PR.
