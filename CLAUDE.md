# CLAUDE.md — Ketchup (Zprávy pro mě)

## Projekt
AI-generované týdenní digesty z komunitních zdrojů (Reddit, HN, RSS).
Multi-digest architektura, MVP = jeden digest `ux-tech`.

## Dokumentace
- `docs/PRD.md` — produktové požadavky, formát digestu, acceptance criteria
- `docs/TECH_SPEC.md` — architektura, DB schéma, API kontrakty, JSON schema
- `docs/ROADMAP.md` — fáze 0–7, úkoly, definition of done, kontext pro AI

## Stack
- Python 3.12+, FastAPI, SQLite (aiosqlite), Jinja2, httpx, feedparser
- LLM: OpenAI API (gpt-4o-mini), structured JSON output
- Notifikace: python-telegram-bot
- Config: pydantic-settings (.env) + pyyaml (config.yaml)

## Příkazy
- Testy: `pytest`
- Dev server: `uvicorn src.main:app --reload`
- Pipeline: `python scripts/run_pipeline.py --digest ux-tech`
- Lint: `ruff check .`
- Format: `ruff format .`

## Konvence
- Async/await všude (httpx, aiosqlite, telegram)
- Type hints povinné
- Pydantic modely pro validaci dat
- Logování přes `logging` modul (ne print)
- Conventional commits: `feat(fetchers): implement Reddit fetcher`
- Adresářová struktura dle TECH_SPEC.md sekce 2

## Workflow
- Před prací přečti ROADMAP.md — aktuální fáze a úkoly
- Po každé fázi spusť testy
- Nikdy necommituj s failing testy
- Env proměnné (secrets) v `.env`, digest config v `config.yaml`
