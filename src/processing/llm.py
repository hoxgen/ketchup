"""Shared LLM access: one OpenAI-compatible client for OpenAI or a local server (Ollama, ...)."""

import json
import logging

from openai import AsyncOpenAI, BadRequestError
from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel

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


def _response_format(schema: type[BaseModel] | None) -> dict:
    if schema is None:
        return {"type": "json_object"}
    # Strict structured output: the model cannot drop or rename required fields.
    # Supported by OpenAI and by Ollama's OpenAI-compatible endpoint.
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema.__name__,
            "schema": to_strict_json_schema(schema),
            "strict": True,
        },
    }


async def complete_json(
    client: AsyncOpenAI,
    model: str,
    system_prompt: str,
    user_content: str,
    temperature: float,
    label: str,
    schema: type[BaseModel] | None = None,
) -> dict:
    """Send one chat request in JSON mode and return the parsed object."""
    kwargs = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "response_format": _response_format(schema),
        "temperature": temperature,
    }
    try:
        response = await client.chat.completions.create(**kwargs)
    except BadRequestError as e:
        # Reasoning models (gpt-5.x and later) accept only the default temperature.
        if "temperature" not in str(e):
            raise
        logger.info("%s: %s rejects temperature, retrying with the default", label, model)
        kwargs.pop("temperature")
        response = await client.chat.completions.create(**kwargs)

    usage = response.usage
    logger.info(
        "%s: model=%s, %d tokens in, %d tokens out",
        label,
        model,
        usage.prompt_tokens if usage else 0,
        usage.completion_tokens if usage else 0,
    )
    return json.loads(response.choices[0].message.content or "")
