from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import AppSettings, DigestConfig, LLMConfig, SourcesConfig, load_digest_configs


def test_app_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("REDDIT_USER_AGENT", "test/0.1")
    monkeypatch.setenv("DATABASE_PATH", "data/test.db")

    settings = AppSettings()
    assert settings.llm_api_key == "sk-test-key"
    assert settings.llm_model == "gpt-4o-mini"
    assert settings.database_path == Path("data/test.db")


def test_load_digest_configs(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
digests:
  test-digest:
    name: "Test Digest"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      reddit:
        subreddits:
          - { name: "r/test", min_score: 5 }
        fetch_limit: 50
        timeframe: "week"
      hackernews:
        min_points: 10
        hits_per_page: 50
      rss:
        feeds:
          - url: "https://example.com/feed.xml"
    llm:
      system_prompt_file: "prompts/test.md"
""")

    configs = load_digest_configs(config_file)
    assert "test-digest" in configs.digests
    digest = configs.digests["test-digest"]
    assert digest.name == "Test Digest"
    assert digest.language == "en"
    assert digest.max_items == 10
    assert len(digest.sources.reddit.subreddits) == 1
    assert digest.sources.reddit.subreddits[0].name == "r/test"
    assert digest.sources.hackernews.min_points == 10
    assert len(digest.sources.rss.feeds) == 1


def test_load_digest_configs_missing_file():
    with pytest.raises(FileNotFoundError):
        load_digest_configs(Path("/nonexistent/config.yaml"))


def test_medium_source_config_parses():
    from src.config import MediumSourceConfig, MediumFeedConfig
    config = MediumSourceConfig(
        feeds=[MediumFeedConfig(url="https://uxdesign.cc/feed", name="UX Collective")],
        max_items_per_feed=15,
        fetch_claps=False,
    )
    assert config.feeds[0].name == "UX Collective"
    assert config.max_items_per_feed == 15
    assert config.fetch_claps is False


def test_sources_config_medium_optional():
    from src.config import SourcesConfig
    config = SourcesConfig()
    assert config.medium is None


def test_load_digest_configs_returns_app_config_with_window_days_default(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
digests:
  test-digest:
    name: "Test"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      rss:
        feeds: []
    llm:
      system_prompt_file: "prompts/test.md"
""")
    app = load_digest_configs(config_file)
    assert app.window_days == 7
    assert "test-digest" in app.digests


def test_load_digest_configs_respects_window_days_override(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
window_days: 14
digests:
  test-digest:
    name: "Test"
    language: en
    schedule: "weekly:sunday:20:00"
    max_items: 10
    sources:
      rss:
        feeds: []
    llm:
      system_prompt_file: "prompts/test.md"
""")
    app = load_digest_configs(config_file)
    assert app.window_days == 14


def test_load_digest_configs_rejects_invalid_window_days(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("""
window_days: 0
digests: {}
""")
    with pytest.raises(ValidationError):
        load_digest_configs(config_file)


def test_x_source_config_parses():
    from src.config import XSourceConfig, XSearchQuery
    cfg = XSourceConfig(
        enabled=True,
        handles=["lukew", "figma"],
        searches=[
            XSearchQuery(query="design tool", min_faves=10),
            XSearchQuery(query='"design skills"', min_faves=3),
        ],
        max_tweets_per_handle=15,
        max_tweets_per_search=30,
        digest_section_size=10,
    )
    assert cfg.enabled is True
    assert cfg.handles == ["lukew", "figma"]
    assert cfg.searches[0].min_faves == 10
    assert cfg.digest_section_size == 10


def test_x_source_config_defaults_disabled():
    from src.config import XSourceConfig
    cfg = XSourceConfig()
    assert cfg.enabled is False
    assert cfg.handles == []
    assert cfg.searches == []


def test_sources_config_x_optional():
    from src.config import SourcesConfig
    assert SourcesConfig().x is None


def test_digest_config_window_days_override():
    cfg = DigestConfig(
        name="t",
        language="en",
        schedule="weekly:sunday:20:00",
        window_days=30,
        sources=SourcesConfig(),
        llm=LLMConfig(system_prompt_file="x.md"),
    )
    assert cfg.window_days == 30


def test_digest_config_window_days_defaults_none():
    cfg = DigestConfig(
        name="t",
        language="en",
        schedule="weekly:sunday:20:00",
        sources=SourcesConfig(),
        llm=LLMConfig(system_prompt_file="x.md"),
    )
    assert cfg.window_days is None
