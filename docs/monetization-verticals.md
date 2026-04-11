# Ketchup — B2B vertikály pro monetizaci

> Research zpracován 2026-04-11. Cíl: $300–500/měsíc/klient, B2B white-label digest.

---

## Pořadí příležitostí

| Vertikál | Cena/měsíc | Ochota platit | Kvalita zdrojů | Regulační riziko | Prodejní náročnost |
|---|---|---|---|---|---|
| **Cybersecurity / CISO** | $300–500 | Velmi vysoká | Výborná | Nízké | Střední |
| **Pharmacovigilance** | $300–500 | Velmi vysoká | Výborná | Střední | Střední |
| **Financial compliance / RegTech** | $300–500 | Vysoká | Silná | Střední | Střední–těžká |
| **MedTech regulatory (FDA/MDR)** | $300–500 | Vysoká | Velmi dobrá | Střední | Střední |
| **Supply chain / Trade compliance** | $300–500 | Vysoká | Dobrá | Nízké | Střední |
| **ESG / Climate tech** | $200–400 | Střední | Dobrá | Nízké | Střední |
| **Legal / Law firms** | $200–400 | Střední–vysoká | Silná | **VYSOKÉ** | Těžká |
| **HR / People ops** | $100–200 | Nízká–střední | Přiměřená | Střední | Snadná |

---

## 1. Cybersecurity / CISO ★★★ (nejlepší příležitost)

**Pain point:** Týmy sledují chaos zdrojů — CVE feeds, vendor advisory, CISA direktivy, SEC cyber disclosure pravidla, komunity (r/netsec, Krebs). Nikdo nesyntézuje compliance-relevantní regulatory změny + operační threat signály do jednoho briefingu kalibrovaného na konkrétní stack a risk posture.

**Cena alternativ:** Recorded Future $25k–75k+/rok. tl;dr sec (zdarma, ale neupravené). Ketchup na $300–500/měsíc je drobné.

**Kupující:** CISO, VP of Security, Security Manager — firmy 50–500 zaměstnanců, příliš malé pro enterprise, příliš zaneprázdněné na manuální monitoring.

**Zdroje (funkční RSS):**
- CISA advisory: `https://www.cisa.gov/news.xml`
- NIST NVD CVE: `https://nvd.nist.gov/feeds/xml/cve/misc/nvd-rss.xml`
- Krebs on Security, Schneier on Security, Dark Reading, Bleeping Computer
- Reddit: r/netsec, r/cybersecurity, r/ciso, r/ISO27001

**Prodejní cyklus:** 2–4 týdny. Compliance-driven kupující má budget autoritu a pohybuje se rychle.

**Replacing:** tl;dr sec (zdarma, neupravené) + Recorded Future (příliš drahé).

---

## 2. Pharmacovigilance / Drug Safety ★★★

**Pain point:** Drug safety officers musí monitorovat FDA MedWatch, EMA safety communications, WHO PV signály, PSUR timelines — ze zákona, ne dobrovolně. Status quo: enterprise platformy (Veeva Vault Safety, Oracle Argus — pro case management, ne intelligence monitoring) nebo manuální monitoring. Nikdo neprodukuje čitelný „co se změnilo v drug safety regulation tento týden" digest pod $1k/měsíc.

**Cena alternativ:** Veeva Vault Safety $100k–500k/rok. Citeline Regulatory Intelligence $10k+/rok. Ketchup $300–500/měsíc = petty cash.

**Kupující:** Drug Safety Director, VP of Pharmacovigilance, Regulatory Affairs Manager — biotech/pharma/CRO 5–50 person safety teams.

**Zdroje (funkční RSS):**
- FDA MedWatch: `https://www.fda.gov/safety/medwatch.../rss-feed`
- FDA drugs: `https://www.fda.gov/about-fda/.../drugs/rss.xml`
- EMA RSS: `https://www.ema.europa.eu/en/news-events/rss-feeds`
- DailyMed, RAinfo.org regulatory feeds, WHO Drug Information

**Regulační riziko:** Střední — disclaimer „informační účely, vždy ověřte v primárních zdrojích FDA/EMA" postačuje. Není to regulated medical device (syntézuje veřejné informace, nedává doporučení pro pacienty).

**Prodejní cyklus:** 4–8 týdnů. 4týdenní trial se téměř prodá sám.

---

## 3. Financial Compliance / RegTech ★★

**Pain point:** Compliance officers v bankách, asset managerech, fintechích sledují MiFID II, Basel IV, EU AML direktivy, SEC enforcement actions, FCA guidance, FATF typologies. RegTech trh $16B (2025), roste 21% CAGR. Mezera: žádný nástroj nesyntetizuje „co se změnilo v regulaci týkající se tvého compliance programu tento týden" pod $1k/měsíc.

**Cena alternativ:** Bloomberg Law $175–566/měsíc (legal research, ne compliance synthesis). Fenergo, ComplyAdvantage $50k+/rok.

**Kupující:** Chief Compliance Officer, Head of Regulatory Affairs — fintech, banka, asset manager 50–500 zaměstnanců.

**Zdroje:** SEC press releases, FCA news feed, ESMA news, BIS publications, FinCEN advisories, FATF reports, ECB regulatory publications.

**Prodejní cyklus:** 4–12 týdnů (schválení přes Legal přidává kroky, ale u startupů rychlejší).

---

## 4. MedTech Regulatory (FDA 510k, EU MDR) ★★

**Pain point:** Regulatory affairs profesionálové sledují FDA 510(k) clearances, EU MDR/IVDR milníky, EUDAMED, ISO 13485 standards. FDA clearuje ~3 200 zařízení/rok — competitive intelligence o competitor clearancích je týdenní workflow. Status quo: RAPS membership + manuální čtení FDA databází.

**Cena alternativ:** IQVIA regulatory intelligence $20k–100k/rok. Ketchup $300–500/měsíc = triviální.

**Kupující:** Director/VP of Regulatory Affairs or Quality — medical device startup, mid-size company.

**Zdroje:** FDA Medical Devices feeds, EU MDR notifications, EUDAMED, MedTech Intelligence RSS (`https://medtechintelligence.com/feed/`), RAPS news.

**Prodejní cyklus:** 4–8 týdnů. RA týmy jsou zvyklé kupovat intelligence services.

---

## 5. Supply Chain / Trade Compliance ★★

**Pain point:** Tariffní volatilita 2025–2026 (Trump tarify) vytvořila akutní, viditelnou bolest. Procurement managers sledují US tariff changes, OFAC sankce, USMCA, EU CSDDD, UFLPA (forced labor). Enterprise nástroje (Resilinc, Everstream) stojí $50k–500k/rok — střední trh je neobsloužen.

**Silná stránka Ketchup:** Perplexity integrace je klíčová — tariff changes se oznamují přes press conference/White House dříve než se dostanou do RSS feedů.

**Zdroje:** USTR news, US Federal Register (tariff), CBP trade updates, EU CSDDD news, WTO news feed, OFAC sanction updates, r/supplychain.

**Prodejní cyklus:** 4–8 týdnů. Procurement je pragmatický a ROI-focused.

---

## 6. ESG / Climate Tech ★

**Pain point:** Sustainability managers a ESG controlleři sledují CSRD, TCFD, ISSB standards, ESRS guidance, SEC climate disclosure — regulace se mění rychle (EU Omnibus I 2025 zúžil scope CSRD). ESG software tools (Workiva, Plan A, Persefoni) se zaměřují na data collection, ne regulatory intelligence.

**Cena alternativ:** Workiva $25k+/rok. ESG Today newsletter (zdarma, ale nesyntézovaný).

**Kupující:** Chief Sustainability Officer, ESG Controller — large corporate nebo regulated bank. Variabilní ochota platit — záleží zda ESG je serious compliance function nebo jen marketing.

---

## 7. Legal / Law firms — ⚠️ vysoké regulační riziko

**Pain point:** Practice group leaders sledují case law, regulatory změny, legal tech launches. Status quo: Westlaw $175–566/měsíc, LexisNexis, JD Supra, Law360.

**Proč ne jako první krok:** AI-generated summaries case law nebo regulatory changes nesou reálné riziko pokud advokát použije nepřesné shrnutí a dá špatnou radu klientovi. Liability posture je výrazně složitější než ostatní vertikály. Doporučeno až po silné quality validaci.

---

## 8. HR / People ops — nízká cenová hladina

**Pain point:** Reálný, ale HR tooling je price-sensitive. SHRM membership $219/rok. Většina HR compliance content se konzumuje zdarma přes law firm alerts nebo je součástí HRIS subscriptions. Cenový strop ~$100–200/měsíc komprimuje marži.

---

## Doporučené první kroky

**1. Cybersecurity digest** — nejlepší kombinace: vysoká WTP, jasný pain, žádná liability exposure, dosažitelní kupující (LinkedIn, CISO Slack komunity), výborná RSS/Reddit pokrytí. Framing: "threat + compliance changes this week for your framework."

**2. Pharmacovigilance digest** — regulatory feeds jsou výborné a veřejné, kupující má ze zákona povinnost toto sledovat, jeden CRO s 20 klienty je multiplier account.

**3. Supply chain / Trade compliance** — tariffní volatilita 2025–2026 vytvořila akutní pain, Perplexity fetcher je zde specificky cenný (White House announcements před RSS).

**Vyhnout se jako první krok:** Legal/law firms (liability), HR (nízká WTP).
