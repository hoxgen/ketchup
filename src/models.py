from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel


@dataclass
class RawItem:
    source_type: str  # "reddit" | "hackernews" | "rss"
    source_name: str  # "r/webdev" | "Hacker News" | "Simon Willison"
    external_id: str
    url: str
    title: str
    score: int | None = None
    comment_count: int | None = None
    author: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None
    discussion_url: str | None = None
    metadata: dict = field(default_factory=dict)


class DigestSource(BaseModel):
    platform: str  # "hackernews" | "reddit" | "rss" | "medium"
    source_name: str | None = None  # e.g. "Smashing Magazine", "r/userexperience", "Hacker News"
    url: str
    score: int | None = None
    comment_count: int | None = None
    published_relative: str | None = None


class DigestItem(BaseModel):
    headline: str
    summary: str
    why_it_matters: str
    tags: list[str]
    difficulty: str  # "quick_read" | "deep_dive" | "technical" | "discussion"
    sources: list[DigestSource]
    original_url: str


class DigestSection(BaseModel):
    title: str
    items: list[DigestItem]


class HonorableMention(BaseModel):
    headline: str
    url: str
    platform: str


class TweetMetrics(BaseModel):
    likes: int = 0
    reposts: int = 0
    replies: int = 0


class TweetCard(BaseModel):
    tweet_text: str
    author_handle: str
    author_name: str
    context: str
    tweet_url: str
    metrics: TweetMetrics


class DigestMeta(BaseModel):
    sources_processed: int
    items_fetched: int
    items_selected: int
    model: str
    generated_at: str


class DigestOutput(BaseModel):
    intro: str
    sections: list[DigestSection]
    honorable_mentions: list[HonorableMention]
    voices_from_x: list[TweetCard] = []
    meta: DigestMeta
