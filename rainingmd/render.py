"""Markdown to HTML, off the GUI thread, and the preview pane."""
from __future__ import annotations

import html as htmllib
import re
import threading
from urllib.parse import quote

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from .links import RE_WIKI

# --------------------------------------------------------------------------- #
# Preview
# --------------------------------------------------------------------------- #
_MD = threading.local()


def _note_links():
    """[[Note]], [[Note|words]] and [[Note#Heading]] as a Python-Markdown extension.
    A real inline pattern, so code spans, fences and escapes are left alone."""
    from xml.etree.ElementTree import Element

    from markdown.extensions import Extension
    from markdown.inlinepatterns import InlineProcessor
    from markdown.util import AtomicString

    class NoteLink(InlineProcessor):
        def handleMatch(self, m, data):
            name, head, words = ((x or "").strip() for x in m.groups())
            if not (name or head):
                return None, None, None
            a = Element("a")
            a.set("class", "note")
            a.set("href", note_href(name, head))
            a.text = AtomicString(words or (f"{name}: {head}" if name and head else name or head))
            return a, m.start(0), m.end(0)

    class NoteLinks(Extension):
        def extendMarkdown(self, md):
            md.inlinePatterns.register(NoteLink(RE_WIKI.pattern, md), "note_link", 175)

    return NoteLinks()


def note_href(name: str, heading: str = "") -> str:
    return "note:" + quote(name + (f"#{heading}" if heading else ""), safe="")


_NOTE_A = re.compile(r'<a class="note" href="[^"]*">(.*?)</a>', re.DOTALL)


def without_note_links(html: str) -> str:
    """For exports: the other notes do not travel with the page, so their links
    would lead nowhere. The words stay."""
    return _NOTE_A.sub(r"\1", html)


def md_to_html(text: str) -> str:
    md = getattr(_MD, "parser", None)
    if md is None:
        # Imported on first use (keeps it off the start-up path) and built once
        # per thread: building parser + extensions is ~40% of a small render,
        # and a Markdown instance must not be shared between threads.
        import markdown as mdlib

        md = _MD.parser = mdlib.Markdown(extensions=["fenced_code", "tables", "sane_lists", "footnotes", _note_links()], output_format="html")
    out = md.reset().convert(text)
    out = re.sub(r"(?<!~)~~(?=\S)(.+?)(?<=\S)~~(?!~)", r"<s>\1</s>", out)
    out = out.replace("<li>[ ] ", "<li>\u2610 ").replace("<li>[x] ", "<li>\u2611 ").replace("<li>[X] ", "<li>\u2611 ")
    out = out.replace("<table>", '<table border="1" cellspacing="0" cellpadding="7" width="100%">')
    if "==" in out:
        out = _marks(out)
    return out


_CODE_SPANS = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>)", re.DOTALL)
_MARK = re.compile(r"(?<!=)==(?=\S)(.+?)(?<=\S)==(?!=)")


def _marks(html: str) -> str:
    """==highlight== becomes a marked span, except inside code."""
    parts = _CODE_SPANS.split(html)
    for i in range(0, len(parts), 2):  # even parts are outside code
        parts[i] = _MARK.sub(r'<span class="mark">\1</span>', parts[i])
    return "".join(parts)


def preview_css(t: Theme, base_pt: float) -> str:
    """Resolved on the GUI thread (font lookup), then handed to the worker."""
    tokens = theme_tokens(t)
    tokens.update(
        ui=css_families(UI_FONTS), read=css_families(READ_FONTS), display=css_families(DISPLAY_FONTS),
        mono=css_families(MONO_FONTS), code=f"{base_pt * 0.86:.1f}",
        body=f"{base_pt:.1f}", h1=f"{base_pt * 2.1:.1f}", h2=f"{base_pt * 1.55:.1f}", h3=f"{base_pt * 1.25:.1f}",
    )
    return PREVIEW_CSS.substitute(tokens)


def build_document(body: str, css: str, base_url: str = "") -> QTextDocument:
    doc = QTextDocument()
    if base_url:
        doc.setBaseUrl(QUrl(base_url))  # relative images resolve next to the file
    doc.setHtml(f"<html><head><style>{css}</style></head><body>{body}</body></html>")
    return doc


class RenderWorker(QObject):
    """Converts Markdown *and* lays out the rich-text document on a background
    thread. The GUI thread only swaps the finished document in, which keeps
    split view smooth on long files (about 6x less time blocked per update)."""

    done = Signal(int, str, str, object)

    def __init__(self):
        super().__init__()
        self._last = ("", "")

    @Slot(int, str, str, str)
    def render(self, seq: int, text: str, css: str, base_url: str):
        try:
            if text == self._last[0] and self._last[1]:
                html = self._last[1]
            else:
                html = md_to_html(text)
                self._last = (text, html)
        except Exception as err:  # never let a bad document kill the thread
            html = f"<pre>{htmllib.escape(str(err))}</pre>"
        doc = build_document(html, css, base_url)
        doc.moveToThread(QCoreApplication.instance().thread())
        try:
            self.done.emit(seq, text, html, doc)
        except RuntimeError:  # the window closed while this page was being built
            pass


class Preview(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenLinks(False)  # the window decides: notes open here, web pages in the browser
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

    def show_markdown(self, text: str, t: Theme, base_pt: float) -> bool:
        """Render synchronously (used by tools and as a fallback)."""
        key = (text, t.name, round(base_pt, 2))
        if key == self._key:
            return False
        self.show_html(key, md_to_html(text), t, base_pt)
        return True

    def show_html(self, key, body: str, t: Theme, base_pt: float):
        """Build and show a page on the GUI thread (small pages, tools)."""
        self.show_document(key, build_document(body, preview_css(t, base_pt)))

    def show_document(self, key, doc: QTextDocument):
        """Swap in a finished document, keeping the reader where they were."""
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
