"""Window chrome: rounded frameless windows, the hairline bars, vector icon buttons,
themed dialogs, the title bar, the writing dock and the decorative waves."""
from __future__ import annotations

import functools
import math
import sys

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from . import motion
from .motion import HoverMixin, blend

# --------------------------------------------------------------------------- #
# Rounded corners for frameless top-level windows, on every platform:
#   dwm   Windows 11 rounds the window itself (anti-aliased, with shadow)
#   alpha a compositor is running: paint a rounded, anti-aliased shape
#   mask  no compositor (bare X11): clip the window with a rounded mask
# --------------------------------------------------------------------------- #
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


def is_flat(w: QWidget) -> bool:
    """Maximised and full-screen windows meet the screen edge: no corners, no border."""
    return w.isMaximized() or w.isFullScreen()


class Rounded:
    """Mixin for frameless top-level widgets. Call _round_setup() in __init__,
    _round_apply() from showEvent/resizeEvent/changeEvent, and paint with _round_paint()."""

    radius = R_SURFACE

    def _round_setup(self):
        self._corner = corner_mode()
        if self._corner == "alpha":
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def _round_r(self) -> float:
        return 0.0 if is_flat(self) else float(self.radius)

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
            self.setMask(rounded_region(self.width(), self.height(), R_SURFACE))

    def popup_above(self, anchor: QWidget, gap: int = 8):
        """Open centred above `anchor` (the dock sits at the bottom of the window)."""
        size = self.sizeHint()
        top = anchor.mapToGlobal(QPoint(anchor.width() // 2, 0))
        self.exec(QPoint(top.x() - size.width() // 2, top.y() - size.height() - gap))


# --------------------------------------------------------------------------- #
# Frameless window plumbing: resize edges everywhere, and on Windows a real
# caption area (Aero Snap, shake, drag-to-maximise) from WM_NCHITTEST.
# --------------------------------------------------------------------------- #
_E = Qt.Edge
_EDGE_CURSOR = {
    _E.LeftEdge.value: Qt.CursorShape.SizeHorCursor, _E.RightEdge.value: Qt.CursorShape.SizeHorCursor,
    _E.TopEdge.value: Qt.CursorShape.SizeVerCursor, _E.BottomEdge.value: Qt.CursorShape.SizeVerCursor,
    (_E.TopEdge | _E.LeftEdge).value: Qt.CursorShape.SizeFDiagCursor, (_E.BottomEdge | _E.RightEdge).value: Qt.CursorShape.SizeFDiagCursor,
    (_E.TopEdge | _E.RightEdge).value: Qt.CursorShape.SizeBDiagCursor, (_E.BottomEdge | _E.LeftEdge).value: Qt.CursorShape.SizeBDiagCursor,
}
# WM_NCHITTEST answers for the same edges (HTLEFT ... HTBOTTOMRIGHT)
_EDGE_HIT = {
    _E.LeftEdge.value: 10, _E.RightEdge.value: 11, _E.TopEdge.value: 12, (_E.TopEdge | _E.LeftEdge).value: 13,
    (_E.TopEdge | _E.RightEdge).value: 14, _E.BottomEdge.value: 15, (_E.BottomEdge | _E.LeftEdge).value: 16,
    (_E.BottomEdge | _E.RightEdge).value: 17,
}
HTCAPTION = 2


class Frameless:
    """Mixin for the main window. Windows gets native resize edges from the hit
    test; elsewhere the window manager is asked to resize via startSystemResize."""

    EDGE = 1 if IS_WIN else 5  # layout margin that doubles as the resize border
    caption: QWidget | None = None  # the title bar, for the Windows hit test

    def _edges_at(self, pt: QPoint, border: int) -> int:
        if is_flat(self):
            return 0
        w, h, edges = self.width(), self.height(), 0
        if pt.x() < border:
            edges |= _E.LeftEdge.value
        elif pt.x() >= w - border:
            edges |= _E.RightEdge.value
        if pt.y() < border:
            edges |= _E.TopEdge.value
        elif pt.y() >= h - border:
            edges |= _E.BottomEdge.value
        return edges

    def mouseMoveEvent(self, e):
        edges = 0 if IS_WIN else self._edges_at(e.position().toPoint(), self.EDGE + 3)
        if edges:
            self.setCursor(_EDGE_CURSOR[edges])
        else:
            self.unsetCursor()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        edges = 0 if IS_WIN else self._edges_at(e.position().toPoint(), self.EDGE + 3)
        if e.button() == Qt.MouseButton.LeftButton and edges and self.windowHandle():
            self.windowHandle().startSystemResize(_E(edges))
            return
        super().mousePressEvent(e)

    def leaveEvent(self, e):
        self.unsetCursor()
        super().leaveEvent(e)

    def nativeEvent(self, event_type, message):
        if IS_WIN and bytes(event_type) == b"windows_generic_MSG":
            import ctypes
            import ctypes.wintypes as wt

            msg = wt.MSG.from_address(int(message))
            if msg.message == 0x0084:  # WM_NCHITTEST
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                dpr = self.devicePixelRatioF()
                pt = self.mapFromGlobal(QPoint(round(x / dpr), round(y / dpr)))
                edges = self._edges_at(pt, 7)
                if edges:
                    return True, _EDGE_HIT[edges]
                bar = self.caption
                if bar is not None and bar.isVisible() and 0 <= pt.y() < bar.height() + 1:
                    if not isinstance(self.childAt(pt), QAbstractButton):
                        return True, HTCAPTION
        return super().nativeEvent(event_type, message)


# --------------------------------------------------------------------------- #
# Small building blocks. Everything paints from the active theme.
# --------------------------------------------------------------------------- #
class Bar(QWidget):
    """A strip with a hairline on one edge."""

    def __init__(self, edge: str, parent=None):
        super().__init__(parent)
        self.edge = edge

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(active().line)
        y = self.height() - 1 if self.edge == "bottom" else 0
        p.drawLine(0, y, self.width(), y)


# Icons: Lucide (ISC licence, assets/icons), recoloured to the theme and drawn
# at the screen's pixel density, so they stay crisp and follow light / dark.
ICON_FILES = {
    "new": "file-plus", "open": "folder-open", "save": "save", "outline": "table-of-contents",
    "focus": "focus", "menu": "menu", "bold": "bold", "italic": "italic", "strike": "strikethrough",
    "heading": "heading", "quote": "text-quote", "list": "list", "code": "code", "link": "link",
    "highlight": "highlighter", "up": "chevron-up", "down": "chevron-down", "dismiss": "x",
    "sun": "sun", "moon": "moon", "view0": "pen-line", "view1": "columns-2", "view2": "book-open",
    "lofi": "headphones", "vgm": "gamepad-2", "play": "play", "pause": "pause", "next": "skip-forward",
    "stop": "square", "volume": "volume-2", "mute": "volume-x",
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
    """Flat icon button: a soft wash on hover, a quiet filled state when on.
    `radius` None makes the wash a pill (for buttons that sit in the dock)."""

    WINDOW_KINDS = ("min", "max", "restore", "close")

    def __init__(self, kind: str, tip: str = "", size=(36, 36), checkable=False, parent=None, icon_px: int = 18, radius: float | None = R_CONTROL):
        super().__init__(parent)
        self.kind = kind
        self.mode = 0
        self.icon_px = icon_px
        self.radius = radius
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
            return ICON_FILES["sun" if active() is DARK else "moon"]
        return ICON_FILES.get(self.kind, self.kind)

    def is_on(self) -> bool:
        return self.isChecked()

    def paint_wash(self, p: QPainter) -> QColor:
        """Paint the hover / on / pressed wash and return the ink for the glyph."""
        t = active()
        pressed, on, h = self.isDown(), self.is_on(), self._hover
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
            r = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
            rad = r.height() / 2 if self.radius is None else self.radius
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(r, rad, rad)
        return ink

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = self.paint_wash(p)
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
        self.setFixedSize(13, height)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(active().line)
        x = self.width() // 2
        p.drawLine(x, 0, x, self.height())


class ThemedDialog(Rounded, QDialog):
    """Frameless message dialog in the app's own style. Esc answers "cancel"."""

    def __init__(self, parent, title: str, text: str, buttons):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self._round_setup()
        self.key = "cancel"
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
        body.setStyleSheet(f"color:{active().soft.name()}")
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
        t = active()
        self._round_paint(QPainter(self), t.raised, t.line)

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
        p.fillPath(path, active().fg)


class TitleBar(Bar):
    """Files on the left, the document in the middle, view and menu on the right.
    The left and right groups get equal stretch, so the middle is truly centred."""

    def __init__(self, win: QWidget):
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
        for w in (self.logo, self.title, self.edited):
            ml.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(2)
        rl.addStretch()
        self.b_outline = IconButton("outline", "Outline: jump to a heading  (Ctrl+Shift+O)")
        self.b_view = IconButton("view", "Writing only  (Ctrl+Shift+P)")
        self.b_theme = IconButton("theme", "Light or dark  (Ctrl+Shift+T)")
        self.b_menu = IconButton("menu", "Menu")
        for b in (self.b_outline, self.b_view, self.b_theme, self.b_menu):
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

        self.b_min.clicked.connect(lambda _=False: win.showMinimized())
        self.b_max.clicked.connect(lambda _=False: win.toggle_max())
        self.b_close.clicked.connect(lambda _=False: win.close())

    def set_title(self, name: str, dirty: bool):
        self.title.setText(name)
        self.edited.setVisible(dirty and not self.title.isHidden())

    def set_maximised(self, on: bool):
        self.b_max.kind = "restore" if on else "max"
        self.b_max.setToolTip("Restore" if on else "Maximise")
        self.b_max.update()

    # Non-Windows fallback; on Windows the native caption hit-test handles this.
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.toggle_max()


# --------------------------------------------------------------------------- #
# The writing dock. It floats as a pill over the bottom of the page in every
# window state (or docks as a strip, if the writer prefers), and steps back
# to the periphery while they type, returning the moment the mouse moves.
# --------------------------------------------------------------------------- #
class DockBar(QWidget):
    SHADOW = 14   # room around the pill for its soft shadow
    PILL_H = 48
    DOCK_H = 46
    GAP = 10      # between the pill and the bottom of the page
    REST = 0.18   # how present the pill stays while the writer types

    def __init__(self, parent=None):
        super().__init__(parent)
        self.floating = False
        self.presence = 1.0
        self._fx: QGraphicsOpacityEffect | None = None
        self._fade_anim = None
        self._shadow_key = None
        self._shadow: QPixmap | None = None
        self.row = QHBoxLayout(self)
        self.row.setSpacing(2)
        self.set_floating(False)

    def set_floating(self, on: bool):
        self.floating = on
        self.wake(animate=False)
        if on:
            m = self.SHADOW
            self.row.setContentsMargins(m + 7, m, m + 7, m)
            self.setFixedHeight(self.PILL_H + 2 * m)
        else:
            self.row.setContentsMargins(12, 0, 12, 0)
            self.setFixedHeight(self.DOCK_H)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, on)
        self.update()

    def page_pad(self) -> int:
        """Space the page keeps free under its last line so the pill never covers it."""
        return self.PILL_H + self.GAP + 8 if self.floating else 0

    # ---- stepping back while the writer types ----
    def rest(self):
        if self.floating and not self.underMouse():
            self._fade(self.REST)

    def wake(self, animate: bool = True):
        self._fade(1.0, animate)

    def _fade(self, target: float, animate: bool = True):
        motion.stop(self._fade_anim)
        if abs(self.presence - target) < 1e-3:
            return
        if self._fx is None:
            self._fx = QGraphicsOpacityEffect(self)
            self.setGraphicsEffect(self._fx)
        start = self.presence

        def step(v):
            self.presence = start + (target - start) * v
            self._fx.setOpacity(self.presence)

        def done():
            if self.presence >= 1.0:  # fully back: drop the effect, paint directly again
                self.setGraphicsEffect(None)
                self._fx = None

        if animate:
            self._fade_anim = motion.animate(self, motion.SLOW if target < 1 else motion.FAST, step, done)
        else:
            step(1.0)
            done()

    def enterEvent(self, e):
        self.wake()
        super().enterEvent(e)

    # ---- painting ----
    def pill_rect(self) -> QRectF:
        m = self.SHADOW
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def _shadow_pixmap(self) -> QPixmap:
        t, dpr = active(), self.devicePixelRatioF()
        key = (self.width(), self.height(), t.name, dpr)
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
                c = QColor(t.shadow)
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
        t = active()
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
        self._pix: QPixmap | None = None
        self._key = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def place(self, area: QRect):
        """Anchor to the bottom-right corner of `area` (parent coordinates)."""
        w = int(min(460, max(220, area.width() * 0.42)))
        h = int(min(230, max(120, area.height() * 0.34)))
        self.setGeometry(area.right() + 1 - w, area.bottom() + 1 - h, w, h)

    def _render(self, t: Theme, w: int, h: int, dpr: float) -> QPixmap:
        pm = QPixmap(max(1, round(w * dpr)), max(1, round(h * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        strength = 0.15 if t is DARK else 0.13
        g = QRadialGradient(QPointF(w, h), max(w, h) * 1.05)
        for stop, a in ((0.0, strength), (0.55, strength * 0.55), (1.0, 0.0)):
            c = QColor(t.fg)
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
        t, dpr = active(), self.devicePixelRatioF()
        key = (self.width(), self.height(), t.name, dpr)
        if key != self._key or self._pix is None:
            self._key = key
            self._pix = self._render(t, self.width(), self.height(), dpr)
        QPainter(self).drawPixmap(0, 0, self._pix)
