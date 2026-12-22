"""Short abstracts of article text by a local model (Ollama, OpenAI-compatible API).

Runs on CPU, one article at a time, so it is limited to the best candidates and the
result is stored in items.abstract and reused. If the server is not running (e.g. its
disk is not mounted), the step is skipped and the digest is built without abstracts.
"""

import json
import logging
import re
import time

import httpx
from openai import APIConnectionError, APIError, AsyncOpenAI

from src.config import AbstractsConfig
from src.db.database import Database
from src.models import RawItem
from src.processing.llm import load_prompt
from src.processing.url_normalizer import normalize_url

logger = logging.getLogger(__name__)

INPUT_CHARS = 6000  # ~1,500 tokens: prompt processing on CPU runs ~60 tokens/s
MIN_ABSTRACT_CHARS = 80


async def server_up(base_url: str) -> bool:
    root = base_url.removesuffix("/").removesuffix("/v1")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            return (await client.get(root)).status_code == 200
    except httpx.HTTPError:
        return False


# "Here's a 2-3 sentence abstract of the article for a UX designer:" and the like
_PREAMBLE = re.compile(r"^(here(?:'|’)?s|here is|sure[,!]?)[^:\n]{0,120}:\s*", re.IGNORECASE)


def available_memory_gb() -> float:
    """MemAvailable from /proc/meminfo, in GB; infinity where it cannot be read."""
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1024**2
    except OSError:
        pass
    return float("inf")


async def loaded_models_gb(base_url: str) -> float:
    """Memory held by models Ollama has loaded (freed when it switches models)."""
    root = base_url.removesuffix("/").removesuffix("/v1")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            models = (await client.get(f"{root}/api/ps")).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return 0.0
    return sum(m.get("size", 0) for m in models) / 1024**3


def _clean(text: str) -> str:
    text = re.sub(r"[*_#`]+", "", text)  # small models add markdown despite the prompt
    text = re.sub(r"\s+", " ", text).strip()
    return _PREAMBLE.sub("", text)


def local_client(base_url: str, timeout: float) -> AsyncOpenAI:
    """OpenAI client for Ollama that unloads the model after every answer.

    llama-server keeps a prompt cache of up to 8 GB in RAM and Ollama cannot limit it; on
    16 GB with no swap a long run of gemma3:12b grew from 8.5 to 10.8 GB and was OOM-killed.
    Unloading drops the cache; reloading from the page cache costs ~10-20 s a request.
    """
    root = base_url.removesuffix("/").removesuffix("/v1")

    async def unload(response: httpx.Response) -> None:
        try:
            model = json.loads(response.request.content or b"{}").get("model")
        except ValueError:
            return
        if model:
            try:
                async with httpx.AsyncClient(timeout=30.0) as c:
                    await c.post(f"{root}/api/generate", json={"model": model, "keep_alive": 0})
            except httpx.HTTPError as e:
                logger.debug("Unload of %s failed: %s", model, e)

    http = httpx.AsyncClient(timeout=timeout, event_hooks={"response": [unload]})
    return AsyncOpenAI(base_url=base_url, api_key="ollama", timeout=timeout, http_client=http)


def make_local_client(config: AbstractsConfig) -> AsyncOpenAI:
    return local_client(config.base_url, config.timeout)


async def abstract_for(client: AsyncOpenAI, config: AbstractsConfig, item: RawItem) -> str | None:
    """One abstract, not stored. Raises APIConnectionError when the server is gone."""
    try:
        resp = await client.chat.completions.create(
            model=config.model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": load_prompt(config.prompt_file)},
                {"role": "user", "content": f"Title: {item.title}\n\n{item.content[:INPUT_CHARS]}"},
            ],
        )
    except APIConnectionError:
        raise
    except APIError as e:
        logger.warning("Abstracts: failed for %s: %s", item.url, e)
        return None
    text = _clean(resp.choices[0].message.content or "")
    return text if len(text) >= MIN_ABSTRACT_CHARS else None


async def add_abstracts(items: list[RawItem], db: Database, config: AbstractsConfig) -> None:
    """Fill item.abstract in place for items with article text, best first."""
    todo = [it for it in items if it.content and not it.abstract]
    if not todo:
        return

    urls = [normalize_url(it.url) for it in todo]
    rows = await db.execute_fetchall(
        f"SELECT normalized_url, abstract FROM items WHERE abstract IS NOT NULL "
        f"AND normalized_url IN ({','.join('?' * len(urls))})",
        tuple(urls),
    )
    stored = {r["normalized_url"]: r["abstract"] for r in rows}
    missing = []
    for it, url in zip(todo, urls, strict=True):
        if url in stored:
            it.abstract = stored[url]
        else:
            missing.append((it, url))
    missing = missing[: config.max_items]
    if not missing:
        logger.info("Abstracts: %d from DB", len(stored))
        return
    if not await server_up(config.base_url):
        logger.warning("Abstracts: local LLM at %s not reachable, skipping", config.base_url)
        return

    client = make_local_client(config)
    started = time.monotonic()
    done = 0
    for it, url in missing:
        try:
            text = await abstract_for(client, config, it)
        except APIConnectionError as e:
            logger.warning("Abstracts: server went away (%s), stopping", e)
            break
        if not text:
            continue
        it.abstract = text
        done += 1
        await db.execute("UPDATE items SET abstract = ? WHERE normalized_url = ?", (text, url))
    logger.info(
        "Abstracts: %d from DB, %d new with %s in %.0f s",
        len(stored),
        done,
        config.model,
        time.monotonic() - started,
    )
