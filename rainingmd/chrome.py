"""Window chrome: rounded frameless corners, the hairline bars, vector icon buttons,
themed dialogs, the title bar and the decorative waves."""
from __future__ import annotations

import functools
import math
import sys

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME
from .theme import *  # noqa: F401,F403
from .motion import HoverMixin, blend

# --------------------------------------------------------------------------- #
# Rounded corners for frameless top-level windows, on every platform:
#   dwm   Windows 11 rounds the window itself (anti-aliased, with shadow)
#   alpha a compositor is running: paint a rounded, anti-aliased shape
#   mask  no compositor (bare X11): clip the window with a rounded mask
# --------------------------------------------------------------------------- #
CORNER = 10


@functools.lru_cache(maxsize=1)
def _x11_compositing() -> bool:
    try:
        import ctypes
        import ctypes.util

        name = ctypes.util.find_library("X11")
        if not name:
            return False
        x = ctypes.cdll.LoadLibrary(name)
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultScreen.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetSelectionOwner.restype = ctypes.c_ulong
        x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        d = x.XOpenDisplay(None)
        if not d:
            return False
        atom = x.XInternAtom(d, f"_NET_WM_CM_S{x.XDefaultScreen(d)}".encode(), 0)
        owner = x.XGetSelectionOwner(d, atom)
        x.XCloseDisplay(d)
        return bool(owner)
    except Exception:
        return False


@functools.lru_cache(maxsize=1)
def corner_mode() -> str:
    if sys.platform == "win32":
        return "dwm"
    plat = QGuiApplication.platformName()
    if plat.startswith("wayland") or plat == "cocoa":
        return "alpha"
    if plat == "xcb":
        return "alpha" if _x11_compositing() else "mask"
    return "mask"


def rounded_path(rect: QRectF, r: float, top=True, bottom=True) -> QPainterPath:
    path = QPainterPath()
    if r <= 0:
        path.addRect(rect)
        return path
    grow = QRectF(rect).adjusted(0, 0 if top else -r, 0, 0 if bottom else r)
    path.addRoundedRect(grow, r, r)
    if not (top and bottom):
        clip = QPainterPath()
        clip.addRect(rect)
        path = path.intersected(clip)
    return path


def rounded_region(w: int, h: int, r: int) -> QRegion:
    return QRegion(rounded_path(QRectF(0, 0, w, h), r).toFillPolygon().toPolygon())


class Rounded:
    """Mixin for frameless top-level widgets. Call _round_setup() in __init__,
    _round_apply() from showEvent/resizeEvent/changeEvent, and paint with _round_paint()."""

    radius = CORNER

    def _round_setup(self):
        self._corner = corner_mode()
        if self._corner == "alpha":
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def _round_r(self) -> float:
        return 0.0 if (self.isMaximized() or self.isFullScreen()) else float(self.radius)

    def _round_apply(self):
        r = self._round_r()
        if self._corner == "mask":
            if r:
                self.setMask(rounded_region(self.width(), self.height(), int(r)))
            else:
                self.clearMask()
        elif self._corner == "dwm" and self.isWindow():
            try:
                import ctypes

                pref = ctypes.c_int(2)  # DWMWCP_ROUND
                ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))
            except Exception:
                pass

    def _round_paint(self, p: QPainter, bg: QColor, line: QColor | None):
        r = self._round_r() if self._corner != "dwm" else 0.0
        if not r:
            p.fillRect(self.rect(), bg)
            if line is not None:
                p.setPen(line)
                p.drawRect(0, 0, self.width() - 1, self.height() - 1)
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = rounded_path(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r)
        p.fillPath(path, bg)
        if line is not None:
            p.setPen(QPen(line, 1))
            p.drawPath(path)


class RoundMenu(Rounded, QMenu):
    """QMenu with rounded corners that still look right without a compositor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self._corner = corner_mode()
        if self._corner in ("alpha", "dwm"):
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._corner == "mask":
            self.setMask(rounded_region(self.width(), self.height(), CORNER))

# --------------------------------------------------------------------------- #
# Small building blocks
# --------------------------------------------------------------------------- #
class Bar(QWidget):
    """A strip with a hairline on one edge."""

    def __init__(self, edge: str, parent=None):
        super().__init__(parent)
        self.edge = edge
        self.theme = DARK

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(self.theme.line)
        y = self.height() - 1 if self.edge == "bottom" else 0
        p.drawLine(0, y, self.width(), y)


class IconButton(HoverMixin, QAbstractButton):
    """Flat vector button. Glyphs are drawn in code, so they follow the theme."""

    TEXT_STYLES = {"bold": "B", "italic": "I", "strike": "S", "heading": "H", "quote": "\u201c", "code": "</>", "list": "\u2261", "link": "\u2197"}

    def __init__(self, kind: str, tip: str = "", size=(34, 34), checkable=False, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.mode = 0
        self.theme = DARK
        self.setToolTip(native_keys(tip))
        self.setCheckable(checkable)
        self.setFixedSize(*size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pressed, on, h = self.isDown(), self.isChecked(), self._hover
        fill, ink = None, blend(t.soft, t.fg, h)
        if on:
            fill, ink = t.fg, t.bg
        elif pressed:
            fill, ink = t.press, t.fg
        elif self.kind == "close" and h > 0:
            fill, ink = QColor(t.fg), blend(t.soft, t.bg, h)
            fill.setAlphaF(h)
        elif h > 0:
            fill = QColor(t.hover)
            fill.setAlphaF(h)
        if fill is not None:
            # the highlight grows from 92% to full size as it fades in
            inset = 2 + (1 - h) * 2 if not (on or pressed) else 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), 8, 8)
        if self.kind in self.TEXT_STYLES:
            self._draw_text(p, ink)
        else:
            p.translate((self.width() - 20) / 2, (self.height() - 20) / 2)
            self._draw_glyph(p, ink)

    _fonts: dict = {}

    def _font(self) -> QFont:
        f = self._fonts.get(self.kind)
        if f is None:  # built once per glyph kind, not on every repaint
            if self.kind == "code":
                f = make_font(MONO_FONTS, 9.5, QFont.Weight.DemiBold)
            else:
                f = make_font(UI_FONTS, 10.5, QFont.Weight.Bold if self.kind == "bold" else QFont.Weight.DemiBold)
                f.setItalic(self.kind == "italic")
                f.setStrikeOut(self.kind == "strike")
            self._fonts[self.kind] = f
        return f

    def _draw_text(self, p: QPainter, ink: QColor):
        p.setFont(self._font())
        p.setPen(ink)
        p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, self.TEXT_STYLES[self.kind])

    def _draw_glyph(self, p: QPainter, ink: QColor):
        k, P = self.kind, QPointF
        p.setPen(QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if k == "new":
            p.drawLine(P(10, 4.5), P(10, 15.5))
            p.drawLine(P(4.5, 10), P(15.5, 10))
        elif k == "open":
            p.drawPolygon(QPolygonF([P(3, 6), P(8, 6), P(10, 8), P(17, 8), P(17, 15), P(3, 15)]))
        elif k == "save":
            p.drawRoundedRect(QRectF(4, 4, 12, 12), 2, 2)
            p.drawPolyline(QPolygonF([P(7, 4), P(7, 8), P(13, 8), P(13, 4)]))
            p.drawRect(QRectF(7, 12, 6, 4))
        elif k == "view":
            p.drawRoundedRect(QRectF(3, 4.5, 14, 11), 2.5, 2.5)
            if self.mode == 0:
                p.drawLine(P(6.5, 8.5), P(13.5, 8.5))
                p.drawLine(P(6.5, 11.5), P(11, 11.5))
            elif self.mode == 1:
                p.drawLine(P(10, 4.5), P(10, 15.5))
                p.drawLine(P(5.5, 8.5), P(8, 8.5))
                p.drawLine(P(5.5, 11.5), P(8, 11.5))
                p.setBrush(ink)
                p.drawRect(QRectF(11.8, 7.5, 3.4, 5))
            else:
                p.setBrush(ink)
                p.drawRect(QRectF(6.5, 7.5, 7, 5))
        elif k == "focus":
            p.drawEllipse(P(10, 10), 6.5, 6.5)
            p.setBrush(ink)
            p.drawEllipse(P(10, 10), 1.9, 1.9)
        elif k == "theme":
            p.drawEllipse(P(10, 10), 6.5, 6.5)
            p.setBrush(ink)
            p.drawPie(QRectF(3.5, 3.5, 13, 13), 90 * 16, -180 * 16)
        elif k == "menu":
            for y in (6, 10, 14):
                p.drawLine(P(4, y), P(16, y))
        elif k == "min":
            p.drawLine(P(5, 10), P(15, 10))
        elif k == "max":
            p.drawRoundedRect(QRectF(5, 5, 10, 10), 1.5, 1.5)
        elif k == "restore":
            p.drawRoundedRect(QRectF(4.5, 8, 8, 8), 1.5, 1.5)
            p.drawPolyline(QPolygonF([P(8, 8), P(8, 5), P(15.5, 5), P(15.5, 12.5), P(12.5, 12.5)]))
        elif k == "close":
            p.drawLine(P(5, 5), P(15, 15))
            p.drawLine(P(15, 5), P(5, 15))
        elif k == "outline":
            for y, x0 in ((5.5, 4), (10, 7), (14.5, 7)):
                p.drawLine(P(x0, y), P(16, y))
            p.setBrush(ink)
            p.drawEllipse(P(4.2, 10), 0.9, 0.9)
            p.drawEllipse(P(4.2, 14.5), 0.9, 0.9)
        elif k == "up":
            p.drawPolyline(QPolygonF([P(5.5, 12), P(10, 7.5), P(14.5, 12)]))
        elif k == "down":
            p.drawPolyline(QPolygonF([P(5.5, 8), P(10, 12.5), P(14.5, 8)]))


class ThemedDialog(Rounded, QDialog):
    """Frameless message dialog in the app's own style."""

    def __init__(self, parent, theme: Theme, title: str, text: str, buttons):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self._round_setup()
        self.theme, self.key = theme, "cancel"
        self.setModal(True)
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 22)
        lay.setSpacing(0)
        head = QLabel(title)
        head.setFont(make_font(DISPLAY_FONTS, 17))
        body = QLabel(text)
        body.setWordWrap(True)
        body.setFont(make_font(UI_FONTS, 10.5))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        for label, key, primary in buttons:
            b = QPushButton(label)
            b.setObjectName("primary" if primary else "ghost")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setDefault(primary)
            b.clicked.connect(lambda _=False, k=key: self._done(k))
            row.addWidget(b)
        lay.addWidget(head)
        lay.addSpacing(10)
        lay.addWidget(body)
        lay.addSpacing(26)
        lay.addLayout(row)
        self.adjustSize()

    def _done(self, key: str):
        self.key = key
        self.accept()

    def showEvent(self, e):
        super().showEvent(e)
        p = self.parentWidget()
        if p:
            self.move(p.frameGeometry().center() - QPoint(self.width() // 2, self.height() // 2))
        self._round_apply()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._round_apply()

    def paintEvent(self, _e):
        self._round_paint(QPainter(self), self.theme.panel, self.theme.line)

    def ask(self) -> str:
        self.exec()
        return self.key
# --------------------------------------------------------------------------- #
# Title bar (the window chrome, in the same style as everything else)
# --------------------------------------------------------------------------- #
class BrandMark(QWidget):
    """The raindrop-cat drawn as a vector in the theme colour, crisp at any scale."""

    def __init__(self, size: int, parent=None):
        super().__init__(parent)
        self.theme = DARK
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = min(self.width(), self.height()) / 512
        p.scale(s, s)
        p.fillPath(brand_path(), self.theme.fg)


class TitleBar(Bar):
    def __init__(self, win: "MainWindow"):
        super().__init__("bottom", win)
        self.win = win
        self.setFixedHeight(52)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(0)

        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(2)
        self.logo = BrandMark(26)
        self.logo.setToolTip(APP_NAME)
        wsize = (42, 34)
        self.b_min = IconButton("min", "Minimise", wsize)
        self.b_max = IconButton("max", "Maximise", wsize)
        self.b_close = IconButton("close", "Close", wsize)
        if IS_MAC:  # macOS keeps window controls on the left, close first
            for b in (self.b_close, self.b_min, self.b_max):
                ll.addWidget(b)
            ll.addSpacing(10)
        self.b_new = IconButton("new", "New  (Ctrl+N)")
        self.b_open = IconButton("open", "Open  (Ctrl+O)")
        self.b_save = IconButton("save", "Save  (Ctrl+S)")
        ll.addWidget(self.logo)
        ll.addSpacing(12)
        for b in (self.b_new, self.b_open, self.b_save):
            ll.addWidget(b)
        ll.addStretch()

        self.title = QLabel("Untitled")
        self.title.setFont(make_font(DISPLAY_FONTS, 12.5))
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(2)
        rl.addStretch()
        self.b_outline = IconButton("outline", "Outline: jump to a heading  (Ctrl+Shift+O)")
        self.b_view = IconButton("view", "Preview: editor only  (Ctrl+Shift+P)")
        self.b_focus = IconButton("focus", "Focus mode  (Ctrl+Shift+F)", checkable=True)
        self.b_theme = IconButton("theme", "Switch light / dark  (Ctrl+Shift+T)")
        self.b_menu = IconButton("menu", "Menu")
        for b in (self.b_outline, self.b_view, self.b_focus, self.b_theme, self.b_menu):
            rl.addWidget(b)
        if not IS_MAC:
            rl.addSpacing(10)
            for b in (self.b_min, self.b_max, self.b_close):
                rl.addWidget(b)

        lay.addWidget(left, 1)
        lay.addWidget(self.title, 0)
        lay.addWidget(right, 1)

        self.b_min.clicked.connect(lambda _=False: win.showMinimized())
        self.b_max.clicked.connect(lambda _=False: win.toggle_max())
        self.b_close.clicked.connect(lambda _=False: win.close())

    def set_title(self, name: str, dirty: bool):
        self.title.setText(name + ("  \u25cf" if dirty else ""))

    # Non-Windows fallback; on Windows the native caption hit-test handles this.
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.toggle_max()


# --------------------------------------------------------------------------- #
# Decoration: low-opacity waves in the lower-right corner
# --------------------------------------------------------------------------- #
class WaveOverlay(QWidget):
    """A few soft wave lines that fade out toward the top-left. Rendered once
    into a cached pixmap per size/theme, so a repaint is a single blit."""

    LINES = 7

    def __init__(self, parent):
        super().__init__(parent)
        self.theme = DARK
        self._pix: QPixmap | None = None
        self._key = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, t: Theme):
        self.theme = t
        self.update()

    def place(self, area: QRect):
        """Anchor to the bottom-right corner of `area` (parent coordinates)."""
        w = int(min(460, max(220, area.width() * 0.42)))
        h = int(min(230, max(120, area.height() * 0.34)))
        self.setGeometry(area.right() + 1 - w, area.bottom() + 1 - h, w, h)

    def _render(self, w: int, h: int, dpr: float) -> QPixmap:
        pm = QPixmap(max(1, round(w * dpr)), max(1, round(h * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        strength = 0.15 if self.theme is DARK else 0.13
        g = QRadialGradient(QPointF(w, h), max(w, h) * 1.05)
        for stop, a in ((0.0, strength), (0.55, strength * 0.55), (1.0, 0.0)):
            c = QColor(self.theme.fg)
            c.setAlphaF(a)
            g.setColorAt(stop, c)
        brush = QBrush(g)
        gap = h / (self.LINES + 1.2)
        for i in range(self.LINES):
            base = h - gap * (i + 0.6)
            amp = gap * (0.20 + 0.035 * i)
            wl = 150.0 + 14 * i
            phase = i * 0.9
            path = QPainterPath()
            for k, x in enumerate(range(-8, w + 9, 4)):
                y = base + amp * math.sin(2 * math.pi * x / wl + phase)
                path.moveTo(x, y) if k == 0 else path.lineTo(x, y)
            p.setPen(QPen(brush, 1.35 if i % 2 == 0 else 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
        p.end()
        return pm

    def paintEvent(self, _e):
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), self.theme.name, dpr)
        if key != self._key or self._pix is None:
            self._key = key
            self._pix = self._render(self.width(), self.height(), dpr)
        QPainter(self).drawPixmap(0, 0, self._pix)
