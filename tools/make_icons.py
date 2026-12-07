"""Render assets/logo.svg into logo.png (512), icon.png (256), a multi-size icon.ico
(Windows) and icon.icns (macOS).

Run from the repo root:  python tools/make_icons.py
Needs PySide6 and Pillow.
"""
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    QSvgRenderer(str(ASSETS / "logo.svg")).render(p)
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication([])
    render(512).save(str(ASSETS / "logo.png"))
    render(256).save(str(ASSETS / "icon.png"))
    big = Image.open(ASSETS / "icon.png").convert("RGBA")
    big.save(ASSETS / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    Image.open(ASSETS / "logo.png").convert("RGBA").save(ASSETS / "icon.icns")
    print("icons written")
