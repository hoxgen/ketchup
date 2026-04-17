# Ketchup — Product Requirements Document

## Metadata

| | |
|---|---|
| **Název projektu** | Ketchup |
| **Typ** | Osobní MVP → budoucí B2B produkt |
| **Autor** | Lukáš |
| **Verze** | 0.2 — MVP shipped, next phase planning |
| **Poslední aktualizace** | 2026-04-17 |

---

## 1. Vize produktu

AI-generované digesty nejdůležitějších zpráv a diskuzí z komunitních i zpravodajských zdrojů (Hacker News, Reddit, RSS, Medium, X/Twitter), přizpůsobené konkrétním profesním niche. Modulární architektura: každý digest má vlastní zdroje, frekvenci, jazyk a LLM prompt. Přidání nového digestu = config blok + prompt soubor, zero code changes.

Cíl: nahradit manuální procházení 10+ zdrojů strukturovanými přehledy.

### Proč to stavím

1. Osobní potřeba — trávím příliš času skenováním zdrojů bez systému
2. Validace konceptu — ověřit si na sobě, jestli AI digest funguje jako produkt
3. Skill building — vibe coding, AI pipeline, end-to-end side project
4. Základ pro B2B — pokud funguje osobně, škálovat jako white-label modul pro vydavatele

---

## 2. Cílový uživatel (MVP)

Já. Jeden uživatel, žádná registrace, žádná personalizace. Úspěch = čtu to každý týden a klikám na zdroje.

### Persona pro budoucí rozšíření

Tech profesionál (designér, vývojář, PM), který:
- Sleduje 5–15 komunitních zdrojů
- Nemá čas je procházet denně
- Chce vědět "co je důležité tento týden" za 5 minut
- Preferuje strukturovaný přehled nad nekonečným scrollováním

---

## 3. MVP Scope

### 3.1 Co je IN (MVP — shipped)

- Multi-digest config architektura (aktivní digest `design` — "UX & AI Weekly")
- Automatický sběr dat z Reddit, Hacker News (Algolia search), RSS feedů, Medium, X/Twitter
- Scheduler: denní fetch (24h interval) + týdenní syntéza (neděle 20:00) — decoupling zajišťuje, že syntéza pracuje s teplým DB cache
- Triage vrstva: levný LLM (gpt-4o-mini) ohodnotí každou položku 1–5 podle relevance, filtruje šum před hlavní syntézou
- Hlavní LLM syntéza do strukturovaného JSON (5–12 položek + sekce + honorable mentions + voices_from_x)
- Per-digest LLM prompt soubory (`prompts/*.md`, `prompts/triage_*.md`) — iterovatelné nezávisle na kódu
- Webová stránka s digestem (server-side rendered HTML přes Jinja2, veřejně přístupná)
- Epub download per digest (ebooklib) — každá sekce = kapitola
- Archiv předchozích digestů na webu s filtrováním podle feedu

### 3.2 Co je OUT (MVP)

- Uživatelské účty, registrace, přihlašování
- Personalizace témat nebo zdrojů přes UI
- Email delivery (SMTP overhead)
- Push/chat notifikace (žádný Telegram/Slack/email — RSS a web jsou primární distribuce)
- Obrázky u jednotlivých položek (právní riziko, technický overhead)
- Komentáře, reakce, social features
- Mobilní aplikace
- A/B testování, analytics beyond basic page views
- Překlady digestů do jiných jazyků
- Aktivní provoz více digestů najednou

---

## 4. Funkční požadavky

### 4.1 Data pipeline

| ID | Požadavek | Priorita | Status |
|---|---|---|---|
| DP-01 | Systém stáhne posty z každého definovaného subredditu (top/week) | Must | ✅ |
| DP-02 | Systém stáhne top příspěvky z HN za poslední týden přes Algolia API, s per-query `min_points` prahem | Must | ✅ |
| DP-03 | Systém stáhne nové položky z definovaných RSS feedů (včetně Google News query feedů) | Must | ✅ |
| DP-04 | Systém stáhne položky z Medium feedů (RSS-based, bez scrapingu potlesků) | Should | ✅ |
| DP-05 | Systém stáhne tweety z X/Twitter — definované handles + tematické searches | Should | ✅ |
| DP-06 | Systém deduplikuje položky cross-source (URL normalizace) | Must | ✅ |
| DP-07 | Systém uloží metadata každé položky (URL, titulek, skóre, zdroj, čas) | Must | ✅ |
| DP-08 | Fetch běží automaticky 1× denně (scheduler v lifespan tasku) | Must | ✅ |
| DP-09 | Syntéza běží automaticky 1× týdně podle konfigurovaného schedule | Must | ✅ |

### 4.2 LLM zpracování

| ID | Požadavek | Priorita | Status |
|---|---|---|---|
| LT-01 | Triage LLM (gpt-4o-mini) ohodnotí každou položku 1–5 podle relevance per-digest promptu | Must | ✅ |
| LT-02 | Triage filtruje položky pod `triage_min_relevance`, fallback na top-N když projde méně než `triage_min_pass` | Must | ✅ |
| LS-01 | Hlavní LLM vybere 5–12 nejrelevantnějších položek z triage-passed setu | Must | ✅ |
| LS-02 | Pro každou položku LLM vygeneruje: headline (max 150 znaků), shrnutí (300–1000 znaků), "why this matters" (max 200 znaků), tagy, difficulty | Must | ✅ |
| LS-03 | LLM vygeneruje intro blok pro celý digest (max 60 slov, active voice, bez fluff) | Must | ✅ |
| LS-04 | LLM seskupí položky do 3–4 tematických sekcí | Should | ✅ |
| LS-05 | LLM vygeneruje "honorable mentions" (3–5 jednořádkových odkazů) | Should | ✅ |
| LS-06 | LLM vygeneruje `voices_from_x` sekci (kurátorované tweety) | Should | ✅ |
| LS-07 | Výstup LLM je strukturovaný JSON (ne volný text) | Must | ✅ |
| LS-08 | Každá položka obsahuje odkaz na originální zdroj(e) | Must | ✅ |

### 4.3 Webová prezentace

| ID | Požadavek | Priorita | Status |
|---|---|---|---|
| WP-01 | Hlavní stránka zobrazuje nejnovější digest | Must | ✅ |
| WP-02 | Archiv s odkazy na předchozí digesty + filtr podle feedu | Must | ✅ |
| WP-03 | Každý item zobrazuje: headline, source badge, engagement signál, relativní čas, shrnutí, "why this matters", tagy, difficulty, odkazy na zdroje | Must | ✅ |
| WP-04 | Každý item má stabilní anchor/permalink | Must | ✅ |
| WP-05 | Responzivní design (mobil + desktop) | Must | ✅ |
| WP-06 | Stránka je server-rendered HTML (žádný JS framework na klientovi) | Must | ✅ |
| WP-07 | Žádné obrázky u jednotlivých položek | Must | ✅ |
| WP-08 | Sekce "Voices from X" — grid kartiček s tweety kurátorovaných LLM | Should | ✅ |
| WP-09 | Download tlačítko pro epub verzi digestu | Should | ✅ |
| WP-10 | Formátování datumu období: `Apr 9 – 16, 2026` (stejný měsíc), `Mar 26 – Apr 2, 2026` (přes měsíc), `Dec 29, 2025 – Jan 5, 2026` (přes rok) | Should | ✅ |

### 4.4 Publikace a distribuce

| ID | Požadavek | Priorita | Status |
|---|---|---|---|
| PD-01 | HTML digest dostupný na veřejné URL bezprostředně po syntéze | Must | ✅ |
| PD-02 | Epub verze generovaná na vyžádání, stahovatelná z digest page | Should | ✅ |
| PD-03 | Žádný push/email kanál — distribuce přes web + RSS-feed-style archiv | Must | ✅ |

---

## 5. Formát jedné digest položky

```
┌─────────────────────────────────────────────┐
│ [Headline — max 150 znaků]                  │
│                                             │
│ 🔶 HN · 247 pts · 89 comments · 3 dny      │
│ 🔵 Reddit r/UXDesign · 156 upvotes · 2 dny │
│                                             │
│ [Shrnutí — 300–1000 znaků]                  │
│                                             │
│ 💡 Why this matters: [max 200 znaků]        │
│                                             │
│ 🏷️ #ux #design-systems #figma              │
│ 📊 Quick read                               │
│                                             │
│ 🔗 Zdroje: [link1] [link2]                  │
└─────────────────────────────────────────────┘
```

---

## 6. Formát celého digestu

```
┌─────────────────────────────────────────────┐
│ UX & AI Weekly                              │
│ Apr 9 – 16, 2026                            │
│                                             │
│ [Intro — max 60 slov, active voice,         │
│  core insights, bold direct tone]           │
│                                             │
│ ── Sekce: AI Design Tools ──────────────── │
│ [Item 1]                                    │
│ [Item 2]                                    │
│ [Item 3]                                    │
│                                             │
│ ── Sekce: Design Systems ──────────────── │
│ [Item 4]                                    │
│ [Item 5]                                    │
│                                             │
│ ── Voices from X ────────────────────────── │
│ [Tweet card 1] [Tweet card 2]               │
│ [Tweet card 3] [Tweet card 4]               │
│                                             │
│ ── Honorable Mentions ───────────────────── │
│ • [Headline + link + domain badge]          │
│ • [Headline + link + domain badge]          │
│                                             │
│ ── Meta ─────────────────────────────────── │
│ X položek fetchnuto · Y vybráno             │
│ Generováno pomocí [model]                   │
│ [Download epub]                             │
└─────────────────────────────────────────────┘
```

---

## 7. Plánované digesty

### 7.1 `design` — UX & AI Weekly (MVP, aktivní)

**Frekvence:** týdně (neděle 20:00)
**Jazyk:** EN
**Status:** ✅ shipped

| Zdroj | Typ | Popis |
|---|---|---|
| Reddit (6 subreddits) | Reddit JSON | r/userexperience, r/UXDesign, r/DesignSystems, r/MachineLearning, r/prototyping, r/paperdesign |
| Hacker News | Algolia search | Per-query `min_points` (20 pro generic queries, 3 pro niche) |
| RSS (20+ feedů) | feedparser | NNGroup, A List Apart, Smashing Mag, CSS-Tricks, Simon Willison, Codrops, Sidebar, UX Collective, HeyDesigner, ad. + Google News query feedy |
| Medium | RSS-based | UX Collective (editorial curated feed) |
| X/Twitter | API/scraper | 18 handles (designers, product people, companies) + 10 tematických searches |

**Relevance strategy:** Komunita preselektuje přes upvotes/points → triage LLM odfiltruje šum (1–5 skóre) → hlavní LLM vybere top 5–12.

### 7.2 Budoucí niche digesty (plánované)

Každý = nový config blok + nový prompt soubor. Žádné code changes. Doporučená frekvence: **měsíčně** (týden je příliš krátký pro úzce vymezené téma s omezeným news flow).

Kandidáti:
- **AI coding tools** — Copilot/Cursor/Claude Code ecosystem, agent frameworks
- **Design systems research** — hloubkové case studies, tokens, component APIs
- **Indie hacking / bootstrapping** — stories, tools, monetization tactics
- **Longevity / health tech** — studies, supplements, monitoring tools

Viz TECH_SPEC sekce 14 — doporučení **shared codebase** pro všechny niche digesty (fork jen při fundamentálně odlišném output formátu, pipeline topologii, datovém modelu nebo B2B customizaci).

---

## 8. Metriky úspěchu (po 4 týdnech od aktivace)

| Metrika | Cíl | Jak měřit |
|---|---|---|
| Přečtu celý digest | 4/4 týdnů | Osobní log |
| Kliknu na ≥3 zdroje | 3/4 týdnů | Osobní log (nebo UTM parametry) |
| Přepošlu ≥1 položku někomu | 2/4 týdnů | Osobní log |
| Digest je připravený do neděle 20:00 | 4/4 týdnů | Automaticky (scheduler log) |
| Čas na manuální zásah | <15 min/týden | Osobní log |
| Triage odfiltruje >50 % fetchnutých položek před hlavní LLM | trvale | Meta pole `items_fetched` vs `items_selected` |

---

## 9. Budoucí rozšíření (post-MVP roadmap)

Zásobník funkcí po validaci MVP. Priorita v ROADMAP.md.

### 9.1 Krátkodobé (nejbližší fáze)

1. **Překlady EN → CS** — přeložit syntetizovaný finální výstup (intro, headlines, summaries, why_it_matters) do češtiny jako druhý LLM pass nad již kurátorovaným JSON. **Nepřekládat zdrojové položky** — zbytečné volume. Dvě jazykové verze digestu dostupné per URL (např. `/design/42` a `/design/42/cs`).
2. **Rozšířené epub summaries** — samostatný LLM pass, který generuje delší prózu per item (400–1000 slov) specificky pro epub. Input = stejná data co má hlavní syntéza, jen jiný prompt. **Žádný full-article fetch** — pracuje s existujícím kontextem.
3. **Niche měsíční digesty** — aktivace dalších digestů podle sekce 7.2. Shared codebase.

### 9.2 Střednědobé

4. **Email delivery** — Resend nebo SendGrid, subscriber list (pokud RSS/web nestačí)
5. **Obrázky** — OG image proxy nebo generované vizuály per kategorie
6. **Denní "flash" verze** — kratší, 3 položky
7. **Analytics** — Plausible nebo Umami (privacy-first)
8. **API** — digest jako JSON endpoint pro integraci do jiných nástrojů

### 9.3 Dlouhodobé (B2B)

9. **B2B white-label** — embeddable widget pro vydavatele
10. **Uživatelské účty** — personalizace zdrojů a témat
11. **X/Twitter integrace rozšíření** — pokud bude potřeba replies/threads

---

## 10. Technická rozhodnutí

| Rozhodnutí | Důvod |
|---|---|
| Python 3.12 + FastAPI | Nejlepší ekosystém pro RSS, LLM, API klienty |
| Server-rendered HTML (Jinja2) | Žádná interaktivita nevyžaduje JS framework |
| SQLite (aiosqlite) | Dostatečné pro jednoho uživatele, zero config, async |
| GPT-4o-mini jako výchozí LLM | Nejlepší poměr cena/kvalita, snadný swap |
| Triage před hlavní syntézou | Levný model zredukuje token cost hlavního modelu cca 3× |
| Decoupled fetch (denně) + synth (týdně) | Syntéza pracuje s teplým DB cache, méně API flakiness na týdenní pipeline |
| Žádné push/email v MVP | Web + archiv jsou primární distribuční kanál; notifikace přidají overhead bez clear benefit pro single-user MVP |
| Žádné obrázky | Právní a technický overhead neodpovídá MVP |
| ebooklib pro epub | Jednoduchý standalone generator, žádný Calibre overhead |

---

## 11. Definice "Done" pro MVP

MVP je hotové, když:

- [x] Pipeline automaticky stáhne data z ≥5 zdrojů
- [x] Triage LLM filtruje položky před hlavní syntézou
- [x] Hlavní LLM vygeneruje strukturovaný digest v JSON formátu
- [x] Webová stránka zobrazí digest s plným formátem (viz sekce 5–6)
- [x] Epub verze je stahovatelná z digest page
- [x] Scheduler běží spolehlivě (denní fetch + týdenní synth)
- [x] Archiv zobrazuje předchozí digesty s filtrováním
- [x] Celý proces od sběru po publikaci proběhne bez manuálního zásahu
