"""Window chrome: rounded frameless corners, the hairline bars, vector icon buttons,
themed dialogs, the title bar and the decorative waves."""
from __future__ import annotations

import functools
import math
import sys

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from .motion import HoverMixin, blend

# --------------------------------------------------------------------------- #
# Rounded corners for frameless top-level windows, on every platform:
#   dwm   Windows 11 rounds the window itself (anti-aliased, with shadow)
#   alpha a compositor is running: paint a rounded, anti-aliased shape
#   mask  no compositor (bare X11): clip the window with a rounded mask
# --------------------------------------------------------------------------- #
CORNER = 14


@functools.lru_cache(maxsize=1)
def _x11_compositing() -> bool:
    try:
        import ctypes
        import ctypes.util

        # find_library needs ldconfig, which sandboxes (Flatpak) and slim
        # bundles often lack; the soname itself loads fine there.
        x = None
        for name in (ctypes.util.find_library("X11"), "libX11.so.6", "libX11.so"):
            if not name:
                continue
            try:
                x = ctypes.cdll.LoadLibrary(name)
                break
            except OSError:
                continue
        if x is None:
            return False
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


class TickMenu(RoundMenu):
    """A menu of things to tick. It stays open while you do."""

    def _tick(self) -> bool:
        a = self.activeAction()
        if a is None or not a.isEnabled() or not a.isCheckable():
            return False
        a.trigger()
        return True

    def mouseReleaseEvent(self, e):
        if not self._tick():
            super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() not in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) or not self._tick():
            super().keyPressEvent(e)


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


# Icons: Lucide (ISC licence, assets/icons; nexus.svg is our own), recoloured to the theme and drawn
# at the screen's pixel density, so they stay crisp and follow light / dark.
ICON_FILES = {
    "new": "file-plus", "open": "folder-open", "save": "save", "outline": "table-of-contents",
    "focus": "focus", "menu": "menu", "bold": "bold", "italic": "italic", "strike": "strikethrough",
    "heading": "heading", "quote": "text-quote", "list": "list", "code": "code", "link": "link",
    "highlight": "highlighter", "up": "chevron-up", "down": "chevron-down", "dismiss": "x",
    "nexus": "nexus", "sun": "sun", "moon": "moon", "view0": "pen-line", "view1": "columns-2", "view2": "book-open",
}


@functools.lru_cache(maxsize=None)
def _svg_source(name: str) -> str:
    try:
        return resource(f"icons/{name}.svg").read_text(encoding="utf-8")
    except OSError:
        return ""


@functools.lru_cache(maxsize=768)
def icon_pixmap(name: str, color: str, px: int, dpr: float, stroke: float = 1.75) -> QPixmap:
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer

    src = _svg_source(name).replace("currentColor", color).replace('stroke-width="2"', f'stroke-width="{stroke}"')
    pm = QPixmap(max(1, round(px * dpr)), max(1, round(px * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    if src:
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        QSvgRenderer(QByteArray(src.encode())).render(p, QRectF(0, 0, px, px))
        p.end()
    return pm


class IconButton(HoverMixin, QAbstractButton):
    """Flat icon button: a soft rounded wash on hover, a quiet filled state when on."""

    WINDOW_KINDS = ("min", "max", "restore", "close")

    def __init__(self, kind: str, tip: str = "", size=(36, 36), checkable=False, parent=None, icon_px: int = 18):
        super().__init__(parent)
        self.kind = kind
        self.mode = 0
        self.icon_px = icon_px
        self.theme = DARK
        self.setToolTip(native_keys(tip))
        self.setCheckable(checkable)
        self.setFixedSize(*size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def icon_name(self) -> str:
        if self.kind == "view":
            return ICON_FILES[f"view{self.mode}"]
        if self.kind == "theme":  # shows where the switch takes you
            return ICON_FILES["sun" if self.theme is DARK else "moon"]
        return ICON_FILES.get(self.kind, self.kind)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pressed, on, h = self.isDown(), self.isChecked(), self._hover
        fill, ink = None, blend(t.soft, t.fg, max(h, 1.0 if on else 0.0))
        if pressed:
            fill = t.press
        elif self.kind == "close" and h > 0:
            fill, ink = QColor(t.fg), blend(t.soft, t.bg, h)
            fill.setAlphaF(h)
        elif on:
            fill = blend(t.panel2, t.press, h)
        elif h > 0:
            fill = QColor(t.hover)
            fill.setAlphaF(h)
        if fill is not None:
            # the wash grows from 92% to full size as it fades in
            inset = 2 + (1 - h) * 1.5 if not (on or pressed) else 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            r = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
            p.drawRoundedRect(r, 10, 10)
        if self.kind in self.WINDOW_KINDS:
            p.translate((self.width() - 20) / 2, (self.height() - 20) / 2)
            self._draw_window_glyph(p, ink)
            return
        px = self.icon_px
        pm = icon_pixmap(self.icon_name(), ink.name(), px, self.devicePixelRatioF())
        p.drawPixmap(QPointF((self.width() - px) / 2, (self.height() - px) / 2), pm)

    def _draw_window_glyph(self, p: QPainter, ink: QColor):
        """Window controls stay thinner than the tool icons, as on every desktop."""
        k, P = self.kind, QPointF
        p.setPen(QPen(ink, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if k == "min":
            p.drawLine(P(5.5, 10), P(14.5, 10))
        elif k == "max":
            p.drawRoundedRect(QRectF(5.5, 5.5, 9, 9), 2, 2)
        elif k == "restore":
            p.drawRoundedRect(QRectF(5, 7.5, 7.5, 7.5), 1.8, 1.8)
            p.drawPolyline(QPolygonF([P(8, 7.5), P(8, 5), P(15, 5), P(15, 12), P(12.5, 12)]))
        elif k == "close":
            p.drawLine(P(6, 6), P(14, 14))
            p.drawLine(P(14, 6), P(6, 14))


class Divider(QWidget):
    """A short vertical hairline between groups of buttons."""

    def __init__(self, parent=None, height: int = 18):
        super().__init__(parent)
        self.theme = DARK
        self.setFixedSize(13, height)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(self.theme.line)
        x = self.width() // 2
        p.drawLine(x, 0, x, self.height())


class ThemedDialog(Rounded, QDialog):
    """Frameless message dialog in the app's own style."""

    def __init__(self, parent, theme: Theme, title: str, text: str, buttons):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self._round_setup()
        self.theme, self.key = theme, "cancel"
        self.setModal(True)
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 28, 30, 24)
        lay.setSpacing(0)
        head = QLabel(title)
        head.setFont(make_font(DISPLAY_FONTS, 16, QFont.Weight.DemiBold))
        body = QLabel(text)
        body.setWordWrap(True)
        body.setFont(make_font(UI_FONTS, 10.5))
        body.setStyleSheet(f"color:{theme.soft.name()}")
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
        self._round_paint(QPainter(self), self.theme.raised, self.theme.line)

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
        path = brand_path()
        br = path.boundingRect()
        s = min(self.width() / br.width(), self.height() / br.height())
        # centre the drop itself in the widget, not its 512 unit canvas
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(s, s)
        p.translate(-br.center())
        p.fillPath(path, self.theme.fg)


class TitleBar(Bar):
    """Files on the left, the document in the middle, view and menu on the right.
    The left and right groups get equal stretch, so the middle is truly centred.

    Every button here can be hidden, except the menu, which has all of it."""

    # name, what the menu calls it, shown until you say otherwise
    BUTTONS = (("new", "New", False), ("open", "Open", True), ("save", "Save", True), ("nexus", "Nexus", True),
               ("outline", "Outline", False), ("view", "Preview", True), ("theme", "Light or dark", False))

    asked = Signal(QPoint)  # a right click: which buttons do you want?

    def __init__(self, win: "MainWindow"):
        super().__init__("bottom", win)
        self.win = win
        self.setFixedHeight(50)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 8, 0)
        lay.setSpacing(0)

        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(2)
        wsize = (40, 34)
        self.b_min = IconButton("min", "Minimise", wsize)
        self.b_max = IconButton("max", "Maximise", wsize)
        self.b_close = IconButton("close", "Close", wsize)
        if IS_MAC:  # macOS keeps window controls on the left, close first
            for b in (self.b_close, self.b_min, self.b_max):
                ll.addWidget(b)
            ll.addSpacing(10)
        self.b_new = IconButton("new", "New document  (Ctrl+N)")
        self.b_open = IconButton("open", "Open a file  (Ctrl+O)")
        self.b_save = IconButton("save", "Save  (Ctrl+S)")
        for b in (self.b_new, self.b_open, self.b_save):
            ll.addWidget(b)
        ll.addStretch()

        # the middle: the mark and the document name, centred together
        mid = QWidget()
        mid.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        ml = QHBoxLayout(mid)
        ml.setContentsMargins(12, 0, 12, 0)
        ml.setSpacing(9)
        self.logo = BrandMark(20)
        self.title = QLabel("Untitled")
        self.title.setFont(make_font(UI_FONTS, 10.5, QFont.Weight.DemiBold))
        self.edited = QLabel("Edited")
        self.edited.setObjectName("stat")
        self.edited.hide()
        ml.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)
        ml.addWidget(self.title, 0, Qt.AlignmentFlag.AlignVCenter)
        ml.addWidget(self.edited, 0, Qt.AlignmentFlag.AlignVCenter)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(2)
        rl.addStretch()
        self.b_outline = IconButton("outline", "Outline: jump to a heading  (Ctrl+Shift+O)")
        self.b_nexus = IconButton("nexus", "Nexus: your notes and how they connect  (Ctrl+Shift+G)")
        self.b_view = IconButton("view", "Writing only  (Ctrl+Shift+P)")
        self.b_theme = IconButton("theme", "Light or dark  (Ctrl+Shift+T)")
        self.b_menu = IconButton("menu", "Menu")
        for b in (self.b_nexus, self.b_outline, self.b_view, self.b_theme, self.b_menu):
            rl.addWidget(b)
        if not IS_MAC:
            rl.addSpacing(6)
            rl.addWidget(Divider(height=20))
            rl.addSpacing(4)
            for b in (self.b_min, self.b_max, self.b_close):
                rl.addWidget(b)

        lay.addWidget(left, 1)
        lay.addWidget(mid, 0)
        lay.addWidget(right, 1)

        for name, _label, _on in self.BUTTONS:
            b = self.button(name)
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, b=b: self.asked.emit(b.mapToGlobal(pos)))
        self.b_min.clicked.connect(lambda _=False: win.showMinimized())
        self.b_max.clicked.connect(lambda _=False: win.toggle_max())
        self.b_close.clicked.connect(lambda _=False: win.close())

    def button(self, name: str) -> IconButton:
        return getattr(self, f"b_{name}")

    def contextMenuEvent(self, e):
        self.asked.emit(e.globalPos())

    def set_title(self, name: str, dirty: bool):
        self.title.setText(name)
        self.edited.setVisible(dirty and not self.title.isHidden())

    # Non-Windows fallback; on Windows the native caption hit-test handles this.
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.toggle_max()


# --------------------------------------------------------------------------- #
# The writing tools at the bottom. Docked as a strip in a normal window; when
# the window is maximised the same bar floats as a pill above the page.
# --------------------------------------------------------------------------- #
class DockBar(QWidget):
    SHADOW = 14  # room around the pill for its soft shadow
    PILL_H = 48

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = DARK
        self.floating = False
        self._shadow_key = None
        self._shadow: QPixmap | None = None
        self.row = QHBoxLayout(self)
        self.row.setSpacing(2)
        self.set_floating(False)

    def set_floating(self, on: bool):
        self.floating = on
        if on:
            m = self.SHADOW
            self.row.setContentsMargins(m + 8, m, m + 8, m)
            self.setFixedHeight(self.PILL_H + 2 * m)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        else:
            self.row.setContentsMargins(12, 0, 12, 0)
            self.setFixedHeight(46)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
        self.update()

    def pill_rect(self) -> QRectF:
        m = self.SHADOW
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def _shadow_pixmap(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), self.theme.name, dpr)
        if key != self._shadow_key or self._shadow is None:
            pm = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            base = self.pill_rect().translated(0, 3)
            steps = 10
            for i in range(steps, 0, -1):  # stacked, fading rings: a cheap soft shadow
                c = QColor(self.theme.shadow)
                c.setAlphaF(c.alphaF() * (1 - i / (steps + 1)) ** 2 * 0.32)
                p.setBrush(c)
                g = i * 1.2
                r = base.adjusted(-g, -g, g, g)
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.end()
            self._shadow, self._shadow_key = pm, key
        return self._shadow

    def paintEvent(self, _e):
        p = QPainter(self)
        t = self.theme
        if not self.floating:
            p.setPen(t.line)
            p.drawLine(0, 0, self.width(), 0)
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(0, 0, self._shadow_pixmap())
        r = self.pill_rect().adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(t.line, 1))
        p.setBrush(t.raised)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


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
