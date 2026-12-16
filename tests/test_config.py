from pathlib import Path

import pytest

from src.config import ROOT, AppSettings, load_digest_configs


def test_app_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("DATABASE_PATH", "data/test.db")

    settings = AppSettings()
    assert settings.llm_api_key == "sk-test-key"
    assert settings.llm_model == "gpt-4o-mini"
    assert settings.llm_base_url == "http://localhost:11434/v1"
    assert settings.database_path == ROOT / "data/test.db"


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
    assert "test-digest" in configs
    digest = configs["test-digest"]
    assert digest.name == "Test Digest"
    assert digest.language == "en"
    assert digest.max_items == 10
    assert digest.sources.hackernews.min_points == 10
    assert len(digest.sources.rss.feeds) == 1


def test_load_digest_configs_missing_file():
    with pytest.raises(FileNotFoundError):
        load_digest_configs(Path("/nonexistent/config.yaml"))


def test_repo_config_is_valid():
    from src.config import ROOT, resolve_path

    configs = load_digest_configs(ROOT / "config.yaml")
    assert configs
    for cfg in configs.values():
        assert resolve_path(cfg.llm.system_prompt_file).exists()
        if cfg.llm.triage_prompt_file:
            assert resolve_path(cfg.llm.triage_prompt_file).exists()
