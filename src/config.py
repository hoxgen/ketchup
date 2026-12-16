from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: templates/, static/, prompts/ and config.yaml live here,
# so the app works no matter which directory it is started from.
ROOT = Path(__file__).resolve().parent.parent


class AppSettings(BaseSettings):
    """Secrets and infrastructure settings from the environment or .env."""

    # Any OpenAI-compatible endpoint: OpenAI (default), Ollama
    # (http://localhost:11434/v1), llama.cpp server, LM Studio, ...
    llm_base_url: str | None = None
    llm_api_key: str = ""
    llm_model: str = "gpt-4.1"
    llm_timeout: float = 600.0  # seconds; local models on CPU are slow

    database_path: Path = ROOT / "data" / "ketchup.db"
    config_path: Path = ROOT / "config.yaml"
    user_agent: str = "ketchup/0.2 (personal news digest)"

    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    @field_validator("database_path", "config_path")
    @classmethod
    def _relative_to_root(cls, v: Path) -> Path:
        return v if v.is_absolute() else ROOT / v


# --- Digest config models (from config.yaml) ---


class HackerNewsSearchQuery(BaseModel):
    query: str
    min_points: int = 5


class HackerNewsSourceConfig(BaseModel):
    min_points: int = 20
    hits_per_page: int = 100
    searches: list[HackerNewsSearchQuery] = []


class RSSFeedConfig(BaseModel):
    url: str
    name: str | None = None  # override feed title (useful for verbose RSS feed names)


class RSSSourceConfig(BaseModel):
    feeds: list[RSSFeedConfig] = []


class SourcesConfig(BaseModel):
    hackernews: HackerNewsSourceConfig | None = None
    rss: RSSSourceConfig = RSSSourceConfig()


class LLMConfig(BaseModel):
    system_prompt_file: str
    triage_prompt_file: str | None = None
    triage_model: str | None = None  # overrides AppSettings.llm_model for triage only
    triage_min_relevance: int = 3
    triage_min_pass: int = 20


class DigestConfig(BaseModel):
    name: str
    language: str
    schedule: str
    max_items: int = 12
    sources: SourcesConfig
    llm: LLMConfig


def resolve_path(path: str | Path) -> Path:
    """Resolve a config-relative path (e.g. prompts/design.md) against the project root."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def load_digest_configs(config_path: Path) -> dict[str, DigestConfig]:
    """Load digest definitions from config.yaml."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path) as f:
        raw = yaml.safe_load(f) or {}

    return {
        digest_id: DigestConfig(**digest_data)
        for digest_id, digest_data in (raw.get("digests") or {}).items()
    }
