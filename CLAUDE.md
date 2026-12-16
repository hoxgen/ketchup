# CLAUDE.md — Ketchup

Osobní týdenní digest zpráv: HN + RSS → deduplikace → LLM triage → LLM syntéza → SQLite → web/epub.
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
- Conventional commits; necommitovat s failing testy

## Odstraněno (2026-12, dohledatelné v gitu)
Reddit (neautorizované JSON API blokované), X přes RSSHub, Medium fetcher (duplikát RSS),
statický HTML export, Telegram, experimentální stránky `/alt` a `/styleguide`, plánovací
a monetizační dokumenty v `docs/`.
