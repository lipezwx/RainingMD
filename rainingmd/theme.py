"""Palette, fonts, stylesheets and small maths helpers. Everything visual derives from two colours."""
from __future__ import annotations

import functools
import math
import sys
from pathlib import Path
from string import Template

from ._qt import *  # noqa: F401,F403  (shared Qt names)

# --------------------------------------------------------------------------- #
# Palette: sampled from the Raining Company logo. Everything else is a mix of
# these two colours, so the UI can never drift off-brand.
# --------------------------------------------------------------------------- #
INK = QColor("#0D1311")
CREAM = QColor("#F8EFCC")


HONEY = QColor("#E6B84F")


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


def contrast(a: QColor, b: QColor) -> float:
    """WCAG 2.2 contrast ratio between two colours (1 to 21)."""

    def lum(c: QColor) -> float:
        def ch(v: int) -> float:
            v /= 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(bg: QColor, fg: QColor, *surfaces: QColor, target: float = 4.6) -> QColor:
    """The quietest mix of bg toward fg that still reads at `target` on every surface."""
    t = 0.5
    while t < 1 and any(contrast(mix(bg, fg, t), s) < target for s in surfaces):
        t += 0.02
    return mix(bg, fg, min(t, 1.0))


class Theme:
    def __init__(self, name: str, bg: QColor, fg: QColor):
        self.name = name
        self.bg, self.fg = bg, fg
        self.panel = mix(bg, fg, 0.05)
        self.panel2 = mix(bg, fg, 0.09)
        self.hover = mix(bg, fg, 0.10)
        self.press = mix(bg, fg, 0.17)
        self.line = mix(bg, fg, 0.15)
        self.dim = mix(bg, fg, 0.30)    # unfocused text in focus mode
        self.muted = mix(bg, fg, 0.50)  # markup characters in the editor
        self.soft = mix(bg, fg, 0.74)   # idle icons
        # the floating bar, menus and dialogs sit on a slightly lifted surface
        self.raised = mix(bg, fg, 0.07)
        # small interface text (word count, hints): WCAG AA on page and bar alike
        self.subtle = readable(bg, fg, bg, self.raised)
        # ==highlighted== text: a warm honey wash, the one colour that is not
        # ink or cream, so a highlight reads as a highlight in both themes
        self.mark = mix(bg, HONEY, 0.42 if bg.lightness() < 128 else 0.62)
        self.shadow = QColor(0, 0, 0, 120 if bg.lightness() < 128 else 46)


DARK = Theme("dark", INK, CREAM)
LIGHT = Theme("light", CREAM, INK)

# One theme is on screen at a time. Painted widgets read it when they paint,
# so switching themes is use_theme() plus a repaint: nothing to hand around.
_ACTIVE = [DARK]


def active() -> Theme:
    return _ACTIVE[0]


def use_theme(t: Theme) -> None:
    _ACTIVE[0] = t


# Shape: windows, menus and dialogs share one corner radius, controls another.
# A row inside a padded surface keeps its corners concentric with the surface
# (inner radius = outer radius - padding), so nothing looks pinched.
R_SURFACE = 14
R_CONTROL = 10
MENU_PAD = 7
R_ITEM = R_SURFACE - MENU_PAD

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

# The faces ship in assets/fonts (SIL OFL), so the app looks the same on every
# system; the rest of each list is only a fallback if a file is missing.
#   Inter               the interface: labels, menus, buttons, the title
#   iA Writer Quattro   the writing page: a calm, slightly wide face made for drafts
#   Literata            the reading page: preview, export and headings
#   iA Writer Mono      code
UI_FONTS = [
    "Inter", "Segoe UI Variable Text", "Segoe UI", ".AppleSystemUIFont", "SF Pro Text", "Helvetica Neue",
    "Cantarell", "Noto Sans", "Ubuntu", "DejaVu Sans", "Arial",
]
WRITE_FONTS = [
    "iA Writer Quattro S", "iA Writer Quattro V", "IBM Plex Sans", "Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans",
]
READ_FONTS = [
    "Literata", "Charter", "Georgia", "Iowan Old Style", "Noto Serif", "DejaVu Serif", "Times New Roman",
]
DISPLAY_FONTS = READ_FONTS
MONO_FONTS = [
    "iA Writer Mono S", "Cascadia Mono", "Consolas", "SF Mono", "Menlo", "JetBrains Mono",
    "Noto Sans Mono", "DejaVu Sans Mono", "Courier New",
]


def load_bundled_fonts():
    """Register the fonts in assets/fonts with Qt (a few ms, no install needed)."""
    from PySide6.QtGui import QFontDatabase

    folder = resource("fonts")
    if folder.is_dir():
        for f in sorted(folder.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(f))


def native_keys(text: str) -> str:
    """Show shortcuts the way each platform writes them (Cmd on macOS)."""
    if not IS_MAC:
        return text
    for a, b in (("Ctrl+", "\u2318"), ("Shift+", "\u21e7"), ("Alt+", "\u2325")):
        text = text.replace(a, b)
    return text


def make_font(families, size=10.0, weight=None, italic=False, style: str = "") -> QFont:
    """style picks a face by name ("Regular", "Bold"...), for families whose
    files don't declare distinct weights (iA Writer's Bold says 400)."""
    f = QFont()
    f.setFamilies(list(families))
    if style:
        f.setStyleName(style)
    f.setPointSizeF(size)
    if weight is not None:
        f.setWeight(weight)
    f.setItalic(italic)
    return f


@functools.lru_cache(maxsize=8)
def _resolved(families: tuple) -> str:
    from PySide6.QtGui import QFontInfo

    return QFontInfo(make_font(families)).family()


def css_families(families) -> str:
    """Qt rich text only reliably honours the first family, so lead with the
    face Qt actually picked from the list on this machine."""
    fams = list(families)
    if QGuiApplication.instance() is not None:
        fams.insert(0, _resolved(tuple(families)))
    return ",".join(f"'{x}'" for x in dict.fromkeys(fams))


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / name


def clamp01(t: float) -> float:
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def ease_out(t: float) -> float:
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = clamp01(t)
    return 0.5 - 0.5 * math.cos(math.pi * t)
# --------------------------------------------------------------------------- #
# Stylesheets
# --------------------------------------------------------------------------- #
QSS = Template(
    """
QToolTip { background:$raised; color:$fg; border:1px solid $line; padding:6px 10px; font-size:9pt; }
QLabel { color:$fg; background:transparent; }
QLabel#stat { color:$subtle; font-size:9pt; }
QLabel#eyebrow { color:$subtle; }
QLabel#track { color:$fg; font-size:10.5pt; font-weight:600; }
QPlainTextEdit, QTextBrowser { background:$bg; color:$fg; border:none;
    selection-background-color:$selection; selection-color:$fg; }
QLineEdit { background:$panel; color:$fg; border:1px solid transparent; border-radius:${r_control}px;
    padding:7px 12px; selection-background-color:$selection; selection-color:$fg; }
QLineEdit:focus { border:1px solid $line; background:$bg; }
QSplitter::handle { background:$line; }
QSlider::groove:horizontal { height:4px; border-radius:2px; background:$panel2; }
QSlider::sub-page:horizontal { border-radius:2px; background:$soft; }
QSlider::handle:horizontal { width:14px; height:14px; margin:-5px 0; border-radius:7px; background:$fg; }
QScrollBar:vertical { background:transparent; width:12px; margin:0; }
QScrollBar::handle:vertical { background:$line; border-radius:3px; min-height:40px; margin:3px 3px 3px 3px; }
QScrollBar::handle:vertical:hover { background:$muted; }
QScrollBar:horizontal { background:transparent; height:12px; margin:0; }
QScrollBar::handle:horizontal { background:$line; border-radius:3px; min-width:40px; margin:3px; }
QScrollBar::handle:horizontal:hover { background:$muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
QMenu { background:$raised; color:$fg; border:1px solid $line; border-radius:${r_surface}px; padding:${menu_pad}px; font-size:10pt; }
QMenu::item { padding:8px 40px 8px 14px; border-radius:${r_item}px; margin:1px 0; }
QMenu::item:selected { background:$hover; color:$fg; }
QMenu::item:disabled { color:$subtle; }
QMenu::separator { height:1px; background:$line; margin:6px 10px; }
QPushButton { font-size:10pt; font-weight:500; border-radius:${r_control}px; padding:9px 20px; min-width:64px; }
QPushButton#primary { background:$fg; color:$bg; border:none; }
QPushButton#primary:hover { background:$soft; }
QPushButton#ghost { background:$panel2; color:$fg; border:none; }
QPushButton#ghost:hover { background:$press; }
"""
)

PREVIEW_CSS = Template(
    """
body { color:$fg; font-family:$read; font-size:${body}pt; }
p { margin:0 0 14px 0; line-height:150%; }
h1,h2,h3,h4,h5,h6 { font-family:$display; font-weight:600; color:$fg; }
h1 { font-size:${h1}pt; margin:6px 0 16px 0; }
h2 { font-size:${h2}pt; margin:30px 0 10px 0; }
h3 { font-size:${h3}pt; margin:22px 0 8px 0; }
h4,h5,h6 { font-size:${body}pt; margin:18px 0 6px 0; }
a { color:$fg; text-decoration:underline; }
code { font-family:$mono; font-size:${code}pt; background-color:$panel2; color:$fg; }
pre { font-family:$mono; font-size:${code}pt; background-color:$panel; color:$fg; margin:6px 0 18px 0; }
blockquote { color:$soft; font-style:italic; margin:8px 0 16px 20px; }
span.mark { background-color:$mark; color:$fg; }
li { margin-bottom:4px; line-height:145%; }
table { border-color:$line; border-style:solid; }
th { background-color:$panel; font-family:$ui; font-weight:600; }
td { font-family:$ui; }
"""
)

EXPORT_CSS = Template(
    """
body{margin:0;background:$bg;color:$fg;font:18px/1.7 Literata,Charter,Georgia,'Iowan Old Style',serif}
main{max-width:720px;margin:0 auto;padding:64px 24px 96px}
h1,h2,h3{line-height:1.2;font-weight:600}
h1{font-size:2.4em;margin:0 0 .6em} h2{margin:1.8em 0 .5em} h3{margin:1.5em 0 .4em}
a{color:$fg}
code,pre{background:$panel2;font-family:'iA Writer Mono S','Cascadia Mono',Consolas,monospace;border-radius:6px;font-size:.85em}
code{padding:.1em .35em} pre{padding:16px;overflow:auto} pre code{padding:0;background:none}
blockquote{margin:1.2em 0;padding-left:18px;border-left:3px solid $fg;color:$soft}
table{border-collapse:collapse;font:15px/1.5 Inter,system-ui,sans-serif} td,th{border:1px solid $line;padding:8px 12px}
mark,.mark{background:$mark;color:inherit;padding:0 .12em;border-radius:3px}
hr{border:0;border-top:1px solid $line;margin:2em 0}
img{max-width:100%}
"""
)


COLOR_TOKENS = ("bg", "fg", "panel", "panel2", "hover", "press", "line", "dim", "muted", "soft", "subtle", "mark", "raised")


@functools.lru_cache(maxsize=4)
def _tokens(t: Theme) -> tuple:
    out = {k: getattr(t, k).name() for k in COLOR_TOKENS}
    out.update(selection=selection(t).name(), r_surface=R_SURFACE, r_control=R_CONTROL, r_item=R_ITEM, menu_pad=MENU_PAD)
    return tuple(out.items())


def theme_tokens(t: Theme) -> dict:
    """Template values for the stylesheets (a fresh dict: callers may override)."""
    return dict(_tokens(t))


def selection(t: Theme) -> QColor:
    return mix(t.bg, t.fg, 0.24)


@functools.lru_cache(maxsize=1)
def brand_path() -> QPainterPath:
    """The Raining Md mark (a raindrop with a cat inside) in a 512 unit box,
    the same geometry as assets/logo.svg, so the app can draw it in any colour."""
    drop = QPainterPath(QPointF(256, 84))
    drop.cubicTo(190, 180, 100, 256, 100, 342)
    drop.arcTo(QRectF(100, 186, 312, 312), 180, 180)
    drop.cubicTo(412, 256, 322, 180, 256, 84)
    cat = QPainterPath()
    cat.addEllipse(QPointF(256, 320), 86, 86)
    cat.addPolygon(QPolygonF([QPointF(182, 300), QPointF(178, 212), QPointF(238, 250)]))
    cat.addPolygon(QPolygonF([QPointF(330, 300), QPointF(334, 212), QPointF(274, 250)]))
    cat = cat.simplified()
    face = QPainterPath()
    face.addEllipse(QPointF(226, 314), 11, 17)
    face.addEllipse(QPointF(286, 314), 11, 17)
    face.addPolygon(QPolygonF([QPointF(246, 342), QPointF(266, 342), QPointF(256, 353)]))
    from PySide6.QtGui import QTransform

    # The drop is drawn 84..498 high; scale it to 86% and centre it, a few units
    # low because the round bulb carries the weight (same as assets/logo.svg).
    return QTransform().translate(256, 262).scale(MARK_SCALE, MARK_SCALE).translate(-256, -291).map(drop.subtracted(cat).united(face))


MARK_SCALE = 0.86
