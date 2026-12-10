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


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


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
        self.muted = mix(bg, fg, 0.50)  # markup characters, hints
        self.soft = mix(bg, fg, 0.74)   # idle icons, secondary text


DARK = Theme("dark", INK, CREAM)
LIGHT = Theme("light", CREAM, INK)

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

# Each list runs Windows -> macOS -> Linux. The display and handwriting faces
# ship in assets/fonts (SIL OFL), so headings and the welcome screen look the
# same on every system even where Bahnschrift or Segoe Script are missing.
UI_FONTS = [
    "Segoe UI Variable Text", "Segoe UI", ".AppleSystemUIFont", "SF Pro Text", "Helvetica Neue",
    "Inter", "Cantarell", "Noto Sans", "Ubuntu", "DejaVu Sans", "Arial",
]
DISPLAY_FONTS = [
    "Bahnschrift SemiBold Condensed", "Bahnschrift", "Barlow Semi Condensed SemiBold", "Barlow Semi Condensed",
    "Avenir Next Condensed", "Segoe UI Semibold", "Arial Narrow",
]
MONO_FONTS = [
    "Cascadia Mono", "Cascadia Code", "Consolas", "SF Mono", "Menlo", "JetBrains Mono", "Fira Code",
    "Noto Sans Mono", "Ubuntu Mono", "DejaVu Sans Mono", "Courier New",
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


def make_font(families, size=10.0, weight=None, italic=False) -> QFont:
    f = QFont()
    f.setFamilies(list(families))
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
QToolTip { background:$panel; color:$fg; border:1px solid $line; padding:5px 9px; }
QLabel { color:$fg; background:transparent; }
QLabel#stat { color:$muted; }
QPlainTextEdit, QTextBrowser { background:$bg; color:$fg; border:none;
    selection-background-color:$fg; selection-color:$bg; }
QLineEdit { background:$panel; color:$fg; border:1px solid $line; border-radius:8px;
    padding:6px 11px; selection-background-color:$fg; selection-color:$bg; }
QLineEdit:focus { border:1px solid $muted; }
QSplitter::handle { background:$line; }
QSizeGrip { background:transparent; }
QScrollBar:vertical { background:transparent; width:14px; margin:0; }
QScrollBar::handle:vertical { background:$line; border-radius:4px; min-height:40px; margin:2px 4px; }
QScrollBar::handle:vertical:hover { background:$muted; }
QScrollBar:horizontal { background:transparent; height:14px; margin:0; }
QScrollBar::handle:horizontal { background:$line; border-radius:4px; min-width:40px; margin:4px 2px; }
QScrollBar::handle:horizontal:hover { background:$muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
QMenu { background:$panel; color:$fg; border:1px solid $line; border-radius:10px; padding:6px; }
QMenu::item { padding:8px 36px 8px 16px; border-radius:6px; margin:1px 0; }
QMenu::item:selected { background:$fg; color:$bg; }
QMenu::separator { height:1px; background:$line; margin:6px 8px; }
QPushButton { font-size:10pt; border-radius:8px; padding:8px 18px; }
QPushButton#primary { background:$fg; color:$bg; border:1px solid $fg; font-weight:600; }
QPushButton#primary:hover { background:$soft; border-color:$soft; }
QPushButton#ghost { background:transparent; color:$fg; border:1px solid $line; }
QPushButton#ghost:hover { background:$hover; }
"""
)

PREVIEW_CSS = Template(
    """
body { color:$fg; font-family:$ui; font-size:${body}pt; }
p { margin:0 0 14px 0; line-height:168%; }
h1,h2,h3,h4,h5,h6 { font-family:$display; font-weight:600; color:$fg; }
h1 { font-size:${h1}pt; margin:6px 0 16px 0; }
h2 { font-size:${h2}pt; margin:30px 0 10px 0; }
h3 { font-size:${h3}pt; margin:22px 0 8px 0; }
h4,h5,h6 { font-size:${body}pt; margin:18px 0 6px 0; }
a { color:$fg; text-decoration:underline; }
code { font-family:$mono; background-color:$panel2; color:$fg; }
pre { font-family:$mono; background-color:$panel; color:$fg; margin:6px 0 18px 0; }
blockquote { color:$soft; margin:8px 0 16px 20px; }
li { margin-bottom:5px; line-height:160%; }
table { border-color:$line; border-style:solid; }
th { background-color:$panel; font-weight:600; }
"""
)

EXPORT_CSS = Template(
    """
body{margin:0;background:$bg;color:$fg;font:17px/1.7 'Segoe UI',system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:64px 24px 96px}
h1,h2,h3{font-family:Bahnschrift,'Segoe UI',sans-serif;line-height:1.15;font-weight:600}
h1{font-size:2.4em;margin:0 0 .6em} h2{margin:1.8em 0 .5em} h3{margin:1.5em 0 .4em}
a{color:$fg}
code,pre{background:$panel2;font-family:'Cascadia Mono',Consolas,monospace;border-radius:6px;font-size:.9em}
code{padding:.1em .35em} pre{padding:16px;overflow:auto} pre code{padding:0;background:none}
blockquote{margin:1.2em 0;padding-left:18px;border-left:3px solid $fg;color:$soft}
table{border-collapse:collapse} td,th{border:1px solid $line;padding:8px 12px}
hr{border:0;border-top:1px solid $line;margin:2em 0}
img{max-width:100%}
"""
)


def theme_tokens(t: Theme) -> dict:
    return {k: getattr(t, k).name() for k in ("bg", "fg", "panel", "panel2", "hover", "press", "line", "dim", "muted", "soft")}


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
    return drop.subtracted(cat).united(face)
