import os
import tempfile

from ebooklib import epub

from src.models import DigestOutput


def epub_filename(digest_type: str, number: int) -> str:
    return f"ketchup-{digest_type}-{number}.epub"


def generate_epub(
    digest_type: str,
    number: int,
    period_end: str,
    digest: DigestOutput,
) -> bytes:
    """Convert a DigestOutput to epub bytes."""
    book = epub.EpubBook()
    book.set_identifier(f"{digest_type}-{number}")
    book.set_title(f"Ketchup #{number} — {digest_type}")
    book.set_language("en")

    chapters: list[epub.EpubHtml] = []

    # Chapter 0: Introduction
    intro_ch = epub.EpubHtml(title="Introduction", file_name="intro.xhtml", lang="en")
    intro_ch.content = (
        f"<html><body>"
        f"<h1>Ketchup #{number}</h1>"
        f"<p><em>Week of {period_end}</em></p>"
        f"<p>{digest.intro}</p>"
        f"<p>Sources: {digest.meta.sources_processed} · "
        f"Items fetched: {digest.meta.items_fetched} · "
        f"Selected: {digest.meta.items_selected} · "
        f"Model: {digest.meta.model}</p>"
        f"</body></html>"
    )
    book.add_item(intro_ch)
    chapters.append(intro_ch)

    # One chapter per section
    for i, section in enumerate(digest.sections):
        items_html = ""
        for item in section.items:
            sources_parts = []
            for s in item.sources:
                score_str = f" ({s.score} claps)" if s.score else ""
                sources_parts.append(f'<a href="{s.url}">{s.platform}{score_str}</a>')
            sources_html = " · ".join(sources_parts)

            items_html += (
                f"<article style='margin-bottom:2em;'>"
                f"<h2><a href='{item.original_url}'>{item.headline}</a></h2>"
                f"<p>{item.summary}</p>"
                f"<p><em>Why it matters:</em> {item.why_it_matters}</p>"
                f"<p>{sources_html}</p>"
                f"</article>"
            )

        ch = epub.EpubHtml(title=section.title, file_name=f"section-{i}.xhtml", lang="en")
        ch.content = f"<html><body><h1>{section.title}</h1>{items_html}</body></html>"
        book.add_item(ch)
        chapters.append(ch)

    # Honorable Mentions chapter
    if digest.honorable_mentions:
        mentions_html = "<ul>" + "".join(
            f'<li><a href="{m.url}">{m.headline}</a> <em>({m.platform})</em></li>'
            for m in digest.honorable_mentions
        ) + "</ul>"
        mentions_ch = epub.EpubHtml(
            title="Honorable Mentions", file_name="mentions.xhtml", lang="en"
        )
        mentions_ch.content = (
            f"<html><body><h1>Honorable Mentions</h1>{mentions_html}</body></html>"
        )
        book.add_item(mentions_ch)
        chapters.append(mentions_ch)

    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + chapters

    # Write to temp file and read back as bytes
    with tempfile.NamedTemporaryFile(suffix=".epub", delete=False) as f:
        tmp_path = f.name
    try:
        epub.write_epub(tmp_path, book)
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        os.unlink(tmp_path)
