from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator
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
    llm_model: str = "gpt-5.5"
    llm_timeout: float = 600.0  # seconds; local models on CPU are slow

    # Reddit needs an OAuth app (script type); without it Reddit is skipped.
    reddit_user_agent: str = "ketchup/0.2 (personal news digest)"
    reddit_client_id: str = ""
    reddit_client_secret: str = ""

    # X API v2, app-only bearer token (pay-per-use); without it X is skipped.
    x_api_bearer_token: str = ""

    database_path: Path = ROOT / "data" / "ketchup.db"
    config_path: Path = ROOT / "config.yaml"
    user_agent: str = "ketchup/0.2 (personal news digest)"

    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    @field_validator("database_path", "config_path")
    @classmethod
    def _relative_to_root(cls, v: Path) -> Path:
        return v if v.is_absolute() else ROOT / v

    @property
    def data_dir(self) -> Path:
        return self.database_path.parent


# --- Digest config models (from config.yaml) ---


class SubredditConfig(BaseModel):
    name: str
    min_score: int = 0


class RedditSourceConfig(BaseModel):
    subreddits: list[SubredditConfig] = []
    fetch_limit: int = 50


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


class XSearchQuery(BaseModel):
    query: str
    min_faves: int = 10


class XSourceConfig(BaseModel):
    enabled: bool = False
    handles: list[str] = []
    searches: list[XSearchQuery] = []
    max_tweets_per_handle: int = 15
    max_tweets_per_search: int = 30
    digest_section_size: int = 10
    sleep_seconds_between_calls: float = 1.0
    cache_ttl_hours: int = 24


class BlueskySourceConfig(BaseModel):
    handles: list[str] = []
    max_posts_per_handle: int = 30
    min_likes: int = 0


class SourcesConfig(BaseModel):
    reddit: RedditSourceConfig = RedditSourceConfig()
    hackernews: HackerNewsSourceConfig | None = None
    rss: RSSSourceConfig = RSSSourceConfig()
    x: XSourceConfig | None = None
    bluesky: BlueskySourceConfig | None = None


class AbstractsConfig(BaseModel):
    """Article abstracts by a local model (Ollama). Skipped when the server is not running."""

    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "gemma3:4b"
    prompt_file: str = "prompts/abstract.md"
    max_items: int = 30  # per run; CPU-only inference takes ~30-60 s an article
    timeout: float = 300.0


class LLMConfig(BaseModel):
    system_prompt_file: str
    triage_prompt_file: str | None = None
    triage_model: str | None = None  # overrides AppSettings.llm_model for triage only
    triage_min_relevance: int = 3
    triage_min_pass: int = 20
    translate_prompt_file: str = "prompts/translate.md"
    translate_model: str | None = None  # defaults to AppSettings.llm_model
    abstracts: AbstractsConfig | None = None
    # Local models that also write each issue (en@model, cs@model) for the comparison switch.
    compare_models: list[str] = []
    # Skip the variants when less memory is free (local 12B models need ~10 GB on CPU).
    compare_min_memory_gb: float = 11.0


class DigestConfig(BaseModel):
    name: str
    language: str
    schedule: str
    description: str | None = None
    window_days: int | None = Field(default=None, ge=1, le=90)
    max_items: int = 12
    translations: list[str] = []  # extra languages of each digest, e.g. ["cs"]
    sources: SourcesConfig
    llm: LLMConfig


class AppConfig(BaseModel):
    """Top-level configuration loaded from config.yaml."""

    window_days: int = Field(default=7, ge=1, le=90)
    digests: dict[str, DigestConfig] = {}

    def window_for(self, digest_id: str) -> int:
        return self.digests[digest_id].window_days or self.window_days


def resolve_path(path: str | Path) -> Path:
    """Resolve a config-relative path (e.g. prompts/design.md) against the project root."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def load_digest_configs(config_path: Path) -> AppConfig:
    """Load app-level config (window_days + digests) from config.yaml."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path) as f:
        raw = yaml.safe_load(f) or {}
    return AppConfig(**raw)
