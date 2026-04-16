import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))


async def test_fetch_all_runs_fetch_for_each_digest(tmp_path, monkeypatch):
    """fetch_all.main() invokes fetch_for_digest for every configured digest."""
    from scripts import fetch_all

    config_yaml = tmp_path / "config.yaml"
    config_yaml.write_text(
        """
window_days: 7
digests:
  demo:
    name: Demo
    language: en
    schedule: "weekly:sunday:20:00"
    sources:
      reddit:
        subreddits:
          - { name: "r/test", min_score: 0 }
    llm:
      system_prompt_file: "prompts/design.md"
"""
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_API_KEY", "sk-test")

    with patch("scripts.fetch_all.fetch_for_digest", new=AsyncMock(return_value=[])) as mock_fetch:
        monkeypatch.setattr(sys, "argv", ["fetch_all.py"])
        await fetch_all.main()

    assert mock_fetch.call_count == 1
    _, kwargs = mock_fetch.call_args_list[0]
    # digest_id is first positional arg
    args, _ = mock_fetch.call_args_list[0]
    assert args[0] == "demo"
