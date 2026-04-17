# Ketchup — Roadmapa vývoje

## Přehled fází

| Fáze | Název | Status | Cíl |
|---|---|---|---|
| 0 | Setup projektu | ✅ done | Fungující dev environment, multi-digest config |
| 1 | Data pipeline — fetchers | ✅ done | Reddit + HN + RSS + Medium + X |
| 2 | Agregace a deduplikace | ✅ done | URL normalizace, DB persistence |
| 3 | Triage vrstva | ✅ done | Levný LLM filtruje šum (1–5 skóre) |
| 4 | LLM syntéza | ✅ done | Strukturovaný JSON digest |
| 5 | Webová prezentace + epub | ✅ done | HTML stránka + epub download |
| 6 | Scheduler + deploy | ✅ done | Denní fetch + týdenní synth v lifespan tasku |
| 7 | Validace | 🟡 in progress | 4-týdenní osobní validace |
| 8 | Překlady EN → CS | 📋 planned | Druhý LLM pass nad synth JSON |
| 9 | Rozšířené epub summaries | 📋 planned | Separátní LLM pass pro delší prózu v epub |
| 10 | Niche měsíční digesty | 📋 planned | Další config bloky + prompty, shared codebase |

**Shipped:** Fáze 0–6 (MVP + scheduler + epub + X/Medium fetchers + triage)
**Next:** validace + plánované fáze 8–10

---

## ✅ Shipped fáze (MVP)

### Fáze 0: Setup projektu

Inicializovaný Python 3.12 projekt s pyproject.toml, SQLite via aiosqlite, pydantic-settings + pyyaml pro konfiguraci, multi-digest struktura v `config.yaml`.

### Fáze 1: Data pipeline — fetchers

Implementované fetchery:
- **Reddit** — veřejný JSON endpoint `/r/{sub}/top.json?t=week`
- **Hacker News** — Algolia search API s per-query `min_points` prahem
- **RSS** — `feedparser`, včetně Google News query feedů pro produktové announcements
- **Medium** — RSS-based, `max_items_per_feed` per feed, žádný scraping potlesků
- **X/Twitter** — handles + tematické searches s `min_faves` prahem

Společný `BaseFetcher` + `RawItem` dataclass. Async/await, httpx, respekt k User-Agent a timeout/retry.

### Fáze 2: Agregace a deduplikace

- `url_normalizer.py` — stripnutí tracking parametrů (utm_*, fbclid, gclid, ref, source...), lowercase scheme+host, seřazené query parametry
- `aggregator.py` — merge položek cross-source, zachování všech source záznamů, uložení nových položek do DB (`items` tabulka)
- Logování: `X fetched → Y unique → Z new`

### Fáze 3: Triage vrstva

`src/processing/triage.py` — každou položku ohodnotí levný model (gpt-4o-mini) 1–5 podle per-digest triage promptu (`prompts/triage_*.md`). Filtruje pod `triage_min_relevance`, fallback na top-N dle `triage_min_pass`. Typicky zredukuje input pro hlavní syntézu 3–5× → nižší token cost hlavního modelu.

### Fáze 4: LLM syntéza

`src/processing/synthesizer.py` + `src/llm_client.py` — volání OpenAI s `response_format=json_object`, Pydantic validace, retry logika na invalid JSON.

Per-digest prompt v `prompts/*.md`. Výstup: intro (max 60 slov), 3–4 tematické sekce s položkami, `voices_from_x` (kurátorované tweety), honorable mentions, meta (counts, model, breakdown by source).

### Fáze 5: Webová prezentace + epub

- **Jinja2 templates**: `base.html`, `digest.html`, `archive.html`, `components/item_card.html`
- **FastAPI endpointy**: `GET /` (latest), `GET /{digest_type}/{number}` (specific), `GET /archive` (s filtrováním podle feedu), `GET /{digest_type}/{number}/epub` (download)
- **Custom Jinja filtry**: `urlhost` (domain z URL), `nl2br` (newlines → `<br>`), `format_date_range` (Apr 9 – 16, 2026 / Mar 26 – Apr 2, 2026 / Dec 29, 2025 – Jan 5, 2026)
- **Voices from X** sekce: tweet card grid s author/handle/metrics/link
- **Epub generator** (`src/publishing/epub_generator.py`): ebooklib, intro kapitola + kapitola per sekce + honorable mentions kapitola

### Fáze 6: Scheduler + deploy

`src/scheduler.py`:
- `is_digest_due(digest_type)` — weekly synth dle `schedule: "weekly:sunday:20:00"` v config
- `is_fetch_due(digest_type)` — 24h interval od posledního úspěšného fetche, tracked v `fetch_runs` tabulce

Orchestrace v `src/main.py` (FastAPI lifespan) — background task cyklicky kontroluje oba podmínky a spouští příslušnou fázi pipeline. Decoupling fetch (denně) / synth (týdně) zajišťuje, že syntéza pracuje s teplým DB cache a méně závisí na týdenní flakiness externích API.

CLI: `python scripts/run_pipeline.py --digest design` pro manuální spuštění celé pipeline, `scripts/fetch_all.py` pro pouze fetch fázi.

---

## 🟡 Aktuální fáze

### Fáze 7: Validace (4 týdny)

#### Cíl
Ověřit, jestli digest skutečně používám a má hodnotu.

#### Metriky (viz PRD sekce 8)

| Týden | Přečetl celý? | Klikl ≥3 zdroje? | Přeposlal? | Manuální zásah? | Poznámky |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |

#### Iterace během validace

- **Prompt tuning:** Ladit synth i triage prompty podle kvality výstupu
- **Zdroje:** Přidávat/odebírat subreddity, RSS feedy, X handles, HN queries podle relevance
- **Thresholdy:** Dolaďovat `min_score` / `min_points` / `min_faves` / `triage_min_relevance` podle počtu false positives

#### Rozhodnutí po 4 týdnech

| Výsledek | Další krok |
|---|---|
| Používám to každý týden, klikám, přeposílám | → Pokračovat na Fázi 8 (překlady) nebo Fázi 10 (niche digesty) |
| Čtu, ale neklikám / nepřeposílám | → Iterovat formát a zdroje, další 4 týdny |
| Nečtu, ignoruju | → Zkusit jinou niche NEBO zahodit projekt |

---

## 📋 Plánované fáze (post-validace)

Pořadí není fixní — rozhoduje se podle výsledků validace.

### Fáze 8: Překlady EN → CS

#### Cíl
Bilingvální dostupnost digestu. Čtenář volí jazyk, původní EN verze zůstává.

#### Scope
- **Input:** již syntetizovaný finální JSON (intro, headlines, summaries, why_it_matters, honorable mentions headlines, voices_from_x kontext pokud bude přidán)
- **NEPŘEKLÁDAT** zdrojové položky — zbytečné token volume, triage/synth pracuje s EN zdroji
- **Output:** druhá jazyková verze JSON uložená do DB

#### Úkoly
1. Rozšířit `digests` tabulku o sloupec `language` (nebo nová tabulka `digest_translations`)
2. Implementovat `src/processing/translator.py` — druhý LLM pass s dedikovaným prompt souborem `prompts/translate_cs.md`
3. Endpoint: `GET /{digest_type}/{number}/cs` a `/{digest_type}/{number}/epub?lang=cs`
4. Template adaptace — jazyková verze jen nahrazuje textové pole, struktura stejná
5. Přidat language switcher na digest page

#### Definition of Done
- EN digest je automaticky přeložen po úspěšné syntéze
- Česká verze je dostupná na per-digest URL
- Epub generator respektuje jazykový parametr
- Český výstup čte přirozeně (ne kostrbatý strojový překlad)

#### Kontext pro AI
```
Translation prompt: systémový prompt instruuje LLM zachovat JSON strukturu,
přeložit pouze textová pole (intro, headlines, summaries, why_it_matters),
NEPŘEKLÁDAT URL, tagy, source names, handles.
Model: gpt-4o-mini postačí (překlad strukturovaných krátkých textů).
```

---

### Fáze 9: Rozšířené epub summaries

#### Cíl
Epub verze digestu nabídne delší, čtivější prózu — ideální pro Kindle/offline čtení.

#### Scope
- **Samostatný LLM pass** specificky pro epub output
- **Input:** stejná data co má hlavní synth (raw items po triage) + hlavní synth výstup (kontext výběru)
- **ŽÁDNÝ full-article fetch** — pracuje s existujícím titulkem, snippetem, zdrojovým kontextem
- **Output:** per-item dlouhá summary (400–1000 slov), nahrazuje krátkou summary v epub rendering
- **HTML page zůstává stručná** — dlouhé texty jen v epub

#### Úkoly
1. Přidat sloupec `extended_content` do digest JSON schema (nebo samostatná tabulka)
2. Implementovat `src/processing/epub_extender.py` — druhý LLM pass per item
3. Prompt soubor `prompts/epub_extended.md` — instrukce pro delší prózu, ne přehánět výmyslem, explicitní zákaz halucinace faktů
4. `epub_generator.py` — preferovat `extended_content` pokud existuje, jinak fallback na krátkou summary
5. Opt-in per digest v `config.yaml` (`epub.extended: true`)

#### Definition of Done
- Epub verze obsahuje prózu 400–1000 slov per item
- Texty neobsahují fabrikované fakta (všechno odvozené z input dat)
- Generování epub nezdržuje publikaci HTML verze (běží async/on-demand)

#### Kontext pro AI
```
Prompt design je klíčový — LLM má tendenci halucinovat detaily v delší próze.
Explicitní pravidla: "pokud zdroj neuvádí X, nepsát X", "nevymýšlet citace", 
"nepřidávat čísla nebo dates nezmíněné v input dat".
Zvážit gpt-4o nebo Claude pro vyšší kvalitu dlouhé prózy (vs gpt-4o-mini).
```

---

### Fáze 10: Niche měsíční digesty

#### Cíl
Rozšířit katalog digestů o úzce vymezená témata s měsíční frekvencí.

#### Kandidáti
- **AI coding tools** — Copilot/Cursor/Claude Code ecosystem, agent frameworks, IDE integrations
- **Design systems research** — hloubkové case studies, tokens, component API design
- **Indie hacking / bootstrapping** — founder stories, monetization, micro-SaaS
- **Longevity / health tech** — studies, supplements, monitoring devices

#### Proč měsíčně?
Týden je příliš krátký pro úzce vymezené téma s omezeným news flow. Měsíc umožňuje kumulaci dostatečného signálu a LLM může lépe identifikovat trendy.

#### Úkoly (per digest)
1. Vytvořit `prompts/{niche}.md` — systémový prompt pro niche
2. Vytvořit `prompts/triage_{niche}.md` — triage prompt s niche-specific relevance kritérii
3. Přidat config blok v `config.yaml` se zdroji + `schedule: "monthly:..."` (ověřit že scheduler podporuje `monthly:` formát, jinak přidat)
4. Otestovat fetch → triage → synth end-to-end
5. Vyladit thresholdy a zdroje podle prvních 2–3 měsíčních vydání

#### Shared codebase vs fork
Všechny niche digesty **zůstávají ve shared codebase** — jde o čistě config-driven variaci (nové sources/prompts/schedule/styling). Viz TECH_SPEC sekce 14 pro kritéria forkování (fork jen při fundamentálně jiném output formátu, pipeline topologii, data modelu nebo B2B customizaci).

#### Definition of Done
- Niche digest má funkční fetch + triage + synth
- Webová prezentace podporuje filtrování podle digest_type (již implementováno)
- Archiv dává přehled všech digestů cross-niche

---

## Backlog (nezařazené)

Položky bez přiřazené fáze, zvážit po validaci:

- Email delivery (Resend / SendGrid) — pokud web + RSS nestačí jako distribuční kanál
- OG image proxy / generované vizuály per kategorie
- Denní "flash" verze (3 položky)
- Analytics (Plausible / Umami)
- JSON API endpoint pro integraci do jiných nástrojů
- B2B white-label widget
- Uživatelské účty + personalizace
- X/Twitter rozšíření: replies, threads, quoted tweets

---

## Cheatsheet pro Claude Code

Každý task dávej Claude Code s tímto kontextem:

```
Kontext projektu:
- Přečti si PRD.md (produkt), TECH_SPEC.md (architektura) a ROADMAP.md (plán)
- Aktuální fáze: [ČÍSLO A NÁZEV]
- Konkrétní úkol: [POPIS]

Pravidla:
- Python 3.12+, async/await, type hints všude
- Pydantic pro data modely, validaci
- httpx místo requests (async)
- Logování přes logging modul (ne print)
- Testy: pytest + pytest-asyncio
- Respektuj adresářovou strukturu z TECH_SPEC.md
- Commit message: "feat(fetchers): implement X fetcher" (conventional commits)
```
