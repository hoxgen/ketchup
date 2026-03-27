# Zprávy pro mě — rozhodovací rozcestník

## Rozhodnutí

Začít jako osobní projekt (směr A), ověřit si to na sobě, pak škálovat přes firmu na B2B klienty (směr B → C).

---

## Směr A: Osobní MVP — Niche Social Signal Monitor

**Co:** Týdenní AI digest z komunitních zdrojů (X, Reddit, Hacker News, Substack) pro konkrétní niche. Osobní nástroj + cvičení ve vibe codingu.

**Stack:** Cron → stažení top postů z 5–10 zdrojů (Reddit API, HN API, RSS) → LLM syntéza → Telegram/email. Jeden víkend na MVP.

**Validace (po měsíci):** Čtu to každý týden? Přeposílám to? Klikám na zdroje? Pokud ne → jiná niche.

---

## Směr B: White-label modul pro vydavatele (B2B)

**Co:** AI catch-up widget integrovaný do CMS klientů (aktualne.cz, hn.cz, info.cz), prodávaný jako rozšíření stávající spolupráce.

**Pro:** Nulové náklady na akvizici, přístup k datům bez scrapingu, znalost CMS zevnitř, monetizace od prvního dne.

**Proti:** IP musí být vyřešená smluvně předem, strop ~10–15 klientů v CZ, konflikt zájmů mezi konkurenčními médii, redakční odpor k AI sumarizaci.

**Další krok:** Až po validaci směru A. Pak interní PoC na jednom titulu (ideálně Hospodářské noviny — paywall, měřitelný vliv na retenci).

---

## Směr C: Kombinace A + B

**Co:** Osobní MVP slouží jako prototyp a demo pro klientský produkt. Sales pitch: "Tady je náš interní tool, podívejte se na metriky."

**Riziko:** Osobní digest (niche komunity) a klientský produkt (zpravodajský catch-up) jsou odlišné use cases. Nebude to 1:1 přenositelné, ale technologie a zkušenost ano.

---

## Katalog témat pro digest

### Tier 1 — silný profesní užitek + B2B potenciál

| Téma | Popis | Klíčové zdroje | B2B potenciál |
|---|---|---|---|
| **UX / tech** | Designové trendy, nástroje, frameworky, best practices | Hacker News, r/userexperience, r/webdev, Dribbble, Figma community | Vysoký — dev studia, produktové týmy |
| **AI tooling / LLM ekosystém** | Nové modely, nástroje, integrace, prompt engineering | Hacker News, r/LocalLLaMA, r/MachineLearning, X AI komunita, Substacky | Vysoký — každá tech firma |
| **EU tech legislativa** | AI Act, GDPR, DSA, DMA, eIDAS, copyright | EUR-Lex, X účty právníků, specializované Substacky | Velmi vysoký — compliance nutnost, firmy platí |
| **Developer tooling / DevEx** | Nové nástroje, frameworky, breaking changes, migrace | Hacker News, GitHub trending, r/webdev, r/javascript, Changelog | Vysoký — dev týmy |

### Tier 2 — dobrý potenciál, specifičtější cílovka

| Téma | Popis | Klíčové zdroje | B2B potenciál |
|---|---|---|---|
| **Longevity / biohacking** | Studie, suplementy, protokoly, trendy v preventivní medicíně | r/longevity, r/Biohackers, Attia, Huberman, X | Střední — kliniky, výrobci suplementů. Pozor na pseudovědu |
| **Indie hacking / bootstrapping** | Launche, revenue milestones, growth taktiky, SaaS metriky | r/SaaS, r/indiehackers, Hacker News, X | Střední — startupy, agentury |
| **No-code / automation** | Make, n8n, Zapier, Airtable ekosystém | r/nocode, Reddit, Facebook skupiny | Střední — malé firmy, agentury |
| **Remote work / async culture** | Nástroje, firemní politiky, best practices distribuovaných týmů | r/remotework, Hacker News, Substacky | Střední — firmy s remote lidmi |
| **Česká startup scéna** | Fundraising, akvizice, nové produkty, CZ tech ekosystém | CzechCrunch, LinkedIn CZ, X | Střední — investoři, startupy. Malý objem obsahu |

### Tier 3 — spíš osobní zájem, menší B2B

| Téma | Popis | Klíčové zdroje | B2B potenciál |
|---|---|---|---|
| **Art collectors** | Aukce, emerging artists, cenové trendy, výstavy | Artnet, Artsy, Instagram. Problém: hodně v uzavřených skupinách | Nízký bez insider přístupu |
| **Cycling tech geeks** | Komponenty, aero, power data, recenze | r/cycling, r/velo, DC Rainmaker, GP Lama | Nízký — komunita chce plný obsah |
| **Typografie / brand design** | Nové fonty, rebrandingy, vizuální trendy | r/typography, Brand New, X | Nízký — úzká niche |
| **PKM / produktivita** | Obsidian, Notion, Tana, workflows | r/ObsidianMD, r/PKMS, Substacky | Nízký, ale dobrá B2C konverze |
| **E-commerce / Shopify** | Trendy, nástroje, konverzní taktiky | r/ecommerce, r/shopify, Baymard | Střední — relevantní pokud máš e-shop klienty |
| **Climate tech / energetika** | Green Deal, OZE, baterie, investice | r/energy, r/ClimateActionPlan, X | Střední — policy a investoři |
| **DevRel / community building** | Jak firmy komunikují s vývojáři, open source strategie | X DevRel komunita, devrel.co | Nízký — malá niche |

### Nedoporučené

| Téma | Důvod |
|---|---|
| **Krypto / Web3** | Toxický signál-šum ratio, většina obsahu je shill |
| **Politika** | Reputační riziko, polarizace, AI sumarizace = minové pole |
| **Finance / investování** | Regulatorní problém (investiční poradenství), Bloomberg za $24k/rok |

---

## Doporučení pro start

Začni s kombinací **UX/tech + AI tooling** jako jedním digestem — překrývající se zdroje, přímo profesní užitek. Po měsíci vyhodnoť a rozhodni, jestli přidáš další niche (EU legislativa nebo longevity) jako samostatný beat.
