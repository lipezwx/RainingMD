"""The start-up flourish: the app name written out by hand, then the page fades in."""
from __future__ import annotations

import bisect
import math

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME
from .theme import *  # noqa: F401,F403
from .chrome import rounded_path

WELCOME = """# Welcome to Raining Md

A calm place to write Markdown. Nothing here but you and the words.

## Try it in ten seconds

1. Press `Ctrl+Shift+P` once to see your page beside the text.
2. Press `Ctrl+Shift+F` for focus mode: only the paragraph you are writing stays lit.
3. Press `Ctrl+Shift+T` to switch between the dark and light page.
4. Press `F11` to hide everything but the words.
5. Type `[[` to link to another note, then `Ctrl+Shift+G` to see them all in the Nexus.

## What it does

- **Live preview**: editor, split view or full page.
- **The Nexus**: every note is a drop, every link a thread between two.
- **Smart writing**: lists and quotes continue when you press Enter.
- **Export** to a styled HTML page or a PDF, ready to share.
- **Always private**: files stay on your computer, nothing is uploaded.

> Rain is just the sky taking notes.

- [x] Open this app
- [ ] Write something you care about

Open a file with `Ctrl+O`, drop one onto the window, or just start typing.
"""
# --------------------------------------------------------------------------- #
# Welcome screen: the app name written out by hand, then the page fades in
# --------------------------------------------------------------------------- #
HAND_FONTS = [
    "Dancing Script SemiBold", "Dancing Script", "Segoe Script", "Ink Free", "Lucida Handwriting", "Brush Script MT", "Snell Roundhand",
    "Apple Chancery", "URW Chancery L", "Z003", "Dancing Script", "Comic Neue",
]


class _Stroke:
    """A polyline with cumulative lengths, so any prefix of it can be drawn fast."""

    __slots__ = ("pts", "cum", "length", "poly")

    def __init__(self, pts):
        self.pts = pts
        self.cum = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.cum.append(self.cum[-1] + math.hypot(b.x() - a.x(), b.y() - a.y()))
        self.length = self.cum[-1]
        self.poly = QPolygonF(pts)

    def draw(self, p: QPainter, upto: float) -> QPointF | None:
        """Draw the first `upto` pixels of the stroke; return the pen tip."""
        if upto >= self.length:
            p.drawPolyline(self.poly)
            return None
        i = bisect.bisect_right(self.cum, upto)
        if i <= 0:
            return self.pts[0]
        a, b = self.pts[i - 1], self.pts[min(i, len(self.pts) - 1)]
        seg = self.cum[min(i, len(self.cum) - 1)] - self.cum[i - 1]
        f = 0.0 if seg <= 0 else (upto - self.cum[i - 1]) / seg
        tip = QPointF(a.x() + (b.x() - a.x()) * f, a.y() + (b.y() - a.y()) * f)
        p.drawPolyline(QPolygonF(self.pts[:i] + [tip]))
        return tip


class WelcomeOverlay(QWidget):
    """Plays once at start-up. Click, scroll or press any key to skip."""

    MARK_MS = 700        # the drop falls into place
    WRITE_MS = 2000      # pen traces the letters
    FILL_AT, FILL_MS = 1550, 650
    LINE_AT, LINE_MS = 1700, 650   # wavy underline flourish
    TAG_AT, TAG_MS = 2050, 550
    FADE_AT, FADE_MS = 3250, 480
    TOTAL = FADE_AT + FADE_MS

    finished = Signal()

    def __init__(self, parent, theme: Theme):
        super().__init__(parent)
        self.theme = theme
        self.radius = 0.0   # bottom corners, to match a rounded window
        self.ms = 0.0
        self._strokes: list[_Stroke] = []
        self._total = 0.0
        self._fill = QPainterPath()
        self._line: _Stroke | None = None
        self._pen_w = 2.0
        self._tag_y = 0.0
        self._mark_size = 0.0
        self._mark_pos = QPointF()
        self._tag_font = make_font(UI_FONTS, 12)
        self._hint_font = make_font(UI_FONTS, 9)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(float(self.TOTAL))
        self.anim.setDuration(self.TOTAL)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._finish)

    # ---- control ----
    def start(self):
        self._build()
        self.show()
        self.raise_()
        self.setFocus()
        self.anim.start()

    def skip(self):
        if self.anim.currentTime() < self.FADE_AT:
            self.anim.setCurrentTime(self.FADE_AT)

    def _tick(self, v):
        self.ms = float(v)
        self.update()

    def _finish(self):
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def mousePressEvent(self, _e):
        self.skip()

    def wheelEvent(self, _e):
        self.skip()

    def keyPressEvent(self, _e):
        self.skip()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._build()

    # ---- geometry (rebuilt only on resize, never per frame) ----
    def _build(self):
        w, h = self.width(), self.height()
        if w < 40 or h < 40:
            return
        px = max(40, min(128, int(min(w * 0.11, h * 0.24))))
        f = QFont()
        f.setFamilies(HAND_FONTS + DISPLAY_FONTS)
        f.setPixelSize(px)
        path = QPainterPath()
        path.addText(0, 0, f, APP_NAME)
        br = path.boundingRect()
        path.translate((w - br.width()) / 2 - br.x(), h * 0.53 - br.y() - br.height() / 2)
        self._fill = path
        br = path.boundingRect()
        polys = sorted(path.toSubpathPolygons(), key=lambda q: q.boundingRect().left())
        self._strokes = [_Stroke(list(q)) for q in polys if q.size() > 1]
        self._total = sum(s.length for s in self._strokes) or 1.0
        self._pen_w = max(1.3, px / 46)
        # flourish: a gentle wave under the word, echoing the corner pattern
        y0, amp, wl = br.bottom() + px * 0.22, px * 0.045, px * 1.1
        x0, x1 = br.left() + br.width() * 0.04, br.right() - br.width() * 0.04
        n = max(2, int((x1 - x0) / 3))
        self._line = _Stroke([QPointF(x0 + (x1 - x0) * k / n, y0 + amp * math.sin(2 * math.pi * (x0 + (x1 - x0) * k / n) / wl)) for k in range(n + 1)])
        self._tag_y = y0 + px * 0.34
        # the mark sits above the name and falls into place like a raindrop
        self._mark_size = px * 1.05
        self._mark_pos = QPointF(w / 2 - self._mark_size / 2, br.top() - self._mark_size - px * 0.28)

    # ---- drawing ----
    def paintEvent(self, _e):
        t = self.theme
        ms = self.ms
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fade = 1.0 - ease_out((ms - self.FADE_AT) / self.FADE_MS)
        p.setOpacity(fade)
        if self.radius:
            p.setClipPath(rounded_path(QRectF(self.rect()), self.radius, top=False))
        p.fillRect(self.rect(), t.bg)
        if not self._strokes:
            return

        # 0. the raindrop-cat falls a short way and settles, with a ripple
        ma = ease_out(ms / self.MARK_MS)
        if ma > 0 and self._mark_size > 0:
            s = self._mark_size
            p.save()
            p.setOpacity(fade * min(1.0, ma * 1.6))
            p.translate(self._mark_pos.x(), self._mark_pos.y() - (1 - ma) * s * 0.35)
            p.scale(s / 512, s / 512)
            p.fillPath(brand_path(), t.fg)
            p.restore()
            rp = (ms - self.MARK_MS * 0.7) / 700
            if 0 < rp < 1:
                p.setOpacity(fade * (1 - rp) * 0.5)
                p.setPen(QPen(t.fg, 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                c = QPointF(self._mark_pos.x() + s / 2, self._mark_pos.y() + s * 0.98)
                p.drawEllipse(c, s * (0.3 + rp * 0.7), s * (0.06 + rp * 0.12))
            p.setOpacity(fade)

        # 1. filled letters arrive softly once the pen has done most of the work
        fa = ease_in_out((ms - self.FILL_AT) / self.FILL_MS)
        if fa > 0:
            p.setOpacity(fade * fa)
            p.fillPath(self._fill, t.fg)
            p.setOpacity(fade)

        # 2. the pen: trace each contour in reading order
        pen = QPen(t.fg, self._pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        left = ease_in_out(ms / self.WRITE_MS) * self._total
        tip = None
        for s in self._strokes:
            if left <= 0:
                break
            tip = s.draw(p, left)
            left -= s.length
        if self._line is not None:
            lp = ease_in_out((ms - self.LINE_AT) / self.LINE_MS)
            if lp > 0:
                p.setPen(QPen(t.muted, self._pen_w * 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                lt = self._line.draw(p, lp * self._line.length)
                tip = lt if lp < 1 else tip
        if tip is not None and ms < self.LINE_AT + self.LINE_MS:
            p.setPen(Qt.PenStyle.NoPen)
            glow = QColor(t.fg)
            glow.setAlphaF(0.18)
            p.setBrush(glow)
            p.drawEllipse(tip, self._pen_w * 4, self._pen_w * 4)
            p.setBrush(t.fg)
            p.drawEllipse(tip, self._pen_w * 1.3, self._pen_w * 1.3)

        # 3. tagline and hint
        ta = ease_out((ms - self.TAG_AT) / self.TAG_MS)
        if ta > 0:
            p.setOpacity(fade * ta)
            p.setPen(t.soft)
            p.setFont(self._tag_font)
            r = QRectF(0, self._tag_y + (1 - ta) * 10, self.width(), 30)
            p.drawText(r, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "A calm place to write.")
            p.setOpacity(fade * ta * 0.8)
            p.setPen(t.muted)
            p.setFont(self._hint_font)
            p.drawText(QRectF(0, self.height() - 56, self.width(), 24), Qt.AlignmentFlag.AlignCenter, "Click or press any key to start writing")
