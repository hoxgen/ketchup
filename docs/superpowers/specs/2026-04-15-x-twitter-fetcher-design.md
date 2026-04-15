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

## Sources

### Curated handles (15)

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

(Groups are documentation-only; the fetcher treats them as a flat list.)

### Search queries (mirror HN)

| Query | min_faves |
|---|---|
| `figma` | 10 |
| `design tool` | 10 |
| `ux design` | 10 |
| `design system` | 10 |
| `accessibility` | 10 |
| `css` | 10 |

## API contract

**Authentication:** Bearer token (app-only) via `X_API_BEARER_TOKEN` in `.env`.

**Endpoints:**

- Handles: `GET /2/users/by?usernames=<csv>` → resolve usernames to IDs once (cache in SQLite or a JSON map in `data/cache/x_api/user_ids.json`).
- Timelines: `GET /2/users/:id/tweets?exclude=replies,retweets&max_results=15&start_time=<7d-ago>&tweet.fields=public_metrics,created_at,lang&expansions=author_id&user.fields=username,name`
- Searches: `GET /2/tweets/search/recent?query=<q> min_faves:10 lang:en -is:retweet -is:reply&max_results=30&tweet.fields=...&expansions=author_id&user.fields=...`

**Rate limits & cost:**

- X API is pay-per-use with credit deduction; identical resource fetched twice in the same UTC day is charged once (built-in dedup).
- Expected weekly request volume: **~21 calls** (15 timelines + 6 searches), running once per week.
- Spending limit set in Developer Console (recommended: `$5/mo` as hard cap).
- Local response cache in `data/cache/x_api/` keyed by endpoint + params, 24h TTL, to avoid duplicate cost when pipeline runs multiple times per day during development.

## Fetch behavior

Per handle (sequential, with a 1-second sleep between API calls to stay polite — X API allows much higher rates but we are not in a hurry):

1. Resolve user ID (cached).
2. Fetch last 7 days of original tweets (`exclude=replies,retweets`), up to 15.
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
  searches:
    - { query: "figma", min_faves: 10 }
    - { query: "design tool", min_faves: 10 }
    - { query: "ux design", min_faves: 10 }
    - { query: "design system", min_faves: 10 }
    - { query: "accessibility", min_faves: 10 }
    - { query: "css", min_faves: 10 }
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

## Testing

- Unit tests with mocked `httpx` responses for: timeline fetch, search fetch, user-id resolution, graceful 401/429/5xx handling, empty response, rate-limit backoff.
- Golden-path integration test: run the fetcher against a recorded fixture and verify output `RawItem` shape + counts.
- Pipeline smoke test: run the full `design` digest with X fetcher enabled against fixtures, confirm `voices_from_x` present in JSON output.

## Open questions

None. All decisions approved by user in brainstorming session on 2026-04-15.

## Decisions log (from brainstorming)

- Approach: **A3 + D1** — curated accounts (self-managed list of 15) + search queries mirroring HN queries.
- Volume: **S3** — large pool (~405 tweets/week: 15 handles × 15 + 6 searches × 30), 8–12 items in final digest.
- Format: **F3 hybrid** — verbatim tweet text + 1-sentence LLM-authored context.
- Handles verified via Playwright against live x.com on 2026-04-15 (corrected @ppk → @bigmediumjosh, @femkevdv → @femkesvs, removed @svpino as off-topic for design).
