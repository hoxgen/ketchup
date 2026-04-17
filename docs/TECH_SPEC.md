# Ketchup — Technical Specification

## Overview

AI-generated digest pipeline: sbírat → deduplikovat → triáž → syntetizovat → publikovat.

Multi-digest architektura od prvního dne. Každý digest má vlastní zdroje, plán, LLM prompt, jazyk a výstup. MVP běží s jedním digestem (`design` — "UX & AI Weekly"). Přidání nového digestu = nový blok v `config.yaml` + soubor promptu, žádné změny kódu.

Single-user MVP. Bez auth, bez multi-tenancy, bez personalizace.

---

## 1. Architektura

```
┌──────────────────────────────────────────────────────────┐
│           ORCHESTRÁTOR (FastAPI lifespan task)            │
│  Čte config → kontroluje plány → spouští digesty         │
│                                                          │
│  ┌────────────────────────────────────────────────────┐  │
│  │              PIPELINE NA DIGEST                     │  │
│  │                                                    │  │
│  │  ┌────────┐ ┌────┐ ┌─────┐ ┌────────┐ ┌────────┐  │  │
│  │  │ Reddit │ │ HN │ │ RSS │ │ Medium │ │   X    │  │  │
│  │  │Fetcher │ │    │ │     │ │Fetcher │ │Fetcher │  │  │
│  │  └───┬────┘ └──┬─┘ └──┬──┘ └───┬────┘ └───┬────┘  │  │
│  │      └─────────┴──────┴────────┴───────────┘       │  │
│  │                         ▼                          │  │
│  │             ┌─────────────────────┐                │  │
│  │             │     Aggregator      │                │  │
│  │             │  (URL dedup + DB    │                │  │
│  │             │   persist/upsert)   │                │  │
│  │             └──────────┬──────────┘                │  │
│  │                        ▼                           │  │
│  │             ┌─────────────────────┐                │  │
│  │             │       Triage        │                │  │
│  │             │  (LLM relevance     │                │  │
│  │             │   scoring 1–5)      │                │  │
│  │             └──────────┬──────────┘                │  │
│  │                        ▼                           │  │
│  │             ┌─────────────────────┐                │  │
│  │             │   LLM Synthesis     │                │  │
│  │             │  (per-digest        │                │  │
│  │             │   prompt file)      │                │  │
│  │             └──────────┬──────────┘                │  │
│  │                        ▼                           │  │
│  │             ┌─────────────────────┐                │  │
│  │             │     Publisher       │                │  │
│  │             │  (HTML + epub)      │                │  │
│  │             └─────────────────────┘                │  │
│  └────────────────────────────────────────────────────┘  │
│                                                          │
└──────────────────────────────────────────────────────────┘

┌─────────────────┐     ┌─────────────────┐
│    SQLite DB     │     │   FastAPI Web    │
│  (items, digests,│     │  (servuje HTML,  │
│   fetch_runs)    │     │   archiv, epub)  │
└─────────────────┘     └─────────────────┘
```

### Pipeline stages (5 fází)

1. **Fetch** — každý fetcher načte položky z upstream API za `window_days` zpětně; výsledky se mergují do jednoho listu.
2. **Aggregate** — URL dedup přes normalizovanou URL, upsert do DB (idempotentní).
3. **Triage** — rychlý LLM call (gpt-4o-mini, temp=0) ohodnotí relevanci každé položky 1–5; položky pod `triage_min_relevance` propadnou; pokud jich projde méně než `triage_min_pass`, vezme se top-N řazené sestupně.
4. **Synthesize** — hlavní LLM call generuje strukturovaný JSON digest (sekce, honorable mentions, voices from X).
5. **Publish** — HTML generátor (Jinja2) zapíše statický soubor; epub generátor (ebooklib) je dostupný na vyžádání přes HTTP endpoint.

### Fetch vs. Synth oddělení

Fetch běží denně (24h interval, `is_fetch_due`); synth běží podle plánu digestu (typicky týdně, `is_digest_due`). DB slouží jako warm cache — synth vždy augmentuje čerstvě načtené položky o položky z DB uložené dříve v okně (`_load_recent_items_from_db`), takže přechodný výpadek API v den syntézy digest nepřeruší.

---

## 2. Adresářová struktura

```
ketchup/
├── README.md
├── pyproject.toml
├── .env.example
├── .env                          # lokální, gitignored
│
├── src/
│   ├── __init__.py
│   ├── main.py                   # FastAPI app + lifespan task
│   ├── config.py                 # Settings z env vars + DigestConfig
│   ├── models.py                 # RawItem, DigestOutput, TweetCard, …
│   ├── pipeline.py               # Orchestrace pipeline na digest
│   ├── scheduler.py              # is_digest_due / is_fetch_due / mark_fetch_run
│   │
│   ├── fetchers/                 # Moduly pro sběr dat
│   │   ├── __init__.py
│   │   ├── base.py               # Abstraktní BaseFetcher
│   │   ├── reddit.py             # Reddit public JSON API
│   │   ├── hackernews.py         # HN Algolia search API
│   │   ├── rss.py                # RSS/Atom (feedparser) + Google News feeds
│   │   ├── medium.py             # Medium RSS feeds (bez scraping clapů)
│   │   └── x.py                 # X/Twitter API (handles + keyword searches)
│   │
│   ├── processing/               # Zpracování dat
│   │   ├── __init__.py
│   │   ├── aggregator.py         # Cross-source dedup + normalizace + DB persist
│   │   ├── url_normalizer.py     # URL kanonizace
│   │   ├── triage.py             # LLM relevance scoring (1–5)
│   │   └── synthesizer.py        # LLM generování digestu
│   │
│   ├── publishing/               # Výstupní formáty
│   │   ├── __init__.py
│   │   ├── html_generator.py     # Jinja2 statický HTML
│   │   └── epub_generator.py     # ebooklib epub (ke stažení z HTTP endpointu)
│   │
│   └── db/                       # Databázová vrstva
│       ├── __init__.py
│       ├── database.py           # Správa aiosqlite spojení
│       └── migrations.py         # DDL schema (SCHEMA_SQL)
│
├── templates/                    # Jinja2 HTML šablony
│   ├── base.html
│   ├── digest.html               # Stránka digestu
│   ├── archive.html              # Seznam digestů
│   ├── debug_items.html          # Debug stránka načtených položek
│   ├── styleguide.html
│   ├── alt.html                  # Experimentální masonry layout
│   └── components/
│       ├── item_card.html
│       └── feed_tabs.html
│
├── static/                       # CSS, minimální JS
│   └── style.css
│
├── config.yaml                   # Multi-digest konfigurace
│
├── prompts/                      # LLM prompty (jeden na digest)
│   ├── design.md                 # UX & AI Weekly — synthesis prompt
│   ├── triage_design.md          # UX & AI Weekly — triage prompt
│   └── ux-tech.md                # (starší verze, ponechána pro referenci)
│
├── tests/
│   ├── test_fetchers.py
│   ├── test_aggregator.py
│   ├── test_synthesizer.py
│   └── test_url_normalizer.py
│
├── scripts/
│   └── run_pipeline.py           # CLI: python scripts/run_pipeline.py --digest design
│
└── data/
    ├── ketchup.db                # SQLite databáze
    └── digests/                  # Vygenerované statické HTML soubory
        └── design/
```

---

## 3. Datový model (SQLite)

### Tabulka: `sources`

| Sloupec | Typ | Popis |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| name | TEXT NOT NULL | Lidsky čitelný název (např. "r/webdev") |
| type | TEXT NOT NULL | "reddit" / "hackernews" / "rss" / "medium" / "x" |
| config | TEXT (JSON) | Konfigurace specifická pro zdroj |
| active | BOOLEAN | Zapnout/vypnout bez smazání |
| created_at | DATETIME | |

### Tabulka: `items`

| Sloupec | Typ | Popis |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| source_id | INTEGER FK | Reference na sources |
| external_id | TEXT | Původní ID ze zdroje (Reddit ID, HN ID, tweet ID, …) |
| url | TEXT NOT NULL | Původní URL obsahu |
| normalized_url | TEXT NOT NULL | Kanonizovaná URL pro dedup |
| title | TEXT NOT NULL | Původní nadpis |
| score | INTEGER | Upvotes / body / likes v době načtení |
| comment_count | INTEGER | Počet komentářů / odpovědí |
| author | TEXT | Původní autor |
| published_at | DATETIME | Kdy byl obsah původně publikován |
| fetched_at | DATETIME | Kdy jsme ho načetli |
| snippet | TEXT | Prvních ~500 znaků obsahu, pokud dostupné |
| metadata | TEXT (JSON) | Zdrojově specifická extra data (incl. `sources` list) |

**Index:** UNIQUE na `normalized_url` pro dedup (upsert idempotentní).

### Tabulka: `digests`

| Sloupec | Typ | Popis |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| digest_type | TEXT NOT NULL | ID digestu z configu (`design`, …) |
| number | INTEGER | Pořadové číslo na typ (#1, #2, …) |
| period_start | DATE | Začátek pokrytého období |
| period_end | DATE | Konec pokrytého období |
| intro | TEXT | LLM-generovaný úvodní odstavec |
| content | TEXT (JSON) | Plný strukturovaný digest (viz JSON schema níže) |
| llm_model | TEXT | Model použitý pro syntézu |
| llm_tokens_in | INTEGER | Spotřebované vstupní tokeny |
| llm_tokens_out | INTEGER | Spotřebované výstupní tokeny |
| items_fetched | INTEGER | Celkový počet položek před filtrováním |
| items_selected | INTEGER | Počet položek zahrnutých do digestu |
| published_at | DATETIME | Kdy byl vygenerován HTML |
| created_at | DATETIME | |

**Index:** UNIQUE na `(digest_type, number)`.

### Tabulka: `digest_items`

| Sloupec | Typ | Popis |
|---|---|---|
| id | INTEGER PK | Auto-increment |
| digest_id | INTEGER FK | Reference na digests |
| item_id | INTEGER FK | Reference na items |
| position | INTEGER | Pořadí v digestu |
| section | TEXT | Název sekce |
| is_honorable_mention | BOOLEAN | True pokud je v honorable mentions |

### Tabulka: `fetch_runs`

| Sloupec | Typ | Popis |
|---|---|---|
| digest_type | TEXT PK | ID digestu |
| last_run_at | DATETIME NOT NULL | Timestamp posledního fetch runu |

Slouží k rozhodování `is_fetch_due` — brání zbytečnému opakování fetche při každém startu serveru.

---

## 4. Digest JSON Schema

LLM generuje tuto strukturu. Uložena v `digests.content`.

```json
{
  "intro": "2–3 věty: co dominovalo tento týden, co překvapilo, co nabírá momentum",
  "sections": [
    {
      "title": "Název sekce",
      "items": [
        {
          "headline": "Max 150 znaků",
          "summary": "300–1000 znaků vysvětlující co se stalo a co to znamená",
          "why_it_matters": "Max 200 znaků — specifická relevance pro UX/UI designéry (vynechat pokud nelze napsat něco neobvyklého)",
          "tags": ["specific", "reusable", "tags"],
          "difficulty": "quick_read|deep_dive|technical|discussion",
          "sources": [
            {
              "platform": "hackernews|reddit|rss|medium|x",
              "source_name": "Smashing Magazine",
              "url": "https://...",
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
      "headline": "Krátký nadpis",
      "url": "https://...",
      "platform": "hackernews|reddit|rss|medium|x"
    }
  ],
  "voices_from_x": [
    {
      "tweet_text": "...plný text tweetu (verbatim z input snippet)...",
      "author_handle": "lukew",
      "author_name": "Luke Wroblewski",
      "context": "Proč to je relevantní, max 25 slov.",
      "tweet_url": "https://x.com/lukew/status/...",
      "metrics": { "likes": 420, "reposts": 42, "replies": 15 }
    }
  ],
  "meta": {
    "sources_processed": 8,
    "items_fetched": 347,
    "items_selected": 9,
    "model": "gpt-4o-mini",
    "generated_at": "2026-04-13T18:00:00Z",
    "items_by_source": { "rss": 180, "hackernews": 95, "reddit": 50, "x": 22 },
    "selected_by_source": { "rss": 5, "hackernews": 2, "reddit": 2, "x": 0 }
  }
}
```

### Difficulty enum

- `quick_read` — krátký článek, oznámení, launch nástroje
- `deep_dive` — long-form, výzkumný paper, detailní analýza
- `technical` — kód-heavy, vyžaduje doménové znalosti
- `discussion` — hodnotné primárně pro komunitní diskuzi, ne odkaz samotný

### `voices_from_x`

Pole TweetCard objektů vybíraných z položek kde `source_type == "x"`. Renderováno jako tweet-card grid na stránce digestu. Pravidla výběru jsou definována v prompt souboru (design.md: přesně 6, max 2 tweety na autora, bez duplikace s `sections`/`honorable_mentions`).

---

## 5. API kontrakty

### 5.1 Fetchery

Každý fetcher implementuje:

```python
class BaseFetcher(ABC):
    @abstractmethod
    async def fetch(self, since: datetime) -> list[RawItem]:
        """Načte položky publikované od `since`. Vrací normalizovaný list RawItem."""
        pass
```

```python
@dataclass
class RawItem:
    source_type: str          # "reddit" | "hackernews" | "rss" | "medium" | "x"
    source_name: str          # "r/webdev" | "Hacker News" | "Simon Willison"
    external_id: str          # ID specifické pro platformu
    url: str                  # původní URL obsahu
    title: str
    score: int | None         # upvotes / likes; None pro RSS
    comment_count: int | None
    author: str | None
    published_at: datetime | None
    snippet: str | None       # výňatek textu těla, pokud dostupný
    discussion_url: str | None  # HN/Reddit diskuzní stránka (odlišná od URL obsahu)
    metadata: dict            # cokoliv specifického pro zdroj
```

### 5.2 Reddit Fetcher

```
GET https://www.reddit.com/r/{subreddit}/top.json?t=week&limit={fetch_limit}
Headers: User-Agent: ketchup/0.1
```

Parsuje `data.children[].data` → mapuje na RawItem. Filtruje podle `min_score` z configu.

### 5.3 HackerNews Fetcher (Algolia)

```
GET https://hn.algolia.com/api/v1/search
Params:
  tags=story
  numericFilters=created_at_i>{unix_timestamp}
  hitsPerPage={hits_per_page}
  query={query}              (prázdný = globální, nebo per-query z config.searches)
```

Podporuje per-query `min_points` přes `config.searches` — nízký threshold pro niche dotazy, vyšší pro obecné. Výsledky se dedupují přes URL před předáním aggregatoru.

### 5.4 RSS Fetcher

```python
import feedparser
feed = feedparser.parse(url)
# Mapuje feed.entries[] → RawItem
# score a comment_count = None pro RSS položky
```

Podporuje Google News search feeds (RSS URL s `q=` parametrem) — bez API klíče, zachytí product announcements.

### 5.5 Medium Fetcher

RSS-based (Medium poskytuje standardní Atom feed pro publikace). Konfigurace:
- `feeds`: list URL + volitelný `name` pro source_name
- `max_items_per_feed`: limit položek na feed
- `fetch_claps: false` — Medium blokuje scraping; clap count není dostupný

### 5.6 X/Twitter Fetcher

Používá X API s bearer tokenem. Dvě strategie sběru:
- **Handles** — načítá timeline handles z `config.x.handles` (max `max_tweets_per_handle` tweetů na handle)
- **Keyword searches** — dotazy z `config.x.searches` s per-query `min_faves` (max `max_tweets_per_search` na dotaz)

Tweety se mapují na RawItem: `source_type="x"`, `score=likes_count`, `comment_count=reply_count`, `snippet=tweet_text`, `metadata.retweet_count`. Výsledky X tvoří samostatnou sekci `voices_from_x` v digest JSON (nevkládají se do standardních sekcí, pokud nezaujmou pozici hlavního příběhu).

### 5.7 URL Normalizace

```python
def normalize_url(url: str) -> str:
    """
    1. Parse URL
    2. Odstraní tracking params: utm_*, ref, source, fbclid, gclid, atd.
    3. Odstraní trailing slashes
    4. Lowercase scheme a host
    5. Seřadí zbývající query params
    6. Vrátí normalizovaný string
    """
```

Odstraněné tracking parametry: `utm_source, utm_medium, utm_campaign, utm_term, utm_content, ref, source, fbclid, gclid, mc_cid, mc_eid`

### 5.8 Triage

```python
async def triage_items(
    items: list[RawItem],
    prompt_file: str,
    api_key: str,
    model: str = "gpt-4o-mini",
    min_relevance: int = 3,
    min_pass: int = 20,
) -> list[RawItem]:
    """Ohodnotí položky 1–5 pro relevanci tématu. Vrátí ty s >= min_relevance.
    
    Pokud projde filtrací méně než min_pass položek, vezme se top-N sestupně podle skóre.
    Input pro triage LLM: [{"index": i, "title": ..., "source": ..., "snippet": ...}]
    Output schema: {"scores": [{"index": i, "relevance": 1-5}]}
    Temperature: 0.0
    """
```

### 5.9 LLM Synthesis

```python
async def synthesize(
    items: list[RawItem],
    system_prompt_file: str,
    api_key: str,
    model: str,
) -> DigestOutput:
    """
    Input: list RawItem serializovaný jako JSON
    System prompt: načten z per-digest prompt souboru
    Output: DigestOutput (Pydantic model)
    response_format: {"type": "json_object"}
    temperature: 0.3
    """
```

### 5.10 Web Endpointy (FastAPI)

```
GET /                                    → Nejnovější digest (HTML)
GET /archive                             → Seznam digestů (HTML, filtrovaný podle ?feed=)
GET /{digest_type}/latest                → Nejnovější digest daného typu (HTML)
GET /{digest_type}/{number}              → Specifický digest (HTML)
GET /{digest_type}/latest/epub           → Nejnovější digest jako epub (ke stažení)
GET /{digest_type}/{number}/epub         → Specifický digest jako epub (ke stažení)
GET /api/digest/{digest_type}/latest     → Nejnovější digest (JSON)
GET /health                              → Stav aplikace
GET /debug/items                         → Debug stránka načtených položek (?days=7&source=rss)
```

---

## 6. LLM Prompt strategie

Každý digest má vlastní prompt soubor v `prompts/` (referenced jako `llm.system_prompt_file` v config). Umožňuje nezávislou iteraci promptů bez dotyku kódu. Navíc separátní triage prompt (`llm.triage_prompt_file`) pro levnou pre-filtraci.

### 6.1 Struktura synthesis promptu

Každý synthesis prompt instruuje LLM:

1. **Vybrat** nejvýznamnější položky ze vstupu (počet dle `max_items`)
2. **Mergovat** položky o stejném tématu z různých zdrojů do jednoho záznamu
3. **Seskupit** vybrané položky do tematických sekcí
4. **Generovat** pro každou položku: headline, summary, why_it_matters, tags, difficulty
5. **Napsat** úvodní odstavec pro celý digest
6. **Vybrat** honorable mentions ze zbývajících položek
7. **Sestavit** `voices_from_x` z X/Twitter položek
8. **Vrátit** striktně validní JSON odpovídající schématu

### 6.2 Obecné principy promptu

- Kritéria výběru: relevance > signal strength > novelty > depth
- Tón: informativní, stručný, bez hype. "X released Y" ne "X just dropped a GAME-CHANGING Y"
- Shrnutí musí přidávat hodnotu nad nadpis — vysvětlit *co se stalo* a *proč to záleží*
- Tagy musí být specifické a opakovaně použitelné (ne jednoúčelové)
- Nikdy nevymýšlet fakta ani URL — pouze reference z poskytnutého vstupu

### 6.3 Per-digest specifika

| Digest | Jazyk | Persona čtenáře | Prompt soubor |
|---|---|---|---|
| `design` | EN | UX/UI designer, product engineer | `prompts/design.md` |

Triage prompt je separátní soubor (`triage_design.md`) — definuje relevanční kritéria bez syntézní logiky.

### 6.4 Source diversity pravidla (příklad z design digestu)

- Z Reddit nebo HN musí pocházet alespoň 2 položky finálních sekcí
- Max 4 položky z jednoho RSS zdroje celkem (sekce + honorable mentions)
- Preference cross-source validace (stejné téma z více zdrojů)

---

## 7. Konfigurace

### 7.1 Secrets a infra — environment variables (`.env`)

```bash
# LLM
LLM_PROVIDER=openai            # openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...

# Reddit
REDDIT_USER_AGENT=ketchup/0.1 by /u/youruser

# X/Twitter
X_API_BEARER_TOKEN=AAAA...

# App
DATABASE_PATH=data/ketchup.db
DIGEST_OUTPUT_DIR=data/digests
HOST=0.0.0.0
PORT=8000
```

### 7.2 Definice digestů — `config.yaml`

Globální klíč `window_days` (integer) řídí kolik dní zpátky všechny fetchery sahají. Každý digest může override lokálně přes `window_days` blok.

```yaml
window_days: 7   # globální fallback

digests:
  design:                             # ← digest ID (CLI, DB, output paths)
    name: "UX & AI Weekly"
    language: en
    schedule: "weekly:sunday:20:00"
    description: "Weekly signal for UX/UI designers: ..."
    max_items: 12
    sources:
      reddit:
        subreddits:
          - { name: "r/userexperience", min_score: 10 }
          - { name: "r/MachineLearning", min_score: 25 }
          - { name: "r/DesignSystems", min_score: 10 }
        fetch_limit: 50
      hackernews:
        min_points: 15
        hits_per_page: 100
        searches:
          - { query: "figma", min_points: 20 }
          - { query: "design skills", min_points: 3 }
      rss:
        feeds:
          - { url: "https://www.nngroup.com/feed/rss/", name: "Nielsen Norman Group" }
          - { url: "https://news.google.com/rss/search?q=figma+AI&...", name: "Google News: Figma" }
      medium:
        feeds:
          - { url: "https://uxdesign.cc/feed", name: "UX Collective" }
        max_items_per_feed: 15
        fetch_claps: false
      x:
        enabled: true
        handles: [lukew, jmspool, brad_frost, figma, ...]
        searches:
          - { query: 'design tool OR "design tools"', min_faves: 10 }
          - { query: '"Agent-Driven Interfaces" OR A2UI', min_faves: 3 }
        max_tweets_per_handle: 15
        max_tweets_per_search: 30
        digest_section_size: 10
    llm:
      system_prompt_file: "prompts/design.md"
      triage_prompt_file: "prompts/triage_design.md"
      triage_model: gpt-4o-mini
      triage_min_relevance: 2
      triage_min_pass: 25
```

### 7.3 Formát plánu (schedule)

- `weekly:<day>:<HH>:<MM>` — spouští se jednou týdně v daný den (Europe/Prague timezone)
- `monthly:<day_of_month>:<HH>:<MM>` — spouští se jednou za měsíc

Scheduler (`src/scheduler.py`) parsuje formát a vrací `last_scheduled_occurrence` jako tz-aware datetime. Poznámka: aktuální implementace `last_scheduled_occurrence` podporuje pouze `weekly` formát; `monthly` podpora je plánována pro budoucí digesty.

### 7.4 Deduplication scope

Dedup je globální přes normalizovanou URL (UNIQUE index na `items.normalized_url`). Cross-digest dedup je zahrnut "zdarma" — pokud dva digesty sdílejí zdroje, URL se uloží jen jednou.

---

## 8. Scheduler

`src/scheduler.py` poskytuje tři funkce:

### `is_digest_due(digest_id, config, db) → bool`

Digest je splatný pokud:
- Nikdy nebyl vygenerován, NEBO
- Poslední digest byl vytvořen před nejbližší minulou scheduled occurrence.

Porovnání: `last_created_at < last_scheduled_occurrence(config.schedule)`

### `is_fetch_due(digest_id, db, interval_hours=24) → bool`

Fetch je splatný pokud se v `fetch_runs` tabulce nenachází záznam pro digest, nebo pokud uplynulo více než `interval_hours` od `last_run_at`.

### `mark_fetch_run(digest_id, db) → None`

Upsertuje záznam do `fetch_runs`. Voláno vždy po fetch pokusu (i při prázdném výsledku nebo chybě fetcheru) — jinak by server reboot přepsal 24h bránu.

### FastAPI lifespan task

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    db = Database(settings.database_path)
    await db.initialize()
    asyncio.create_task(_run_due_digests(settings, db))
    yield
    await db.close()
```

`_run_due_digests` iteruje přes všechny digesty v configu a:
1. Pokud `is_fetch_due` → spustí `fetch_for_digest` (decouplovaný od syntézy)
2. Pokud `is_digest_due` → spustí `run_digest_pipeline` (celý pipeline včetně syntézy)

Fetch a synth chyby jsou zachytávány nezávisle — selhání jednoho digestu neovlivní ostatní.

---

## 9. Publishing

### 9.1 HTML (Jinja2)

`src/publishing/html_generator.py` renderuje `templates/digest.html` s custom filtry:
- `urlhost` — extrahuje doménu z URL pro zobrazení
- `nl2br` — převádí newlines na `<br>` (Markup-safe)
- `format_date_range` — formátuje `period_start`/`period_end` do čitelného rozsahu

Statické soubory se zapisují do `data/digests/{digest_type}/{number}.html`. Relativní cesty k `/static/` se upravují pro standalone HTML přístup.

Komponenty šablon:
- `templates/base.html` — layout, navigation
- `templates/digest.html` — stránka digestu (sekce, tweet cards, honorable mentions)
- `templates/components/item_card.html` — karta jednotlivé položky
- `templates/components/feed_tabs.html` — navigace mezi digesty

### 9.2 epub (ebooklib)

`src/publishing/epub_generator.py` generuje epub soubor z `DigestOutput`:
- Kapitola 0: Introduction (intro text + meta statistiky)
- Jedna kapitola na sekci (položky s headline, summary, why_it_matters, links)
- Honourable Mentions kapitola

Epub se negeneruje automaticky — je dostupný na vyžádání přes HTTP endpointy:
- `GET /{digest_type}/latest/epub`
- `GET /{digest_type}/{number}/epub`

Soubory jsou pojmenovány `ketchup-{digest_type}-{number}.epub`.

---

## 10. Závislosti

```
# Core
fastapi>=0.110
uvicorn>=0.29
jinja2>=3.1
python-dotenv>=1.0
pydantic>=2.7
pydantic-settings>=2.2
pyyaml>=6.0

# Data fetching
httpx>=0.27              # async HTTP client
feedparser>=6.0          # RSS/Atom parsing

# LLM
openai>=1.30             # OpenAI SDK (gpt-4o-mini)

# Database
aiosqlite>=0.20          # async SQLite

# Publishing
ebooklib>=0.18           # epub generátor
```

Dev závislosti: `pytest>=8.0`, `pytest-asyncio>=0.23`, `pytest-httpx>=0.30`, `ruff>=0.4`, `respx>=0.21`

---

## 11. Error Handling & Resilience

| Scénář | Handling |
|---|---|
| Reddit API nedostupné | Log warning, skip Reddit, pokračovat s jinými zdroji |
| HN API nedostupné | Log warning, skip HN, pokračovat s jinými zdroji |
| RSS feed nedostupný | Log warning, skip daný feed |
| X API chyba | Log warning, skip X, pokračovat bez voices_from_x |
| Triage LLM chyba | Log warning, fallback na top-N podle score bez LLM filtrování |
| Synthesis LLM chyba | Retry 2× s exponential backoff; pokud stále selže, abort |
| LLM vrátí nevalidní JSON | Retry once; pokud stále nevalidní, abort s error logem |
| Všechny zdroje selžou | Abort pipeline pro daný digest, ostatní digesty pokračují |
| Méně než 5 položek po deduplikaci | Synth pokračuje s dostupnými položkami (augmentace z DB) |

---

## 12. Testing strategie

| Vrstva | Přístup |
|---|---|
| URL normalizer | Unit testy se známými páry URL |
| Fetchery | Integration testy s nahrátými API odpověďmi (fixtures) |
| Aggregator | Unit testy se syntetickými RawItem listy, edge cases pro dedup |
| Triage | Unit testy s mock LLM odpovědí, ověření fallback logiky |
| Synthesizer | Snapshot testy — uložit LLM output, ověřit schema compliance |
| HTML generator | Render se sample daty, vizuální kontrola |
| Plný pipeline | End-to-end test s mockovanými API |

---

## 13. Deployment

### MVP: Jeden EC2 instance

```
EC2 instance
├── ketchup/                    # adresář aplikace
│   ├── .env
│   └── ...
└── systemd service             # FastAPI web server
```

Systemd unit pro FastAPI (scheduler je lifespan task — ne cron):
```ini
[Unit]
Description=Ketchup web
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/path/to/ketchup
ExecStart=/path/to/venv/bin/uvicorn src.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

Scheduler (fetch + synth) běží jako `asyncio.create_task` uvnitř FastAPI lifespan — není potřeba cron. Pro manuální spuštění: `python scripts/run_pipeline.py --digest design`.

---

## 14. Budoucí roadmapa

### 14.1 Překlady (EN → CS)

Přeložit finální syntetizovaný výstup (intro, headlines, summaries, why_it_matters) do češtiny. Překlad probíhá **po syntéze** na již kurátorovaném JSON — nikoliv na raw zdrojích. Druhý LLM pass na digest; ukládat obě jazykové verze do DB. Výhodou je, že překladač nikdy nevidí zdroje — vidí jen výsledky, které prošly triage a syntézou.

### 14.2 Rozšířené epub souhrny

Aktuální epub reuses krátké HTML-page summaries. Plán: separátní LLM call generující delší prose na položku (400–1000 slov) specificky pro epub. Stále z existujících vstupních dat — žádné načítání plného textu článků. Výsledek se ukládá odděleně od HTML version.

### 14.3 Niche měsíční digesty

Další digesty s užší tematickou fokusací (např. "AI coding tools", "Design systems research") běžící na měsíčním plánu. Sdílejí codebase — jen nový `config.yaml` blok + `prompts/*.md` soubor. Schedule formát `monthly:<day_of_month>:<HH>:<MM>` je v configu definován; implementace parseru pro `monthly` je na roadmapě.

### 14.4 Sdílená codebase vs. fork

**Výchozí: sdílená codebase.** Multi-digest architektura byla navržena pro config-driven variaci. Fork zdvojuje náklady na maintenance bez přínosu.

**Fork je odůvodněný pouze pokud platí jedno nebo více z:**

1. **Fundamentálně odlišný výstupní formát** — ne HTML/epub, ale např. podcast audio. Jiný output pipeline vyžaduje jiné závislosti a pravděpodobně jiný build systém.
2. **Fundamentálně odlišná topologie pipeline** — real-time / streaming vs. weekly batch. Sdílený scheduler a lifespan task nejsou navrženy pro low-latency.
3. **Odlišný datový model vyžadující schema divergenci** — pokud nový usecase potřebuje jiné tabulky nebo breaking changes v `items`/`digests` schématu, které by rozbily stávající digesty.
4. **B2B klientská customizace** kde custom branding, auth nebo billing logika by znečistila core — v tomto případě je fork vhodný jako per-client deployment.

**Vše ostatní zůstává ve sdílené codebase:** niche měsíční digesty, různé jazyky, různé zdroje, různé prompty, různý styling. Forking kvůli těmto věcem je anti-pattern — config.yaml je právě pro to navržen.
