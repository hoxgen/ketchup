"""Shared LLM access: one OpenAI-compatible client for OpenAI or a local server (Ollama, ...)."""

import json
import logging

from openai import AsyncOpenAI

from src.config import AppSettings, resolve_path

logger = logging.getLogger(__name__)


def make_client(settings: AppSettings) -> AsyncOpenAI:
    # Local servers ignore the key, but the SDK requires a non-empty one.
    return AsyncOpenAI(
        api_key=settings.llm_api_key or "not-needed",
        base_url=settings.llm_base_url or None,
        timeout=settings.llm_timeout,
    )


def load_prompt(prompt_file: str) -> str:
    path = resolve_path(prompt_file)
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text()


async def complete_json(
    client: AsyncOpenAI,
    model: str,
    system_prompt: str,
    user_content: str,
    temperature: float,
    label: str,
) -> dict:
    """Send one chat request in JSON mode and return the parsed object."""
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_object"},
        temperature=temperature,
    )
    usage = response.usage
    logger.info(
        "%s: model=%s, %d tokens in, %d tokens out",
        label,
        model,
        usage.prompt_tokens if usage else 0,
        usage.completion_tokens if usage else 0,
    )
    return json.loads(response.choices[0].message.content or "")
