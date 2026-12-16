from src.models import (
    DigestItem,
    DigestMeta,
    DigestOutput,
    DigestSection,
    DigestSource,
    HonorableMention,
)


def _make_digest() -> DigestOutput:
    return DigestOutput(
        intro="This week was dominated by design and AI news.",
        sections=[
            DigestSection(
                title="AI & Design",
                items=[
                    DigestItem(
                        headline="Companies want three types of designers in 2026",
                        summary="The head of design at Claude named three archetypes that companies now seek.",
                        why_it_matters="Designers need to understand which archetype fits their career goals.",
                        tags=["design", "ai", "career"],
                        difficulty="quick_read",
                        sources=[
                            DigestSource(
                                platform="medium",
                                url="https://uxdesign.cc/companies-want-abc123",
                                score=160,
                                comment_count=None,
                                published_relative="2 days ago",
                            )
                        ],
                        original_url="https://uxdesign.cc/companies-want-abc123",
                    )
                ],
            )
        ],
        honorable_mentions=[
            HonorableMention(
                headline="Vibe Design is here",
                url="https://uxdesign.cc/vibe-design",
                platform="medium",
            )
        ],
        meta=DigestMeta(
            sources_processed=5,
            items_fetched=80,
            items_selected=1,
            model="gpt-4o-mini",
            generated_at="2026-04-10T18:00:00Z",
        ),
    )


def test_generate_epub_returns_bytes():
    from src.publishing.epub_generator import generate_epub

    result = generate_epub(
        digest_type="design",
        number=7,
        period_end="2026-04-10",
        digest=_make_digest(),
    )
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_generate_epub_is_valid_epub():
    """epub files are ZIP archives — start with PK magic bytes."""
    from src.publishing.epub_generator import generate_epub

    result = generate_epub(
        digest_type="design",
        number=7,
        period_end="2026-04-10",
        digest=_make_digest(),
    )
    assert result[:4] == b"PK\x03\x04"


def test_generate_epub_filename():
    from src.publishing.epub_generator import epub_filename

    assert epub_filename("design", 7) == "ketchup-design-7.epub"


def test_czech_strings_and_filename():
    from src.i18n import format_date_range
    from src.publishing.epub_generator import epub_filename

    assert epub_filename("design", 3, "cs") == "ketchup-design-3-cs.epub"
    assert epub_filename("design", 3) == "ketchup-design-3.epub"
    assert format_date_range("2026-11-30", "2026-12-07", "cs") == "30. listopadu – 7. prosince 2026"
    assert (
        format_date_range("2026-12-28", "2027-01-04", "cs") == "28. prosince 2026 – 4. ledna 2027"
    )
