# Ketchup

A weekly AI-written news digest for personal use. It fetches stories from Hacker News
(Algolia API), RSS feeds, Bluesky, Reddit and X, deduplicates them by URL, lets a cheap LLM score
relevance (triage), and lets a stronger LLM write the digest. The web app shows the digests
and exports them as epub.

```
daily:  fetch (HN, RSS, Bluesky, Reddit, X) → dedup → SQLite items
weekly: items of the window → triage (LLM, 1–5) → full text of candidates
        → synthesis (LLM, JSON schema) → SQLite → web / epub
```

Full text comes from the feed when it carries the article (Medium and many blogs), otherwise
the page is fetched and extracted with trafilatura. robots.txt is respected, including
`Content-Signal: ai-input=no`; pages behind bot protection or consent walls are skipped.
Bluesky uses the free public API. Reddit and X are optional and skipped without credentials:

- Reddit: an OAuth app of type "script" (`REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`).
- X: API v2 app-only bearer token (`X_API_BEARER_TOKEN`). The API is pay-per-use;
  responses are cached for 24 h in `<data dir>/cache/x_api`.

## Run locally

```bash
uv sync
cp .env.example .env        # set LLM_API_KEY, or LLM_BASE_URL for a local model
uv run scripts/run_pipeline.py -d design --fetch-only   # test sources, no LLM
uv run scripts/run_pipeline.py -d design                # generate a digest now
uv run uvicorn src.main:app --reload --port 8000        # http://localhost:8000
```

Without `-d`, `run_pipeline.py` generates only the digests that are due by their `schedule`.

## Deploy (ProDesk, Tailscale only)

```bash
deploy/install.sh
```

The script clones the repo into `~/apps/ketchup`, installs dependencies, and enables two
systemd user units:

- `ketchup-web.service`: uvicorn on `127.0.0.1:8200`, published with `tailscale serve`
  at `https://<host>.<tailnet>.ts.net:8200` (tailnet only, HTTPS).
- `ketchup-digest.timer`: runs `run_pipeline.py` every hour. It fetches sources once a day
  and generates a digest when one is due (default Sunday 20:00 Europe/Prague).

Secrets: `~/.config/ketchup/env`. Database: `~/.local/share/ketchup/ketchup.db`.
Update: `git -C ~/apps/ketchup pull && ~/apps/ketchup/deploy/install.sh`.
Logs: `journalctl --user -u ketchup-web -u ketchup-digest`.

## Configuration

- `.env` / `~/.config/ketchup/env`: LLM endpoint and key, paths. See `.env.example`.
- `config.yaml`: digests, their sources, schedule and prompts.
- `prompts/`: system prompts for triage and synthesis.

### Local LLM

The LLM client speaks the OpenAI-compatible API, so a local server works without code
changes:

```bash
LLM_BASE_URL=http://localhost:11434/v1   # Ollama
LLM_MODEL=qwen3:8b
```

Set `triage_model` in `config.yaml` to the same local model, or remove it.

## Routes

| Route | What |
|---|---|
| `/` | latest digest |
| `/archive?feed=<id>` | list of digests |
| `/<id>/latest`, `/<id>/<n>` | one digest |
| `/<id>/<n>/epub` | epub download |
| `/api/digest/<id>/latest` | JSON |
| `/debug/items?days=7&source=rss` | everything fetched, with scores |

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

## Czech and local abstracts

Each digest is also stored in the languages listed under `translations` in `config.yaml`
(now `cs`); the header switch EN · CS picks one and remembers it in a cookie. Translation
uses `LLM_MODEL` unless `llm.translate_model` is set. Re-translate an issue with
`scripts/run_pipeline.py -d design --translate 3`.

Article abstracts come from a local model through Ollama (`llm.abstracts` in `config.yaml`,
default `gemma3:4b`). The binary sits in `~/.local/opt/ollama` (CPU-only: the CUDA
libraries are removed), models on `/mnt/fast/src/.ollama-models`, service
`deploy/ollama.service` (copy to `~/.config/systemd/user/`). When the server is down the
step is skipped.

Each new issue also gets the variants of the models in `llm.compare_models` (now
`gemma3:12b`), written after the issue is stored; skipped when Ollama is down. To compare
models on an older issue: `run_pipeline.py -d design --variants 3 [--model M]`. Step by step, the digest page then shows a switch
("Texts by": the same selection and headlines, summaries and abstracts by that model;
its Czech variant is that model's translation of its own English text):

    run_pipeline.py -d design --rewrite 3 --model gemma3:12b \
        --base-url http://127.0.0.1:11434/v1                            # en@gemma3:12b
    run_pipeline.py -d design --translate 3 --model gemma3:12b \
        --base-url http://127.0.0.1:11434/v1                            # cs@gemma3:12b

