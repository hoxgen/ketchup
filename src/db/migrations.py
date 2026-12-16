SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER,  -- unused, kept for existing databases
    external_id TEXT,
    url TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    title TEXT NOT NULL,
    score INTEGER,
    comment_count INTEGER,
    author TEXT,
    published_at DATETIME,
    fetched_at DATETIME,
    snippet TEXT,
    content TEXT,
    abstract TEXT,
    metadata TEXT DEFAULT '{}'
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_items_normalized_url ON items(normalized_url);

CREATE TABLE IF NOT EXISTS digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_type TEXT NOT NULL,
    number INTEGER,
    period_start DATE,
    period_end DATE,
    intro TEXT,
    content TEXT,
    translations TEXT,
    llm_model TEXT,
    llm_tokens_in INTEGER,
    llm_tokens_out INTEGER,
    items_fetched INTEGER,
    items_selected INTEGER,
    published_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_digests_type_number ON digests(digest_type, number);

CREATE TABLE IF NOT EXISTS fetch_runs (
    digest_type TEXT PRIMARY KEY,
    last_run_at DATETIME NOT NULL
);
"""

# (table, column, type) added to existing databases at startup
ADDED_COLUMNS = [
    ("items", "content", "TEXT"),
    ("items", "abstract", "TEXT"),
    ("digests", "translations", "TEXT"),  # JSON {lang: DigestOutput}
]
