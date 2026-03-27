# Směr A: Osobní MVP — technická proveditelnost

## Architektura

```
Cron (1× týdně)
  → Sběr dat: Reddit API + HN API + RSS + (X)
  → Agregace a deduplikace
  → LLM syntéza (Claude/GPT-4o-mini)
  → Doručení: Telegram kanál / email
```

---

## Zdroje dat

### Reddit API — ✅ bezproblémové

| | |
|---|---|
| **Cena** | Zdarma pro nízký objem |
| **Autentizace** | Stačí user-agent header, nebo OAuth2 pro vyšší limity |
| **Rate limit** | ~60 req/min (free tier) |
| **Klíčový endpoint** | `GET /r/{subreddit}/top.json?t=week&limit=50` |
| **Co vrací** | Titulek, skóre, počet komentářů, URL, autor, čas |
| **Potřeba pro MVP** | ~10 requestů/týden (1 per subreddit) — zlomek limitu |
| **Alternativa** | RSS feed: `/r/{subreddit}/.rss` — žádná autentizace, ale méně dat |

**Relevantní subreddity:** r/userexperience, r/webdev, r/javascript, r/LocalLLaMA, r/MachineLearning, r/SaaS, r/indiehackers

### Hacker News API — ✅ ideální

| | |
|---|---|
| **Cena** | Zdarma, bez limitu |
| **Autentizace** | Žádná |
| **API** | Firebase: `hacker-news.firebaseio.com/v0/` |
| **Klíčové endpointy** | `/v0/topstories` (IDs), `/v0/item/{id}.json` (detail) |
| **Co vrací** | Titulek, URL, skóre, počet komentářů, čas, text, komentáře (přes kids) |
| **Omezení** | Žádný nativní filtr dle data — nutné filtrovat client-side |
| **Lepší alternativa** | Algolia HN Search API — podporuje filtr dle data a řazení dle popularity, zdarma |

**Pozor:** Získání top komentářů vyžaduje rekurzivní traverzování `kids` pole — hodně API calls. Pro MVP stačí vzít top 2–3 komentáře podle skóre.

### X (Twitter) API — ⚠️ problematické

| | |
|---|---|
| **Cena** | Free tier prakticky nepoužitelný pro search. Basic $100+/měsíc |
| **Realita** | Ekonomicky iracionální pro 100 tweetů/týden |
| **Alternativy** | Scraping knihovny: twikit (4.2k stars), twscrape (2.3k stars) — zdarma, ale porušení ToS |
| **Nitter** | Většina instancí nefunkční, nespolehlivé |
| **RSS** | Neexistuje nativně |

**Doporučení pro MVP:** X vynechat nebo použít scraping knihovnu s vědomím rizika. Pro validaci to není kritický zdroj — Reddit + HN + RSS pokryjí 80 % obsahu. X přidat až po validaci, pokud bude potřeba.

### RSS feedy — ✅ spolehlivé, zdarma

| | |
|---|---|
| **Cena** | Zdarma |
| **Autentizace** | Žádná |
| **Parsing** | feedparser (Python), rss-parser (Node.js) |
| **Omezení** | Jen titulky + snippet, žádné engagement metriky |

**Relevantní RSS zdroje pro UX/tech/AI:**
- Hacker News (hnrss.org — filtrovaný RSS pro HN)
- Simon Willison's Weblog
- CSS-Tricks, Smashing Magazine
- A List Apart
- The Verge / Ars Technica (tech sekce)
- Substacky jednotlivých autorů

---

## LLM syntéza

### Odhad objemu na 1 digest

| | |
|---|---|
| **Vstup** | ~50–100 postů × (titulek + snippet + metadata) ≈ 30–50k tokenů |
| **Výstup** | Strukturovaný souhrn 1000–2000 slov ≈ 2k tokenů |

### Srovnání cen

| Model | Cena za 1 digest | Cena za měsíc (4 digesty) | Kvalita syntézy |
|---|---|---|---|
| **Claude Sonnet** | ~$0.17 | ~$0.66 | Výborná |
| **Claude Haiku** | ~$0.05 | ~$0.20 | Dobrá |
| **GPT-4o** | ~$0.28 | ~$1.12 | Výborná |
| **GPT-4o-mini** | ~$0.008 | ~$0.03 | Překvapivě dobrá |
| **Gemini 1.5 Flash** | ~$0.005 | ~$0.02 | Dobrá |
| **Gemini free tier** | $0 | $0 | Dobrá, rate-limited |
| **Llama 3.1 70B (Ollama)** | ~$0 | ~$0 | Srovnatelná s GPT-4o |

**Závěr:** Cena LLM je zanedbatelná — i nejdražší varianta stojí ~$1/měsíc. Pro MVP začni s GPT-4o-mini nebo Gemini Flash, přepni na Sonnet/GPT-4o pokud kvalita nestačí.

---

## Doručení

### Telegram Bot — ✅ ideální pro MVP

| | |
|---|---|
| **Cena** | Zdarma, žádné limity pro týdenní digest |
| **Setup** | @BotFather → token → přidat jako admina kanálu |
| **Formátování** | HTML nebo MarkdownV2 (bold, italic, linky) |
| **Limit zprávy** | 4096 znaků — digest rozdělit na 2–3 zprávy |
| **Scheduling** | Není nativní — řešit cron jobem |
| **Knihovny** | python-telegram-bot (Python), Telegraf (Node.js) |

### Email — alternativa pro fázi 2

Pro MVP zbytečný overhead (SMTP setup, deliverability, spam filtry). Telegram stačí.

---

## Celkové náklady MVP

| Položka | Měsíční náklad |
|---|---|
| Reddit API | $0 |
| Hacker News API | $0 |
| RSS feedy | $0 |
| X API | $0 (vynecháno v MVP) |
| LLM (GPT-4o-mini) | ~$0.03 |
| Telegram Bot | $0 |
| Hosting (cron job) | $0–5 (Vercel/Railway free tier, nebo vlastní server) |
| **Celkem** | **$0–5/měsíc** |

---

## Navrhovaný tech stack pro MVP

| Vrstva | Technologie | Důvod |
|---|---|---|
| **Jazyk** | Python | Nejlepší ekosystém pro API klienty, RSS parsing, LLM |
| **Sběr dat** | requests + feedparser | Jednoduché, spolehlivé |
| **LLM** | OpenAI API (gpt-4o-mini) | Nejlevnější s dobrou kvalitou, snadný swap |
| **Doručení** | python-telegram-bot | Nejpopulárnější, dobře zdokumentované |
| **Scheduling** | cron na serveru / GitHub Actions | Zdarma, spolehlivé |
| **Storage** | SQLite nebo JSON soubor | Pro deduplikaci (seen/unseen posty) |

---

## Rizika a omezení

| Riziko | Závažnost | Mitigace |
|---|---|---|
| **Reddit API změna podmínek** | Střední | RSS jako fallback |
| **LLM hallucination** | Střední | Vždy linkovat na originál, nefabulovat fakta |
| **X data nedostupná** | Nízká pro MVP | Vynechat, přidat později |
| **Telegram 4096 char limit** | Nízká | Rozdělit na více zpráv |
| **Nízká kvalita syntézy** | Střední | Iterovat prompt, případně přepnout model |

---

## MVP timeline

| Fáze | Čas | Co |
|---|---|---|
| **Den 1** | 2–3h | Reddit + HN data fetching, uložení do JSON |
| **Den 1** | 2–3h | LLM prompt pro syntézu, testování kvality |
| **Den 2** | 2–3h | Telegram bot + formátování + cron |
| **Týden 1–4** | průběžně | Iterace promptu, přidání RSS zdrojů, ladění |
| **Po měsíci** | 1h | Vyhodnocení — používám to? |
