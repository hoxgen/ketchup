# CLAUDE.md — Ketchup

Osobní týdenní digest zpráv: HN + RSS + Bluesky + Reddit + X → deduplikace → denně do SQLite;
jednou týdně LLM triage → plný text kandidátů (feed / trafilatura) → abstrakty lokální LLM
(Ollama, volitelné) → LLM syntéza → překlad do češtiny → web/epub s přepínačem EN · CS.
Provoz: ProDesk, systemd user služby, přístup jen přes Tailscale (viz README, `deploy/`).

## Stack
- Python 3.12, uv, FastAPI, aiosqlite, Jinja2, httpx, feedparser, ebooklib
- LLM: OpenAI-kompatibilní API (`src/processing/llm.py`); `LLM_BASE_URL` přepne na lokální server (Ollama)
- Config: pydantic-settings (`.env`) + `config.yaml` (digesty, zdroje, prompty)

## Příkazy
- Testy: `uv run pytest`
- Lint: `uv run ruff check . && uv run ruff format .`
- Test zdrojů bez LLM: `uv run scripts/run_pipeline.py -d design --fetch-only`
- Digest hned: `uv run scripts/run_pipeline.py -d design`
- Dev server: `uv run uvicorn src.main:app --reload`

## Konvence
- Async všude (httpx, aiosqlite, AsyncOpenAI); type hints; logování přes `logging`
- Cesty k souborům projektu přes `src.config.ROOT` / `resolve_path`, ne relativně k CWD
- Web jen čte DB; generování běží mimo web (systemd timer)
- Výpadek jednoho zdroje nebo triage nesmí shodit běh
- Scraping: poctivý User-Agent, robots.txt včetně `Content-Signal: ai-input=no`; ochranu proti botům neobcházet
- Model vrací ID položek; odkazy, zdroje a metriky doplňuje kód z dat
- UI texty v `src/i18n.py` (en + cs); nový text vždy v obou jazycích
- Conventional commits; necommitovat s failing testy

## Odstraněno (2026-12, dohledatelné v gitu)
X přes RSSHub (nahrazeno oficiálním API), Medium fetcher (duplikát RSS), statický HTML
export, Telegram, experimentální stránka `/alt`, plánovací a monetizační dokumenty v `docs/`.
Reddit jen přes OAuth (anonymní JSON API je blokované). `/styleguide` je kit projektu.
