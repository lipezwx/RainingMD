"""Render README screenshots offscreen.  Run from the repo root:
    QT_QPA_PLATFORM=offscreen python tools/screenshots.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication

import installer
import main as ui
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidgetAction
from rainingmd.chrome import RoundMenu
from rainingmd.radio import STATIONS, PlayerCard, StationButton, Track

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
SAMPLE = """# Notes from a rainy Tuesday

Writing is easier when the room is ==quiet==. This page keeps *everything* else out of the way.

## Why it feels calm

- One centred column of text
- A **live preview** when you want it
- Focus mode that dims every other paragraph

> Rain is just the sky taking notes.

```python
print("hello, rain")
```

| Mode | Shortcut |
|---|---|
| Split view | Ctrl+Shift+P |
| Focus | Ctrl+Shift+F |
"""


def snap(w, name):
    end = time.time() + 0.5  # the preview renders on a background thread
    while time.time() < end:
        QApplication.processEvents()
    if isinstance(w, ui.MainWindow):
        w.rest_timer.stop()
        w.footer.wake(animate=False)  # setting text counts as typing; show it awake
    w.repaint()
    QApplication.processEvents()
    w.grab().save(str(OUT / name))
    print("saved", name)


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    ui.load_bundled_fonts()
    app.setFont(ui.make_font(ui.UI_FONTS, 10))
    OUT.mkdir(parents=True, exist_ok=True)

    w = ui.MainWindow()
    w.session.clear_draft()
    w.resize(1120, 720)
    w.show()
    if w.welcome is not None:  # freeze the welcome animation mid-flourish, then skip it
        w.welcome.anim.pause()
        w.welcome.anim.setCurrentTime(2700)
        snap(w, "welcome.png")
        wel = w.welcome
        wel.anim.resume()
        wel.anim.setCurrentTime(wel.TOTAL)
        QApplication.processEvents()
    w.editor.setPlainText(SAMPLE)
    for theme, mode, fname in ((ui.DARK, 0, "editor-dark.png"), (ui.DARK, 1, "split-dark.png"), (ui.LIGHT, 1, "split-light.png")):
        w.apply_theme(theme)
        w.set_view(mode)
        QApplication.processEvents()
        snap(w, fname)
    w.apply_theme(ui.DARK)
    w.set_view(0)
    w.editor.setPlainText(SAMPLE)
    c = w.editor.textCursor()
    c.setPosition(w.editor.toPlainText().index("Writing is easier"))
    w.editor.setTextCursor(c)
    w.set_focus_mode(True)
    snap(w, "focus-mode.png")
    w.set_focus_mode(False)
    # the radio: a station playing, with its player card open above the dock
    w._ready = False
    w.toast.hide()
    w.resize(1280, 800)
    r = w.radio
    r.station, r.state = STATIONS["vgm"], "playing"
    r.track = Track("xxxxxxxxxxx", "Quiet village themes: a calm video game music mix", "sloppyboy radio", 3600)
    r.changed.emit()
    snap(w, "floating-bar.png")
    shot = w.grab()
    button = next(b for b in w.footer.findChildren(StationButton) if b.station.key == "vgm")
    menu = RoundMenu(w)
    act = QWidgetAction(menu)
    act.setDefaultWidget(PlayerCard(r, menu))
    menu.addAction(act)
    menu.adjustSize()
    top = button.mapTo(w, button.rect().center())
    QPainter(shot).drawPixmap(top.x() - menu.width() // 2, top.y() - button.height() // 2 - menu.height() - 8, menu.grab())
    shot.save(str(OUT / "radio.png"))
    print("saved radio.png")
    menu.deleteLater()
    r.station, r.state, r.track = None, "off", None
    r.changed.emit()
    w._ready = True
    w.resize(1120, 720)
    w._ready = False  # no toasts or slides in the remaining shots
    w.set_view(1)
    w.apply_theme(ui.DARK)
    w._ready = True
    w.notify("Saved notes.md")
    w.toast._t = 1.0
    w.toast._place()
    snap(w, "toast.png")
    w.toast.hide()
    w.editor.document().setModified(False)
    w.close()

    app.setStyleSheet(ui.QSS.substitute(ui.theme_tokens(ui.DARK)) + __import__("string").Template(installer.EXTRA_QSS).substitute(ui.theme_tokens(ui.DARK)))
    wz = installer.Wizard()
    wz.show()
    for key, fname in (("welcome", "setup-welcome.png"), ("options", "setup-customize.png"), ("finish", "setup-finish.png")):
        wz.go(wz.keys.index(key))
        snap(wz, fname)


if __name__ == "__main__":
    main()
