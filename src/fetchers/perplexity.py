"""Perplexity-powered news fetcher — fills gaps that RSS/HN miss."""

import json
import logging
from datetime import UTC, datetime

import httpx

from src.fetchers.base import BaseFetcher
from src.models import RawItem

logger = logging.getLogger(__name__)

PERPLEXITY_URL = "https://api.perplexity.ai/chat/completions"

_SYSTEM_PROMPT = """\
You are a news researcher. Return ONLY a valid JSON object — no prose, no markdown.

Schema:
{
  "items": [
    {
      "title": "Article or announcement title",
      "url": "Direct URL to the original article or announcement page",
      "source": "Publication name (e.g. The Verge, Figma Blog, TechCrunch)",
      "summary": "2-3 sentence summary of what happened and why it matters",
      "published_date": "YYYY-MM-DD if known, else null"
    }
  ]
}

Rules:
- Only include items from the past 7 days
- URL must be the direct article URL, not a search result
- Do not fabricate URLs — only use URLs you are certain exist
- If you are unsure of the exact URL, omit that item
- Return 5-10 items maximum
"""


class PerplexityFetcher(BaseFetcher):
    def __init__(self, api_key: str, queries: list[str],
                 model: str = "sonar", max_items_per_query: int = 8):
        self.api_key = api_key
        self.queries = queries
        self.model = model
        self.max_items_per_query = max_items_per_query

    async def fetch(self, since: datetime) -> list[RawItem]:
        if not self.api_key:
            logger.warning("Perplexity: no API key configured, skipping")
            return []

        since_str = since.strftime("%B %d, %Y")
        all_items: list[RawItem] = []
        seen_urls: set[str] = set()

        async with httpx.AsyncClient(timeout=30.0) as client:
            for query in self.queries:
                items = await self._run_query(client, query, since_str, seen_urls)
                all_items.extend(items)

        logger.info("Perplexity: fetched %d items from %d queries", len(all_items), len(self.queries))
        return all_items

    async def _run_query(
        self, client: httpx.AsyncClient, query: str, since_str: str, seen_urls: set[str]
    ) -> list[RawItem]:
        user_prompt = (
            f"Find the most important news about: {query}\n"
            f"Only include items published after {since_str}.\n"
            f"Return at most {self.max_items_per_query} items."
        )

        try:
            response = await client.post(
                PERPLEXITY_URL,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.1,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Perplexity query '%s' failed: %s", query, e)
            return []

        data = response.json()
        raw_content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        citations: list[str] = data.get("citations", [])

        items = self._parse_response(raw_content, citations, query, seen_urls)
        logger.info("Perplexity query '%s': %d items", query, len(items))
        return items

    def _parse_response(
        self, content: str, citations: list[str], query: str, seen_urls: set[str]
    ) -> list[RawItem]:
        # Strip markdown code fences if present
        text = content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            # Fallback: build items from citations array alone
            logger.warning("Perplexity: JSON parse failed for query '%s', using citations", query)
            return self._items_from_citations(citations, query, seen_urls)

        raw_items = parsed.get("items", [])
        result: list[RawItem] = []

        for entry in raw_items:
            url = (entry.get("url") or "").strip()
            title = (entry.get("title") or "").strip()

            if not url or not title:
                continue
            if url in seen_urls:
                continue

            # Basic sanity check — must look like a real URL
            if not url.startswith("http"):
                continue

            seen_urls.add(url)

            pub_date: datetime | None = None
            if entry.get("published_date"):
                try:
                    pub_date = datetime.strptime(entry["published_date"], "%Y-%m-%d").replace(tzinfo=UTC)
                except ValueError:
                    pass

            result.append(RawItem(
                source_type="perplexity",
                source_name=entry.get("source") or "Perplexity search",
                external_id=url,
                url=url,
                title=title,
                score=None,
                comment_count=None,
                published_at=pub_date,
                snippet=entry.get("summary"),
            ))

        return result

    def _items_from_citations(
        self, citations: list[str], query: str, seen_urls: set[str]
    ) -> list[RawItem]:
        result = []
        for url in citations:
            if url in seen_urls:
                continue
            seen_urls.add(url)
            result.append(RawItem(
                source_type="perplexity",
                source_name="Perplexity search",
                external_id=url,
                url=url,
                title=url,  # title unknown — triage will handle
                score=None,
                comment_count=None,
            ))
        return result
