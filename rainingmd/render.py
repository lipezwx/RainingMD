"""Markdown to HTML to a rich-text page, built off the GUI thread; the preview
pane; and the HTML and PDF exports."""
from __future__ import annotations

import functools
import html as htmllib
import re
import threading

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403

# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
_MD = threading.local()  # a Markdown instance must not be shared between threads

# Long drafts are converted section by section (a section starts at a top-level
# "#" heading after a blank line), and each section's HTML is kept, so a
# keystroke re-converts one section instead of the whole file. Anything that
# links across sections (reference links, footnotes, raw HTML blocks) makes the
# document convert in one piece, exactly as before.
_CROSS_SECTION = re.compile(r"^ {0,3}(\[[^\]\n]+\]:|<[A-Za-z!/])|\[\^", re.M)
_FENCE = ("```", "~~~")


def _parser():
    md = getattr(_MD, "parser", None)
    if md is None:
        # Imported on first use (keeps it off the start-up path) and built once
        # per thread: building parser + extensions is ~40% of a small render.
        import markdown as mdlib

        md = _MD.parser = mdlib.Markdown(extensions=["fenced_code", "tables", "sane_lists", "footnotes"], output_format="html")
        _MD.sections = {}
    return md


def _convert(text: str) -> str:
    out = _parser().reset().convert(text)
    out = re.sub(r"(?<!~)~~(?=\S)(.+?)(?<=\S)~~(?!~)", r"<s>\1</s>", out)
    out = out.replace("<li>[ ] ", "<li>\u2610 ").replace("<li>[x] ", "<li>\u2611 ").replace("<li>[X] ", "<li>\u2611 ")
    out = out.replace("<table>", '<table border="1" cellspacing="0" cellpadding="7" width="100%">')
    if "==" in out:
        out = _marks(out)
    return out


def sections(text: str) -> list[str] | None:
    """Split before each top-level heading that follows a blank line, outside
    code fences. None when the document must be converted as a whole."""
    if _CROSS_SECTION.search(text):
        return None
    lines = text.split("\n")
    out, start, fence, blank = [], 0, "", True
    for i, line in enumerate(lines):
        mark = line.lstrip()[:3]
        if mark in _FENCE and (not fence or mark == fence):
            fence = "" if fence else mark  # only the marker that opened a fence closes it
        elif not fence and blank and i > start and line.startswith("#"):
            out.append("\n".join(lines[start:i]))
            start = i
        blank = not line.strip()
    out.append("\n".join(lines[start:]))
    return out


def md_to_html(text: str) -> str:
    _parser()
    parts = sections(text)
    if parts is None or len(parts) < 3:
        return _convert(text)
    old, new = _MD.sections, {}
    for part in parts:
        if part not in new:
            new[part] = old[part] if part in old else _convert(part)
    _MD.sections = new  # only the sections of the newest version are kept
    return "\n".join(h for h in (new[p] for p in parts) if h)


_CODE_SPANS = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>)", re.DOTALL)
_MARK = re.compile(r"(?<!=)==(?=\S)(.+?)(?<=\S)==(?!=)")


def _marks(html: str) -> str:
    """==highlight== becomes a marked span, except inside code."""
    parts = _CODE_SPANS.split(html)
    for i in range(0, len(parts), 2):  # even parts are outside code
        parts[i] = _MARK.sub(r'<span class="mark">\1</span>', parts[i])
    return "".join(parts)


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
def _css(tokens: dict, base_pt: float, **sizes) -> str:
    tokens.update(
        ui=css_families(UI_FONTS), read=css_families(READ_FONTS), display=css_families(DISPLAY_FONTS),
        mono=css_families(MONO_FONTS), code=f"{base_pt * 0.86:.1f}",
        body=f"{base_pt:.1f}", h1=f"{base_pt * 2.1:.1f}", h2=f"{base_pt * 1.55:.1f}", h3=f"{base_pt * 1.25:.1f}",
    )
    tokens.update(sizes)
    return PREVIEW_CSS.substitute(tokens)


@functools.lru_cache(maxsize=8)
def preview_css(t: Theme, base_pt: float) -> str:
    """Resolved on the GUI thread (font lookup), then handed to the worker."""
    return _css(theme_tokens(t), base_pt)


def build_document(body: str, css: str, base_url: str = "") -> QTextDocument:
    """A finished page. Laying it out is left to the preview: QTextEdit lays out
    any document it is given again (setPageSize always relayouts), and does it
    lazily, a screenful first, so the GUI thread never stalls on a long page."""
    doc = QTextDocument()
    if base_url:
        doc.setBaseUrl(QUrl(base_url))  # relative images resolve next to the file
    doc.setHtml(f"<html><head><style>{css}</style></head><body>{body}</body></html>")
    return doc


def html_page(text: str, t: Theme, title: str) -> str:
    """A standalone, styled HTML page for sharing."""
    css = EXPORT_CSS.substitute(theme_tokens(t))
    return (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{htmllib.escape(title)}</title><style>{css}</style></head>"
        f"<body><main>{md_to_html(text)}</main></body></html>"
    )


def write_pdf(path: str, text: str, title: str):
    """A4, 20 mm margins, always dark text on white paper whatever the theme."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter

    tokens = theme_tokens(LIGHT)
    tokens.update(bg="#ffffff", fg="#111111", panel="#f3f3f3", panel2="#ececec", line="#cccccc", soft="#444444", mark="#f6e3a8")
    css = _css(tokens, 11, body="11", code="9.5", h1="23", h2="17", h3="13.5")
    doc = build_document(md_to_html(text), css)
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    w.setPageMargins(QMarginsF(20, 20, 20, 20), QPageLayout.Unit.Millimeter)
    w.setTitle(title)
    doc.print_(w)


class RenderWorker(QObject):
    """Converts Markdown *and* builds the rich-text page on a background thread.
    The GUI thread only swaps the finished page in, which keeps split view
    smooth on long files."""

    done = Signal(int, object)

    @Slot(int, str, str, str)
    def render(self, seq: int, text: str, css: str, base_url: str):
        try:
            html = md_to_html(text)
        except Exception as err:  # never let a bad document kill the thread
            html = f"<pre>{htmllib.escape(str(err))}</pre>"
        doc = build_document(html, css, base_url)
        doc.moveToThread(QCoreApplication.instance().thread())
        try:
            self.done.emit(seq, doc)
        except RuntimeError:  # the window closed while this page was being built
            pass


class Preview(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenExternalLinks(True)
        self._key = None
        self._margins = None
        self.bottom_pad = 0
        self._doc: QTextDocument | None = None
        self.dispose = lambda d: d.deleteLater()  # the window hands old pages to the worker thread

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def set_bottom_pad(self, px: int):
        self.bottom_pad = px
        self._relayout()

    def _relayout(self):
        side = max(28, (self.width() - 700) // 2)
        vert = 44 if self.height() > 360 else 16
        m = (side, vert, side, vert + self.bottom_pad)
        if m != self._margins:
            self._margins = m
            self.setViewportMargins(*m)

    def is_current(self, key) -> bool:
        return key == self._key

    def show_document(self, key, doc: QTextDocument):
        """Swap in a finished page, keeping the reader where they were."""
        self._key = key
        sb = self.verticalScrollBar()
        ratio = sb.value() / sb.maximum() if sb.maximum() > 0 else 0.0
        keep = sb.value()
        old = self._doc
        doc.setParent(self)
        self.setUpdatesEnabled(False)
        self.setDocument(doc)
        self._doc = doc
        sb.setValue(keep if sb.maximum() >= keep else round(ratio * sb.maximum()))
        self.setUpdatesEnabled(True)
        if old is not None:
            self.dispose(old)
