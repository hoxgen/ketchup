from dataclasses import dataclass, field
from datetime import datetime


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
