# Zprávy pro mě — Roadmapa vývoje

## Přehled fází

| Fáze | Název | Odhad času | Cíl |
|---|---|---|---|
| 0 | Setup projektu | 2–3h | Fungující dev environment, kostra projektu, multi-digest config |
| 1 | Data pipeline | 4–6h | Stahování dat z Reddit + HN + RSS |
| 2 | Agregace a deduplikace | 2–3h | Čistá data bez duplicit |
| 3 | LLM syntéza | 3–5h | Strukturovaný JSON digest |
| 4 | Webová prezentace | 3–5h | Fungující HTML stránka s digestem |
| 5 | Telegram notifikace | 1–2h | Bot odesílá zprávu při publikaci |
| 6 | Automatizace a deploy | 3–4h | Orchestrátor + cron + systemd na EC2 |
| 7 | Validace | 4 týdny | Používám to? Funguje to? |

**Celkový odhad vývoje: 18–28 hodin** (rozloženo do 2–3 víkendů)

---

## Fáze 0: Setup projektu

### Cíl
Připravený vývojový environment, inicializovaný repozitář, funkční kostra.

### Úkoly

1. Vytvořit GitHub repozitář `zpravy-pro-me`
2. Inicializovat Python projekt (pyproject.toml, virtual env)
3. Vytvořit adresářovou strukturu dle TECH_SPEC.md
4. Nainstalovat core dependencies (+ `pyyaml` pro config)
5. Vytvořit `.env.example` se všemi konfiguračními proměnnými (secrets only)
6. Vytvořit `config.yaml` s multi-digest strukturou (MVP: jen `ux-tech` aktivní)
7. Vytvořit `src/config.py` — načítání `.env` přes pydantic-settings + parsování `config.yaml`
8. Inicializovat SQLite databázi se schématem (včetně `digest_type` sloupce v `digests` tabulce)
9. Vytvořit `prompts/ux-tech.md` — výchozí prompt pro tech digest
10. Otestovat: `python -c "from src.config import settings; print(settings)"` funguje

### Definition of Done
- `git clone` + `pip install` + `.env` = funkční projekt
- SQLite databáze se vytvoří automaticky při prvním spuštění
- Config se načte z `.env` + `config.yaml` bez chyby
- `config.yaml` obsahuje multi-digest strukturu, ale jen `ux-tech` je aktivní

### Kontext pro AI

```
Použij TECH_SPEC.md sekce 2 (Project Structure), 3 (Data Model), 7 (Configuration).
Python 3.12+, pyproject.toml (ne setup.py), pydantic-settings pro .env, pyyaml pro config.yaml.
SQLite schema vytvoř jako migration script v src/db/.
Config.yaml definuje seznam digestů — viz TECH_SPEC.md sekce 7.2.
Pipeline přijímá digest_id jako parametr — všechny komponenty (fetcher, aggregator, synthesizer, publisher) pracují v kontextu jednoho digestu.
```

---

## Fáze 1: Data pipeline — Fetchers

### Cíl
Funkční fetchery pro Reddit, HN a RSS. Každý vrací seznam `RawItem` objektů.

### Úkoly

1. Implementovat `BaseFetcher` abstraktní třídu a `RawItem` dataclass
2. Implementovat `RedditFetcher`
   - Endpoint: `GET /r/{subreddit}/top.json?t=week&limit=50`
   - Parsovat `data.children[].data` → `RawItem`
   - Respektovat User-Agent header
   - Timeout 10s, retry 1×
3. Implementovat `HackerNewsFetcher`
   - Endpoint: Algolia HN Search API
   - Filtr: `created_at_i > {week_ago_timestamp}`, seřadit dle points
   - Mapovat `hits[]` → `RawItem`
4. Implementovat `RSSFetcher`
   - Použít `feedparser`
   - Parsovat `feed.entries[]` → `RawItem`
   - Score a comment_count = None
5. Napsat testy pro každý fetcher (mocked responses)
6. CLI skript pro ruční spuštění: `python scripts/test_fetch.py --source reddit`

### Definition of Done
- Každý fetcher vrátí list `RawItem` z reálných API
- Testy prochází s mockovanými daty
- Logování: kolik položek staženo z každého zdroje

### Kontext pro AI

```
Použij TECH_SPEC.md sekce 5.1–5.4.
httpx pro async HTTP, feedparser pro RSS.
Vždy async/await. Respektuj rate limity.
Reddit vrací JSON přímo z .json endpointu — nepotřebuješ PRAW knihovnu.
HN Algolia API: https://hn.algolia.com/api — prostuduj dokumentaci.
```

---

## Fáze 2: Agregace a deduplikace

### Cíl
Sloučit výstupy ze všech fetcherů, odstranit duplicity, uložit do DB.

### Úkoly

1. Implementovat `url_normalizer.py`
   - Stripnout tracking parametry (utm_*, fbclid, gclid, ref, source...)
   - Lowercase scheme + host
   - Odstranit trailing slash
   - Seřadit query parametry
   - Unit testy s edge cases (YouTube, GitHub, Medium, Twitter short URLs)
2. Implementovat `aggregator.py`
   - Přijmout list `RawItem` ze všech fetcherů
   - Normalizovat URL u každé položky
   - Deduplikovat na základě `normalized_url`
   - Při shodě: sloučit metadata (kombinovat score z obou zdrojů, zachovat oba source záznamy)
   - Uložit nové (unseen) položky do DB
   - Vrátit deduplikovaný list seřazený dle combined score
3. Testy pro deduplikaci: stejný článek z HN a Redditu → 1 item se dvěma zdroji

### Definition of Done
- URL normalizace spolehlivě funguje na 20+ testovacích URL
- Stejný článek z různých zdrojů se sloučí do jednoho itemu
- Nové položky se uloží do DB, opakované se přeskočí
- Logování: X fetched → Y unique → Z new

### Kontext pro AI

```
Použij TECH_SPEC.md sekce 5.5 (URL Normalization) a 3 (Data Model).
urllib.parse pro URL parsing. Nepoužívej regex na URL.
Tracking parametry k odstranění: utm_source, utm_medium, utm_campaign,
utm_term, utm_content, ref, source, fbclid, gclid, mc_cid, mc_eid.
Edge case: Reddit self-posts mají URL = reddit discussion URL, ne external link.
```

---

## Fáze 3: LLM syntéza

### Cíl
LLM dostane agregovaná data a vygeneruje strukturovaný JSON digest.

### Úkoly

1. Vytvořit prompt template v `prompts/ux-tech.md` (per-digest prompt soubor)
   - Systémový prompt: role, kritéria výběru, výstupní schéma, jazyk
   - User prompt: serializované RawItems jako JSON
2. Implementovat `synthesizer.py`
   - Serializovat items do JSON stringu (title, url, score, comment_count, snippet, source)
   - Volání OpenAI API (gpt-4o-mini) s `response_format=json_object`
   - Parsovat odpověď, validovat proti JSON schématu (pydantic model)
   - Retry logika: pokud JSON invalid, retry 1× s přísnějším promptem
3. Vytvořit Pydantic modely pro Digest JSON (viz TECH_SPEC sekce 4)
4. Uložit výsledný digest do DB (digests tabulka)
5. CLI skript: `python scripts/test_synthesis.py` — načte poslední fetch z DB, spustí syntézu, uloží

### Definition of Done
- LLM vrátí validní JSON matchující schéma
- Digest obsahuje 5–12 položek se všemi požadovanými poli
- Intro, sekce, honorable mentions jsou přítomné
- Token usage se loguje a ukládá do DB
- Celý proces (fetch z DB → LLM → uložení) trvá < 60s

### Kontext pro AI

```
Použij TECH_SPEC.md sekce 4 (JSON Schema), 5.6 (LLM Synthesis), 6 (Prompt Strategy).
OpenAI SDK >= 1.30. response_format={"type": "json_object"}.
temperature=0.3.
Pydantic modely: DigestOutput, DigestSection, DigestItem, DigestSource, HonorableMention, DigestMeta.
Prompt musí explicitně obsahovat JSON schéma jako příklad.
Prompt se načítá z per-digest souboru (digest_config.llm.system_prompt_file).
Jazyk výstupu závisí na digest configu (ux-tech = EN, ceske-zpravy = CS).
```

---

## Fáze 4: Webová prezentace

### Cíl
HTML stránka zobrazující digest s plným formátem dle PRD.

### Úkoly

1. Vytvořit `templates/base.html` — layout, CSS, meta tags
2. Vytvořit `templates/digest.html` — zobrazení jednoho digestu
   - Číslo a datum digestu
   - Intro blok
   - Sekce s položkami (dle formátu v PRD sekce 5–6)
   - Každá položka: headline, source badges, engagement, čas, shrnutí, why this matters, tagy, difficulty, zdroje, share
   - Honorable mentions
   - Meta blok (počet zdrojů, model)
3. Vytvořit `templates/archive.html` — seznam všech digestů
4. Vytvořit `static/style.css`
   - Minimalistický, čitelný design
   - Responzivní (mobile-first)
   - Source badges: barevné odlišení (HN = oranžová, Reddit = modrá, RSS = šedá)
   - Difficulty badges: vizuálně odlišené
5. Vytvořit `static/share.js`
   - Web Share API (navigator.share) s fallbackem na clipboard copy
   - Každý item má anchor (#item-1, #item-2...) jako permalink
6. Implementovat FastAPI endpointy
   - `GET /` → render latest digest
   - `GET /digest/{number}` → render specific digest
   - `GET /archive` → render archive listing
   - `GET /api/digest/latest` → JSON response
7. Implementovat `html_generator.py` — načte digest z DB, renderuje template, uloží i jako statický HTML (fallback pro GitHub Pages deploy)

### Definition of Done
- Stránka zobrazuje digest ve finálním formátu
- Responzivní na mobilu i desktopu
- Share tlačítka fungují
- Archiv zobrazuje seznam digestů s daty
- Stránka funguje i jako statický HTML (bez FastAPI)

### Kontext pro AI

```
Použij PRD.md sekce 5–6 (formát položky a digestu).
Jinja2 pro templating. FastAPI mount /static pro CSS/JS.
CSS: system font stack, CSS variables pro barvy, max-width 720px, 
mobile-first. Žádný framework (ani Tailwind).
Share.js: navigator.share() → fallback navigator.clipboard.writeText().
Každý item má id="item-{position}" pro anchory.
Source badge barvy: HN #ff6600, Reddit #0079d3, RSS #666666.
```

---

## Fáze 5: Telegram notifikace

### Cíl
Bot odešle zprávu do Telegram kanálu při publikaci nového digestu.

### Úkoly

1. Vytvořit Telegram bota (@BotFather), získat token
2. Vytvořit Telegram kanál, přidat bota jako admina
3. Implementovat `telegram.py`
   - Odeslat zprávu s intro digestu
   - Přidat seznam headlines (zkrácený pokud > 4096 znaků)
   - Přidat odkaz na web
   - Formátování: HTML mode (bold, italic, links)
4. Integrovat do pipeline: po publikaci HTML → odeslat Telegram
5. Error handling: pokud Telegram selže, logovat, nepřerušovat pipeline

### Definition of Done
- Telegram zpráva se odešle automaticky po vygenerování digestu
- Zpráva obsahuje intro + headlines + link na web
- Selhání Telegramu nepřeruší zbytek pipeline

### Kontext pro AI

```
python-telegram-bot >= 21. Async API.
HTML parse mode. Max 4096 znaků per zpráva — split pokud potřeba.
Bot token a channel ID z .env.
```

---

## Fáze 6: Automatizace a deploy

### Cíl
Pipeline orchestrátor běží automaticky, spouští digesty podle jejich schedule. Web dostupný 24/7.

### Úkoly

1. Vytvořit `scripts/run_pipeline.py` — orchestrátor pro multi-digest pipeline
   - Načte `config.yaml`, zkontroluje které digesty mají dnes schedule
   - Pro každý due digest: fetch sources → aggregate → synthesize → publish HTML → notify Telegram
   - CLI override: `--digest ux-tech` spustí konkrétní digest bez ohledu na schedule
   - Logování do souboru (logs/pipeline.log), per-digest prefixované
   - Exit code 0 = success, 1 = partial failure, 2 = total failure
2. Deploy na EC2
   - Clone repo, setup venv, install deps
   - Vytvořit `.env` s reálnými credentials
   - Cron: `0 * * * *` (hourly — orchestrátor sám rozhodne co je due)
   - Systemd service pro FastAPI (uvicorn)
3. Nastavit Nginx reverse proxy (pokud ještě není) → port 8000
4. DNS / subdomain (volitelné): `zpravy.tvojadomena.cz`
5. Otestovat end-to-end: ruční spuštění `--digest ux-tech` → web → Telegram

### Definition of Done
- Orchestrátor spustí `ux-tech` digest v neděli večer
- CLI `--digest` override funguje pro manuální spuštění
- Web je dostupný na veřejné URL
- Při selhání pipeline přijde Telegram alert
- Logy jsou čitelné a rotované

### Kontext pro AI

```
EC2 instance s Ubuntu. Existující Ant Media Server — nekonflikovat s porty.
Cron: hourly, orchestrátor kontroluje schedule z config.yaml (časy v CET).
Nginx: proxy_pass na localhost:8000.
systemd: Restart=always, After=network.target.
run_pipeline.py: argparse s --digest optional param. Bez parametru = spustí co je due.
```

---

## Fáze 7: Validace (4 týdny)

### Cíl
Ověřit, jestli digest skutečně používám a má hodnotu.

### Metriky (viz PRD sekce 8)

| Týden | Přečetl celý? | Klikl ≥3 zdroje? | Přeposlal? | Manuální zásah? | Poznámky |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |

### Iterace během validace

- **Prompt tuning:** Upravovat syntézní prompt na základě kvality výstupu
- **Zdroje:** Přidat/odebrat subreddity a RSS feedy podle relevance
- **Formát:** Upravit délku shrnutí, počet položek, seskupení

### Rozhodnutí po 4 týdnech

| Výsledek | Další krok |
|---|---|
| Používám to každý týden, klikám, přeposílám | → Aktivovat `ceske-zpravy` digest, pokračovat do B2B přípravy (směr B) |
| Čtu, ale neklikám / nepřeposílám | → Iterovat formát a zdroje, další 4 týdny |
| Nečtu, ignoruju | → Zkusit jinou niche NEBO zahodit projekt |

---

## Fáze 8: Další digesty (post-MVP)

### Cíl
Aktivovat `ceske-zpravy` a `eu-legislativa` digesty. Architektura je připravená — jde jen o config + prompt.

### Úkoly

1. **`ceske-zpravy`** (odhad: 2–3h)
   - Vytvořit `prompts/ceske-zpravy.md` — definovat reader personu, beat témata (ekonomika, tech, EU politika), explicitní exclusion rules
   - Aktivovat config blok v `config.yaml` (iROZHLAS + ČT24 RSS feedy)
   - Otestovat relevance filtering — ověřit že prompt ořeže ~70 % irelevantního obsahu
   - Vyladit formátování pro český výstup

2. **`eu-legislativa`** (odhad: 2–3h)
   - Identifikovat RSS zdroje pro EU legislativu (EUR-Lex, EP News, apod.)
   - Vytvořit `prompts/eu-legislativa.md` — měsíční perioda, pouze legislativní/regulatorní položky s tech dopadem
   - Aktivovat config blok v `config.yaml`

### Poznámka
Tyto digesty přidávají komplexitu: dva extra prompty k ladění, bilingvální výstup, a zpravodajský relevance filtering je fundamentálně těžší než u tech digestu (žádný engagement signál). Proto je důležité validovat `ux-tech` nejdřív.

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
- Commit message: "feat(fetchers): implement Reddit fetcher" (conventional commits)
```
