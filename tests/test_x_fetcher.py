import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from src.fetchers.x import XFetcher, UserIDCache


@pytest.fixture
def tmp_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("src.fetchers.x.CACHE_DIR", tmp_path / "x_api")
    return tmp_path / "x_api"


@respx.mock
async def test_user_id_cache_resolves_and_persists(tmp_cache_dir):
    respx.get("https://api.twitter.com/2/users/by").mock(
        return_value=httpx.Response(200, json={
            "data": [
                {"id": "111", "username": "lukew", "name": "Luke W"},
                {"id": "222", "username": "figma", "name": "Figma"},
            ]
        })
    )
    cache = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids = await cache.resolve(client, ["lukew", "figma"], bearer_token="TOKEN")
    assert ids == {"lukew": "111", "figma": "222"}

    # Re-instantiate cache — no additional HTTP call, data comes from disk
    cache2 = UserIDCache(tmp_cache_dir / "user_ids.json")
    async with httpx.AsyncClient() as client:
        ids2 = await cache2.resolve(client, ["lukew"], bearer_token="TOKEN")
    assert ids2 == {"lukew": "111"}
    assert len(respx.calls) == 1   # second call served from cache
