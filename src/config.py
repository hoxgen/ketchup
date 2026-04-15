from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings


class AppSettings(BaseSettings):
    """Secrets and infrastructure settings from .env"""

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""

    reddit_user_agent: str = "ketchup/0.1"

    telegram_bot_token: str = ""
    telegram_channel_id: str = ""

    twitter_auth_token: str = ""
    twitter_ct0: str = ""

    database_path: Path = Path("data/ketchup.db")
    digest_output_dir: Path = Path("data/digests")
    host: str = "0.0.0.0"
    port: int = 8000

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


# --- Digest config models (from config.yaml) ---


class SubredditConfig(BaseModel):
    name: str
    min_score: int = 0


class RedditSourceConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    subreddits: list[SubredditConfig] = []
    fetch_limit: int = 50
    # timeframe removed — derived from AppConfig.window_days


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


class MediumFeedConfig(BaseModel):
    url: str
    name: str


class MediumSourceConfig(BaseModel):
    feeds: list[MediumFeedConfig] = []
    max_items_per_feed: int = 20
    fetch_claps: bool = True


class SourcesConfig(BaseModel):
    reddit: RedditSourceConfig = RedditSourceConfig()
    hackernews: Optional[HackerNewsSourceConfig] = None
    rss: RSSSourceConfig = RSSSourceConfig()
    medium: Optional[MediumSourceConfig] = None


class LLMConfig(BaseModel):
    system_prompt_file: str
    triage_prompt_file: Optional[str] = None
    triage_model: Optional[str] = None   # overrides AppSettings.llm_model for triage only
    triage_min_relevance: int = 3
    triage_min_pass: int = 20


class DigestConfig(BaseModel):
    name: str
    language: str
    schedule: str
    max_items: int = 12
    sources: SourcesConfig
    llm: LLMConfig


class AppConfig(BaseModel):
    """Top-level configuration loaded from config.yaml."""

    window_days: int = Field(default=7, ge=1, le=90)
    digests: dict[str, DigestConfig] = {}

    @classmethod
    def from_yaml(cls, path: Path) -> "AppConfig":
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        with open(path) as f:
            raw = yaml.safe_load(f) or {}
        return cls(**raw)


def load_digest_configs(config_path: Path) -> AppConfig:
    """Load app-level config (window_days + digests) from config.yaml."""
    return AppConfig.from_yaml(config_path)
