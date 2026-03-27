from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref_source",
}


def normalize_url(url: str) -> str:
    """Normalize URL for deduplication."""
    parsed = urlparse(url)

    # Lowercase scheme and host
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()

    # Remove trailing slashes from path
    path = parsed.path.rstrip("/")

    # Filter and sort query params
    params = parse_qs(parsed.query, keep_blank_values=True)
    filtered = {
        k: v for k, v in params.items() if k not in TRACKING_PARAMS and not k.startswith("utm_")
    }
    sorted_query = urlencode(sorted(filtered.items()), doseq=True)

    # Reconstruct
    normalized = urlunparse((scheme, netloc, path, "", sorted_query, parsed.fragment))
    return normalized
