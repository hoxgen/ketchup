from src.processing.url_normalizer import normalize_url


def test_basic_normalization():
    assert normalize_url("HTTPS://Example.COM/path/") == "https://example.com/path"


def test_strips_utm_params():
    url = "https://example.com/article?utm_source=twitter&utm_medium=social&id=123"
    assert normalize_url(url) == "https://example.com/article?id=123"


def test_strips_all_tracking_params():
    url = "https://example.com/page?fbclid=abc&gclid=def&ref=homepage&content=yes"
    assert normalize_url(url) == "https://example.com/page?content=yes"


def test_sorts_query_params():
    url = "https://example.com/page?z=1&a=2&m=3"
    assert normalize_url(url) == "https://example.com/page?a=2&m=3&z=1"


def test_removes_trailing_slash():
    assert normalize_url("https://example.com/path/") == "https://example.com/path"


def test_preserves_path():
    assert normalize_url("https://example.com/a/b/c") == "https://example.com/a/b/c"


def test_no_query_params():
    assert normalize_url("https://example.com/article") == "https://example.com/article"


def test_empty_query_after_stripping():
    url = "https://example.com/page?utm_source=twitter&utm_medium=social"
    assert normalize_url(url) == "https://example.com/page"


def test_github_url():
    url = "https://github.com/user/repo?tab=repositories"
    assert normalize_url(url) == "https://github.com/user/repo?tab=repositories"


def test_youtube_url():
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&utm_source=share"
    assert normalize_url(url) == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_reddit_discussion_url():
    url = "https://www.reddit.com/r/webdev/comments/abc123/title/?ref=share&ref_source=link"
    expected = "https://www.reddit.com/r/webdev/comments/abc123/title"
    assert normalize_url(url) == expected


def test_hn_url():
    url = "https://news.ycombinator.com/item?id=12345"
    assert normalize_url(url) == "https://news.ycombinator.com/item?id=12345"


def test_handles_fragment():
    url = "https://example.com/page#section"
    assert normalize_url(url) == "https://example.com/page#section"


def test_strips_mc_params():
    url = "https://example.com/page?mc_cid=abc&mc_eid=def&real=yes"
    assert normalize_url(url) == "https://example.com/page?real=yes"


def test_identical_urls_normalize_same():
    url1 = "https://Example.COM/article?utm_source=x&id=1"
    url2 = "https://example.com/article?id=1&utm_campaign=y"
    assert normalize_url(url1) == normalize_url(url2)
