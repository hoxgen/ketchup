# Ketchup — Monetizace

> Cíl: $300–500/měsíc. Research zpracován 2026-04-10.

---

## TL;DR — doporučená sekvence

1. **Fáze 1 (0–6 měsíců):** Bez monetizace — buildit free newsletter na Beehiiv nebo Substack. Cíl: 2 000–5 000 odběratelů. Beehiiv aktivuje ad network od 1 000 odběratelů + „Boosts" (platba za přivedené odběratele od jiných newsletterů).
2. **Fáze 2 (paralelně):** 1–2 B2B klienti na $99–199/měsíc za white-label digest. Jeden klient = cíl splněn.
3. **Fáze 3 (> 5k odběratelů):** Sponzorované vydání od design toolů ($200–400/slot/vydání).

---

## Možnost 1 — B2B white-label digest (nejrychlejší cesta k prvním penězům)

**Positioning:** „Týdenní industry brief na míru pro váš tým"

| Parametr | Hodnota |
|---|---|
| Cena | $99–299/měsíc/organizace |
| Cíl | 3 klienti = $300–900/měsíc |
| Prodejní cyklus | 3–6 měsíců do prvního platícího klienta |

**Proč Ketchup sedí:**
- Multi-digest architektura = každý klient dostane digest pro svůj obor
- LLM synthesis je výrazně lepší než manuální curation konkurence
- Pitch: „Váš tým každý týden dostane briefing o dění v UX/AI, aniž by musel hledat"

**Cílové segmenty:**
- Design agentury — sledují trendy pro klientskou credibilitu, nemají čas číst
- Product teamy — UX awareness pro roadmap rozhodnutí
- Redakce a publishing houses — nahrazuje 2–4 hod/týden research práce

**Ceny konkurence (bez LLM synthesis):**
- Feedly for Teams: $12–18/seat/měsíc
- Exploding Topics Pro: $39/měsíc
- Curated.co: $49–299/měsíc (manuální curation platformy)
- Diffbot/SparkToro: $300–500/měsíc (data intelligence)

**Chybějící technické pieces:** admin panel, custom branding per klient, jednoduchý onboarding bez CLI.

### Varianta: one-time setup + retainer

- Setup fee: $500–1 500 za konfiguraci custom digestu
- Maintenance: $99–199/měsíc
- Výhoda: snižuje prodejní bariéru — klient vidí konkrétní výstup před podpisem

---

## Možnost 2 — Newsletter se sponzory

**Closest comparable:** [Dense Discovery](https://www.densediscovery.com/) — design/kultura, ~35k odběratelů, 2 sponzoři/vydání, $3–5k/měsíc. Jeden operátor, 5 let budování.

**Co je potřeba na $300–500/měsíc:**
- Sponzorská cesta: 5 000–10 000 odběratelů + 1–2 sponzoři/vydání při $200–400/slot
- Paid tier cesta: 800–3 000 free odběratelů → ~60–100 plátců na $5–8/měsíc (3–5% konverze)

**Proč design/tech niche je výhodný:** CPM $30–60 vs. $15–25 průměr. Menší list = více peněz než v generálních newsletterech.

**Sponzoři, kteří reálně platí design newsletterům:** Maze, Hotjar, Miro, Notion, Webflow, Canva, Figma-alternativy

**Platformy:**
- **Beehiiv** — ad network od 1k odběratelů, Boosts (platba za referraly), 0% fee na paid subscriptions
- **Ghost** — nejlepší pro paid-only model, 0% transaction fee vs. Substack 10%
- **Substack** — Recommendations síť je silná pro organický growth v tech/design niche

**Referenční body:**
| Newsletter | Odběratelé | Revenue | Model |
|---|---|---|---|
| Dense Discovery | ~35k | $3–5k/měsíc | 2 sponzoři/vydání |
| The Rundown AI | 1.5M | $500k+/rok | Sponsorship |
| Lenny's Newsletter | 500k free / 30k paid | $4–5M/rok | Paid tier $150/rok |
| TLDR Design | 50k–200k | $500–2k/vydání | Sponsorship |

---

## Možnost 3 — Affiliate programy (doplňkový příjem)

Aktivní od ~2 000 odběratelů, realisticky $50–150/měsíc jako supplement.

| Program | Podmínky |
|---|---|
| Webflow | 50% z prvního roku odběru |
| Notion | 50% z první platby |
| Canva | $36/referral |
| Figma | Žádný veřejný program |

---

## Co je klíčový technický enabler

Multi-digest architektura (každý digest = vlastní config + prompt + zdroje) je přesně to, co B2B/white-label potřebuje. Je už v Ketchup implementovaná. Chybí:

1. **Admin panel** — přidat/editovat digest bez CLI
2. **Custom branding** — logo, barvy, název per klient
3. **Delivery** — email export (nyní jen web + epub); Beehiiv/Substack API nebo vlastní SMTP
