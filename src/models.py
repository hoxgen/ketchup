from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, field_validator


@dataclass
class RawItem:
    source_type: str  # "hackernews" | "rss" | "reddit" | "x" | "bluesky"
    source_name: str  # "Hacker News" | "Simon Willison" | "r/UXDesign" | "@lukew"
    external_id: str
    url: str
    title: str
    score: int | None = None
    comment_count: int | None = None
    author: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None
    content: str | None = None  # full article text (feed or scraped), plain text
    abstract: str | None = None  # short summary of content by the local model
    discussion_url: str | None = None
    metadata: dict = field(default_factory=dict)


class DigestSource(BaseModel):
    platform: str  # "hackernews" | "rss" | "reddit" | "x" (older digests: "medium")
    source_name: str | None = None  # e.g. "Smashing Magazine", "Hacker News"
    url: str
    score: int | None = None
    comment_count: int | None = None
    published_relative: str | None = None


class DigestItem(BaseModel):
    headline: str
    summary: str
    why_it_matters: str | None = None
    tags: list[str] = []
    difficulty: str | None = None  # "quick_read" | "deep_dive" | "technical" | "discussion"
    sources: list[DigestSource] = []
    original_url: str


class DigestSection(BaseModel):
    title: str
    items: list[DigestItem]


class HonorableMention(BaseModel):
    headline: str
    url: str
    platform: str
    abstract: str | None = None  # from the local abstract model, when the article text was read


class TweetMetrics(BaseModel):
    likes: int = 0
    reposts: int = 0
    replies: int = 0


class TweetCard(BaseModel):
    tweet_text: str
    author_handle: str
    author_name: str = ""
    context: str = ""
    tweet_url: str
    metrics: TweetMetrics = TweetMetrics()
    platform: str = "x"  # "x" | "bluesky"

    @field_validator("author_handle", mode="before")
    @classmethod
    def _strip_at(cls, v: str) -> str:
        return v.lstrip("@") if isinstance(v, str) else v


class DigestMeta(BaseModel):
    # Filled in by the pipeline, not trusted from the model output.
    sources_processed: int = 0
    items_fetched: int = 0
    items_selected: int = 0
    model: str = ""
    translated_by: str | None = None  # model of this translation; None for the original
    abstracts_by: str | None = None  # local model that wrote the mention abstracts
    translation_seconds: float | None = None
    generated_at: str = ""
    items_by_source: dict[str, int] = {}
    selected_by_source: dict[str, int] = {}


class DigestOutput(BaseModel):
    intro: str
    sections: list[DigestSection]
    honorable_mentions: list[HonorableMention] = []
    voices_from_x: list[TweetCard] = []
    meta: DigestMeta = DigestMeta()
