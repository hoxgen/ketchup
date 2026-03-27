# Zprávy pro mě — Product Requirements Document

## Metadata

| | |
|---|---|
| **Název projektu** | Zprávy pro mě (ZPM) |
| **Typ** | Osobní MVP → budoucí B2B produkt |
| **Autor** | Lukáš |
| **Verze** | 0.1 — MVP |
| **Poslední aktualizace** | 2026-03 |

---

## 1. Vize produktu

AI-generované digesty nejdůležitějších zpráv a diskuzí z komunitních i zpravodajských zdrojů (Hacker News, Reddit, RSS, iROZHLAS, ČT24), přizpůsobené konkrétním profesním a zpravodajským niche. Modulární architektura: každý digest má vlastní zdroje, frekvenci, jazyk a LLM prompt. Přidání nového digestu = config blok + prompt soubor, zero code changes.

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

### 3.1 Co je IN

- Multi-digest config architektura (MVP dodá jen `ux-tech`, ale struktura podporuje více digestů od začátku)
- Automatický sběr dat z Reddit, Hacker News, RSS feedů
- LLM syntéza do strukturovaného digestu (5–12 položek)
- Per-digest LLM prompt soubory (`prompts/*.md`) — iterovatelné nezávisle na kódu
- Webová stránka s digestem (statický HTML, veřejně přístupná)
- Telegram notifikace při publikaci nového digestu
- Archiv předchozích digestů na webu

### 3.2 Co je OUT (MVP)

- Uživatelské účty, registrace, přihlašování
- Personalizace témat nebo zdrojů přes UI
- Email delivery (SMTP overhead)
- X/Twitter jako zdroj (cenově a technicky nepraktické)
- Obrázky u jednotlivých položek (právní riziko, technický overhead)
- Komentáře, reakce, social features
- Mobilní aplikace
- A/B testování, analytics beyond basic page views
- Aktivní provoz více digestů najednou (jen `ux-tech` pro start, ostatní post-MVP)

---

## 4. Funkční požadavky

### 4.1 Data pipeline

| ID | Požadavek | Priorita |
|---|---|---|
| DP-01 | Systém stáhne top 50 postů z každého definovaného subredditu (top/week) | Must |
| DP-02 | Systém stáhne top příspěvky z HN za poslední týden přes Algolia API | Must |
| DP-03 | Systém stáhne nové položky z definovaných RSS feedů | Must |
| DP-04 | Systém deduplikuje položky cross-source (URL normalizace) | Must |
| DP-05 | Systém uloží metadata každé položky (URL, titulek, skóre, zdroj, čas) | Must |
| DP-06 | Systém označí již zpracované položky (seen/unseen) | Must |
| DP-07 | Pipeline běží automaticky 1× týdně (cron) | Must |

### 4.2 LLM syntéza

| ID | Požadavek | Priorita |
|---|---|---|
| LS-01 | LLM vybere 5–12 nejrelevantnějších položek z agregovaných dat | Must |
| LS-02 | Pro každou položku LLM vygeneruje: headline (max 150 znaků), shrnutí (300–1000 znaků), "why this matters" (max 200 znaků), tagy, difficulty level | Must |
| LS-03 | LLM vygeneruje intro blok pro celý digest (2–3 věty) | Must |
| LS-04 | LLM seskupí položky do 3–4 tematických sekcí | Should |
| LS-05 | LLM vygeneruje "honorable mentions" (3–5 jednořádkových odkazů) | Should |
| LS-06 | Výstup LLM je strukturovaný JSON (ne volný text) | Must |
| LS-07 | Každá položka obsahuje odkaz na originální zdroj(e) | Must |

### 4.3 Webová prezentace

| ID | Požadavek | Priorita |
|---|---|---|
| WP-01 | Hlavní stránka zobrazuje nejnovější digest | Must |
| WP-02 | Archiv s odkazy na předchozí digesty | Must |
| WP-03 | Každý item zobrazuje: headline, source badge, engagement signál, relativní čas, shrnutí, "why this matters", tagy, difficulty, odkazy na zdroje, share tlačítka | Must |
| WP-04 | Share: Web Share API + fallback na copy URL. Každý item má vlastní anchor/permalink | Must |
| WP-05 | Responzivní design (mobil + desktop) | Must |
| WP-06 | Stránka je statický HTML (žádný JS framework na klientovi) | Must |
| WP-07 | Žádné obrázky u jednotlivých položek | Must |

### 4.4 Telegram notifikace

| ID | Požadavek | Priorita |
|---|---|---|
| TN-01 | Při publikaci nového digestu systém odešle notifikaci do Telegram kanálu | Must |
| TN-02 | Zpráva obsahuje intro digestu + odkaz na web | Must |
| TN-03 | Zpráva obsahuje seznam headlines (max 3 zprávy kvůli 4096 char limitu) | Should |

---

## 5. Formát jedné digest položky

```
┌─────────────────────────────────────────────┐
│ [Headline — max 150 znaků]                  │
│                                             │
│ 🔶 HN · 247 pts · 89 comments · 3 dny      │
│ 🔵 Reddit r/webdev · 156 upvotes · 2 dny   │
│                                             │
│ [Shrnutí — 300–1000 znaků]                  │
│                                             │
│ 💡 Why this matters: [max 200 znaků]        │
│                                             │
│ 🏷️ #ux #design-systems #figma              │
│ 📊 Quick read                               │
│                                             │
│ 🔗 Zdroje: [link1] [link2]                  │
│ 📤 Share                                    │
└─────────────────────────────────────────────┘
```

---

## 6. Formát celého digestu

```
┌─────────────────────────────────────────────┐
│ Zprávy pro mě #12 — Týden 27. 3. 2026      │
│                                             │
│ [Intro — 2–3 věty: co dominovalo,           │
│  co překvapilo, co nabírá momentum]         │
│                                             │
│ ── Sekce: AI & LLM ──────────────────────── │
│ [Item 1]                                    │
│ [Item 2]                                    │
│ [Item 3]                                    │
│                                             │
│ ── Sekce: UX & Frontend ─────────────────── │
│ [Item 4]                                    │
│ [Item 5]                                    │
│                                             │
│ ── Sekce: Dev Tools ─────────────────────── │
│ [Item 6]                                    │
│ [Item 7]                                    │
│                                             │
│ ── Honorable Mentions ───────────────────── │
│ • [Jednořádkový link + headline]            │
│ • [Jednořádkový link + headline]            │
│ • [Jednořádkový link + headline]            │
│                                             │
│ ── Meta ─────────────────────────────────── │
│ Zpracováno X zdrojů · Y položek             │
│ Generováno pomocí [model]                   │
└─────────────────────────────────────────────┘
```

---

## 7. Plánované digesty

### 7.1 `ux-tech` — UX & AI Weekly (MVP)

**Frekvence:** týdně (neděle 20:00)
**Jazyk:** EN
**Status:** MVP — implementovat jako první

| Zdroj | Typ | Priorita |
|---|---|---|
| r/userexperience | Reddit | Must |
| r/webdev | Reddit | Must |
| r/javascript | Reddit | Should |
| r/LocalLLaMA | Reddit | Must |
| r/MachineLearning | Reddit | Must |
| Hacker News (top stories) | HN Algolia | Must |
| Simon Willison's Weblog | RSS | Should |
| CSS-Tricks | RSS | Should |
| hnrss.org (filtrovaný HN) | RSS | Nice to have |

**Relevance:** Komunita preselektuje přes upvotes/points → LLM vybírá z top položek.

### 7.2 `ceske-zpravy` — České zprávy týdne (post-MVP)

**Frekvence:** týdně (neděle 20:00)
**Jazyk:** CS
**Status:** Post-MVP — přidat po validaci `ux-tech`

| Zdroj | Typ | URL |
|---|---|---|
| iROZHLAS | RSS | `https://www.irozhlas.cz/rss/irozhlas` (+ sekční feedy: domov, svět, ekonomika) |
| ČT24 | RSS | `https://ct24.ceskatelevize.cz/rss/hlavni-zpravy` (+ tematické feedy) |

**Relevance challenge:** Žádný engagement signál (na rozdíl od Reddit/HN). Feed dodá 200+ článků/týden. Řešení: v promptu definovat 3–5 "beat" témat (ekonomika a podnikání, technologie a digitalizace, EU a zahraniční politika) + explicitně ignorovat celebrity, sport, kriminálku a human interest stories bez systémového dopadu. Tím se ořeže ~70 % obsahu.

### 7.3 `eu-legislativa` — EU Tech Legislativa (post-MVP)

**Frekvence:** měsíčně (1. den v měsíci)
**Jazyk:** CS
**Status:** Post-MVP — přidat po validaci `ceske-zpravy`

Zdroje TBD (EU legislative RSS feedy, EUR-Lex, apod.)

### 7.4 Poznámky k multi-digest architektuře

- Každý digest je **samostatný** — vlastní zdroje, prompt, šablona, jazyk, schedule
- Zpravodajský digest je fundamentálně jiný use case než tech digest (viz relevance challenge výše)
- Bilingvální výstup (EN tech + CS zprávy) vyžaduje oddělené prompty a šablony
- Přidání digestu = nový blok v `config.yaml` + nový soubor v `prompts/`, zero code changes

---

## 8. Metriky úspěchu (po 4 týdnech)

| Metrika | Cíl | Jak měřit |
|---|---|---|
| Přečtu celý digest | 4/4 týdnů | Osobní log |
| Kliknu na ≥3 zdroje | 3/4 týdnů | Osobní log (nebo UTM parametry) |
| Přepošlu ≥1 položku někomu | 2/4 týdnů | Osobní log |
| Digest je připravený do neděle 20:00 | 4/4 týdnů | Automaticky |
| Čas na manuální zásah | <15 min/týden | Osobní log |

---

## 9. Budoucí rozšíření (mimo MVP)

Toto je zásobník funkcí pro fáze po validaci MVP. Neimplementovat teď.

1. **Email delivery** — Resend nebo SendGrid, subscriber list
2. **Aktivace dalších digestů** — `ceske-zpravy` a `eu-legislativa` (architektura připravena, stačí config + prompt)
3. **Další digest niche** — longevity, indie hacking jako další config bloky
4. **X/Twitter integrace** — až po vyřešení zdroje dat (API nebo scraping)
5. **Obrázky** — OG image proxy nebo generované vizuály per kategorie
6. **Uživatelské účty** — personalizace zdrojů a témat
7. **Analytics** — Plausible nebo Umami (privacy-first)
8. **B2B white-label** — embeddable widget pro vydavatele (směr B)
9. **API** — digest jako JSON endpoint pro integraci do jiných nástrojů
10. **Denní "flash" verze** — kratší, 3 položky, push notifikace

---

## 10. Technické omezení a rozhodnutí

| Rozhodnutí | Důvod |
|---|---|
| Python backend | Nejlepší ekosystém pro API klienty, RSS, LLM |
| FastAPI | Lehký, async, dobrý pro AI coding |
| Statický HTML frontend (Jinja2) | Žádná interaktivita nevyžaduje JS framework |
| SQLite | Dostatečné pro jednoho uživatele, zero config |
| GPT-4o-mini jako výchozí LLM | Nejlepší poměr cena/kvalita, snadný swap |
| Telegram pro notifikace | Zero overhead, okamžitý setup |
| Bez obrázků | Právní a technický overhead neodpovídá MVP |

---

## 11. Definice "Done" pro MVP

MVP je hotové, když:

- [ ] Pipeline automaticky stáhne data z ≥5 zdrojů
- [ ] LLM vygeneruje strukturovaný digest v JSON formátu
- [ ] Webová stránka zobrazí digest s plným formátem (viz sekce 5–6)
- [ ] Telegram bot odešle notifikaci s odkazem
- [ ] Cron job běží spolehlivě 1× týdně
- [ ] Archiv zobrazuje předchozí digesty
- [ ] Celý proces od sběru po publikaci proběhne bez manuálního zásahu
