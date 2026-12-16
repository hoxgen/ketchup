import httpx
import pytest
import respx

from src.db.database import Database
from src.models import RawItem
from src.processing.aggregator import aggregate
from src.processing.fulltext import enrich_with_fulltext, html_to_text, is_scrapeable

ARTICLE = (
    "<html><body><article><h1>Title</h1>"
    + "<p>Real paragraph of text. </p>" * 60
    + "</article></body></html>"
)


def _item(url: str, **kw) -> RawItem:
    return RawItem(source_type="rss", source_name="Blog", external_id=url, url=url, title="T", **kw)


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "t.db")
    await database.initialize()
    yield database
    await database.close()


def test_html_to_text():
    assert html_to_text("<p>Hello <b>world</b></p>\n<p>again</p>") == "Hello world again"
    assert html_to_text("") == ""


def test_social_and_discussion_hosts_are_skipped():
    assert is_scrapeable(_item("https://blog.example.com/post"))
    for url in (
        "https://x.com/a/status/1",
        "https://news.ycombinator.com/item?id=1",
        "https://www.reddit.com/r/x",
        "https://news.google.com/rss/articles/abc",
    ):
        assert not is_scrapeable(_item(url))


@respx.mock
async def test_scrapes_article_and_stores_it(db):
    url = "https://blog.example.com/post"
    respx.get("https://blog.example.com/robots.txt").mock(return_value=httpx.Response(404))
    respx.get(url).mock(
        return_value=httpx.Response(200, text=ARTICLE, headers={"content-type": "text/html"})
    )
    [item] = await aggregate([_item(url)], db)

    await enrich_with_fulltext([item], db, "test-agent")

    assert "Real paragraph" in item.content
    rows = await db.execute_fetchall("SELECT content FROM items")
    assert "Real paragraph" in rows[0]["content"]

    # Second run reuses the stored text without a request.
    respx.reset()
    again = _item(url)
    await enrich_with_fulltext([again], db, "test-agent")
    assert again.content == item.content


@respx.mock
async def test_respects_robots_and_ignores_challenge_pages(db):
    respx.get("https://private.example.com/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nDisallow: /")
    )
    respx.get("https://cf.example.com/robots.txt").mock(return_value=httpx.Response(404))
    challenge = (
        "<html><body><p>This website is using a security service to protect itself from online attacks.</p>"
        + "<p>filler text here </p>" * 50
        + "</body></html>"
    )
    respx.get("https://cf.example.com/a").mock(
        return_value=httpx.Response(200, text=challenge, headers={"content-type": "text/html"})
    )
    blocked = _item("https://private.example.com/a")
    cf = _item("https://cf.example.com/a")

    await enrich_with_fulltext([blocked, cf], db, "test-agent")

    assert blocked.content is None
    assert cf.content is None
    assert not respx.calls.last.request.url.host == "private.example.com"


async def test_feed_content_is_kept_and_not_scraped(db):
    item = _item("https://blog.example.com/x", content="already have the text")
    await enrich_with_fulltext([item], db, "test-agent")  # no network mocked: must not fetch
    assert item.content == "already have the text"


async def test_old_database_gets_content_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE items (id INTEGER PRIMARY KEY, source_id INTEGER, external_id TEXT, url TEXT, "
        "normalized_url TEXT, title TEXT, score INTEGER, comment_count INTEGER, author TEXT, "
        "published_at DATETIME, fetched_at DATETIME, snippet TEXT, metadata TEXT)"
    )
    con.commit()
    con.close()

    database = Database(path)
    await database.initialize()
    cols = await database.execute_fetchall("PRAGMA table_info(items)")
    await database.close()
    assert "content" in {c["name"] for c in cols}


def test_content_signal_ai_input_no_is_respected():
    from src.processing.fulltext import _forbids_ai_input

    assert _forbids_ai_input("User-Agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /")
    assert not _forbids_ai_input("User-Agent: *\nContent-Signal: search=yes, ai-train=no\nAllow: /")
    assert not _forbids_ai_input("# ai-input: inputting content into AI models\nUser-agent: *")
