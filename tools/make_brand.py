"""Render the brand images used on GitHub and the website from assets/logo.svg.

    docs/brand/banner-dark.png    README header (dark)
    docs/brand/banner-light.png   README header (light, for GitHub light mode)
    docs/brand/social-preview.png 1280x640, upload in Settings > General > Social preview
    assets/brand/wordmark.svg     mark + name lockup, for the website

Run from the repo root:  QT_QPA_PLATFORM=offscreen python tools/make_brand.py
"""
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
INK, CREAM = QColor("#0D1311"), QColor("#F8EFCC")
TAGLINE = "A calm place to write Markdown."


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def display_font(px: int) -> QFont:
    f = QFont()
    f.setFamilies(["Barlow Semi Condensed SemiBold", "Barlow Semi Condensed"])
    f.setPixelSize(px)
    f.setWeight(QFont.Weight.DemiBold)
    return f


def ui_font(px: int) -> QFont:
    f = QFont()
    f.setFamilies(["Inter", "Segoe UI", "Noto Sans", "DejaVu Sans"])
    f.setPixelSize(px)
    return f


def rain(p: QPainter, w: int, h: int, fg: QColor, bg: QColor, seed: int = 7):
    """Sparse diagonal-free rain streaks, brighter toward the right edge."""
    import random

    rnd = random.Random(seed)
    for _ in range(int(w * h / 9000)):
        x, y = rnd.uniform(0, w), rnd.uniform(-20, h)
        t = 0.04 + 0.16 * (x / w) ** 2
        p.setPen(QPen(mix(bg, fg, t), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(int(x), int(y), int(x), int(y + rnd.uniform(10, 26)))


def banner(path: Path, w: int, h: int, dark: bool, tag: bool = True):
    bg, fg = (INK, CREAM) if dark else (CREAM, INK)
    img = QImage(w * 2, h * 2, QImage.Format.Format_ARGB32)
    img.setDevicePixelRatio(2)
    img.fill(bg)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rain(p, w, h, fg, bg)
    icon = min(h * 0.46, 220)
    title = display_font(int(icon * 0.62))
    tw = p.fontMetrics().horizontalAdvance("x")  # warm the metrics
    p.setFont(title)
    tw = p.fontMetrics().horizontalAdvance("Raining Md")
    gap = icon * 0.22
    x0 = (w - (icon + gap + tw)) / 2
    y0 = h * (0.40 if tag else 0.5) - icon / 2
    QSvgRenderer(str(ROOT / "assets" / "logo.svg")).render(p, QRectF(x0, y0, icon, icon))
    if not dark:  # the tile is ink already; give it a hairline so it sits on cream
        pass
    p.setPen(fg)
    p.drawText(QRectF(x0 + icon + gap, y0, tw + 10, icon), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Raining Md")
    if tag:
        p.setFont(ui_font(int(icon * 0.17)))
        p.setPen(mix(bg, fg, 0.72))
        p.drawText(QRectF(0, y0 + icon + icon * 0.22, w, icon * 0.3), Qt.AlignmentFlag.AlignHCenter, TAGLINE)
        p.setFont(ui_font(int(icon * 0.115)))
        p.setPen(mix(bg, fg, 0.5))
        p.drawText(
            QRectF(0, y0 + icon + icon * 0.56, w, icon * 0.3), Qt.AlignmentFlag.AlignHCenter,
            "Free  ·  Open source  ·  Windows, macOS, Linux  ·  Offline, no account",
        )
    p.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path))
    print("wrote", path.relative_to(ROOT))


def wordmark_svg():
    """Mark + name as outlines, so the lockup needs no font on the website."""
    f = display_font(300)
    path = QPainterPath()
    path.addText(0, 0, f, "Raining Md")
    br = path.boundingRect()
    path.translate(512 + 120 - br.x(), 256 - br.y() - br.height() / 2)
    d = []
    for poly in path.toSubpathPolygons():
        pts = [f"{pt.x():.1f} {pt.y():.1f}" for pt in poly]
        d.append("M" + "L".join(pts) + "Z")
    width = int(512 + 120 + br.width() + 20)
    logo = (ROOT / "assets" / "logo.svg").read_text(encoding="utf-8")
    inner = logo.split(">", 1)[1].rsplit("</svg>", 1)[0].replace("<title>Raining Md</title>", "")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 512" width="{width // 4}" height="128">'
        f"<title>Raining Md</title>{inner}"
        f'<path fill="currentColor" fill-rule="nonzero" d="{"".join(d)}"/></svg>\n'
    )
    out = ROOT / "assets" / "brand" / "wordmark.svg"
    out.write_text(svg, encoding="utf-8")
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    for f in sorted((ROOT / "assets" / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    docs = ROOT / "docs" / "brand"
    banner(docs / "banner-dark.png", 1280, 400, True)
    banner(docs / "banner-light.png", 1280, 400, False)
    banner(docs / "social-preview.png", 1280, 640, True)
    wordmark_svg()
