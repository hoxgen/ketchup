import io
from html import escape

from ebooklib import epub

from src.i18n import STRINGS
from src.models import DigestOutput


def epub_filename(digest_type: str, number: int, language: str = "en") -> str:
    suffix = "" if language == "en" else f"-{language}"
    return f"ketchup-{digest_type}-{number}{suffix}.epub"


def _e(text: object) -> str:
    """Escape LLM-produced text and URLs for XHTML (a stray '&' breaks the whole book)."""
    return escape(str(text), quote=True)


def generate_epub(
    digest_type: str,
    number: int,
    period_end: str,
    digest: DigestOutput,
    language: str = "en",
) -> bytes:
    """Convert a DigestOutput to epub bytes."""
    book = epub.EpubBook()
    book.set_identifier(f"{digest_type}-{number}")
    book.set_title(f"Ketchup #{number} — {digest_type}")
    book.set_language(language)

    chapters: list[epub.EpubHtml] = []

    def add_chapter(title: str, file_name: str, body: str) -> None:
        ch = epub.EpubHtml(title=title, file_name=file_name, lang=language)
        ch.content = f"<html><body>{body}</body></html>"
        book.add_item(ch)
        chapters.append(ch)

    t = STRINGS.get(language, STRINGS["en"])
    meta = digest.meta
    add_chapter(
        t["intro"],
        "intro.xhtml",
        f"<h1>Ketchup #{number}</h1>"
        f"<p><em>{t['week_of']} {_e(period_end)}</em></p>"
        f"<p>{_e(digest.intro)}</p>"
        f"<p>{t['sources']}: {meta.sources_processed} · {meta.items_fetched} {t['fetched_n']} · "
        f"{meta.items_selected} {t['selected_n']} · {t['model']}: {_e(meta.model)}</p>",
    )

    for i, section in enumerate(digest.sections):
        items_html = ""
        for item in section.items:
            sources_html = " · ".join(
                f'<a href="{_e(s.url)}">{_e(s.source_name or s.platform)}</a>' for s in item.sources
            )
            items_html += (
                "<article>"
                f'<h2><a href="{_e(item.original_url)}">{_e(item.headline)}</a></h2>'
                f"<p>{_e(item.summary)}</p>"
                + (
                    f"<p><em>{t['why']}</em> {_e(item.why_it_matters)}</p>"
                    if item.why_it_matters
                    else ""
                )
                + f"<p>{sources_html}</p>"
                "</article>"
            )
        add_chapter(
            section.title, f"section-{i}.xhtml", f"<h1>{_e(section.title)}</h1>{items_html}"
        )

    if digest.honorable_mentions:
        mentions = "".join(
            f'<li><a href="{_e(m.url)}">{_e(m.headline)}</a> <em>({_e(m.platform)})</em>'
            + (f"<br>{_e(m.abstract)}" if m.abstract else "")
            + "</li>"
            for m in digest.honorable_mentions
        )
        add_chapter(
            t["mentions"],
            "mentions.xhtml",
            f"<h1>{t['mentions']}</h1><ul>{mentions}</ul>",
        )

    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", *chapters]

    buf = io.BytesIO()
    epub.write_epub(buf, book)
    return buf.getvalue()
