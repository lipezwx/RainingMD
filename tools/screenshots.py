"""Take the README screenshots. Run from the repo root:
    python tools/screenshots.py            every picture
    python tools/screenshots.py --film     the moving one, docs/screenshots/nexus.webp (needs Pillow; add a width, 800 if you do not)

The Nexus is drawn in 3D, so this needs a desktop session. On a server:
    RAINING_MD_3D=1 xvfb-run -s "-screen 0 1600x1000x24" python tools/screenshots.py
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from PySide6.QtCore import QPoint, QSettings, QStandardPaths, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

import demo_notes
import installer
import main as ui
from rainingmd import chrome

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


def snap(w, name, wait=0.5):
    end = time.time() + wait  # the preview renders on a background thread
    while time.time() < end:
        QApplication.processEvents()
    w.repaint()
    QApplication.processEvents()
    w.grab().save(str(OUT / name))
    print("saved", name)


def run(seconds: float, each=None):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if each:
            each()


def sharp(water):
    """Every pixel, even where the app would trade a few for speed."""
    water._scale, water._cost = 1.0, 8.0


def guide(w):
    """The three steps, side by side."""
    w.resize(760, 640)
    w.show_guide()
    shots = []
    for step, seconds in ((0, 4.6), (1, 1.6), (2, 2.35)):
        w.guide.show_step(step)
        run(seconds, lambda: sharp(w.guide.water))
        shots.append(w.grab())
    w.guide.finish()
    gap = 24
    sheet = QPixmap(sum(s.width() for s in shots) + gap * 2, shots[0].height())
    sheet.fill(Qt.GlobalColor.transparent)
    p = QPainter(sheet)
    for i, s in enumerate(shots):
        p.drawPixmap(i * (s.width() + gap), 0, s)
    p.end()
    sheet.save(str(OUT / "guide.png"))
    print("saved guide.png")
    run(0.5)
    w.resize(1120, 720)


def top_bar(w):
    """Choosing the buttons of the top bar."""
    w.resize(900, 420)
    run(0.3)
    m = w.bar_menu(w)
    b = w.titlebar.b_menu
    m.popup(b.mapToGlobal(QPoint(b.width() - m.sizeHint().width(), b.height() + 4)))
    run(0.3)
    shot = w.grab()
    p = QPainter(shot)
    p.drawPixmap(w.mapFromGlobal(m.mapToGlobal(QPoint(0, 0))), m.grab())
    p.end()
    m.close()
    shot.save(str(OUT / "top-bar.png"))
    print("saved top-bar.png")
    w.resize(1120, 720)


def film(w):
    """Seven seconds of the Nexus: the drop lands, you point, you go, you turn the water."""
    from io import BytesIO

    from PIL import Image
    from PySide6.QtCore import QBuffer

    notes = demo_notes.write(Path(tempfile.mkdtemp()) / "Notebook")
    w.set_view(0)
    w.open_path(notes / "Rainy season.md")
    w.resize(1000, 640)
    w.toast.hide()
    run(0.8)
    water, frames, began = w.nexus.water, [], time.time()
    todo = [(0.0, w.toggle_nexus), (2.0, lambda: water._set_hover("balcony garden")), (3.0, lambda: water.go_to("balcony garden")),
            (4.6, lambda: turn(0.75)), (6.0, lambda: turn(0.0))]

    def turn(yaw):
        water._goal[0] = yaw
        water._wake()

    wide = next((int(a) for a in sys.argv if a.isdigit()), 800)
    while time.time() - began < 7.2:
        while todo and time.time() - began >= todo[0][0]:
            todo.pop(0)[1]()
        sharp(water)
        QApplication.processEvents()
        if time.time() - began >= len(frames) / 16:
            buf = QBuffer()
            buf.open(QBuffer.OpenModeFlag.ReadWrite)
            w.grab().save(buf, "BMP")
            frames.append(Image.open(BytesIO(bytes(buf.data()))).convert("RGB").resize((wide, wide * 16 // 25), Image.LANCZOS))
    frames[0].save(OUT / "nexus.webp", save_all=True, append_images=frames[1:], duration=62, loop=0, quality=72, method=6)
    print(f"saved nexus.webp, {len(frames)} frames")
    w.editor.document().setModified(False)


def nexus(w):
    """The Nexus in both themes, and the list that [[ opens."""
    notes = demo_notes.write(Path(tempfile.mkdtemp()) / "Notebook")
    w.editor.document().setModified(False)
    w.set_view(0)
    w.open_path(notes / "Rainy season.md")
    w.toggle_nexus()
    w.toast.hide()
    run(2.4, lambda: sharp(w.nexus.water))
    snap(w, "nexus-dark.png", 0.1)
    w._ready = False
    w.apply_theme(ui.LIGHT)
    w._ready = True
    w.nexus.water._set_hover("balcony garden")
    run(0.8, lambda: sharp(w.nexus.water))
    snap(w, "nexus-light.png", 0.1)
    w.close_nexus()
    w._ready = False
    w.apply_theme(ui.DARK)
    w._ready = True
    c = w.editor.textCursor()
    c.movePosition(c.MoveOperation.End)
    c.insertText("\n\nTonight, soup. The recipe is in [[b")
    w.editor.setTextCursor(c)
    end = time.time() + 0.6  # let the Nexus fade out first
    while time.time() < end:
        QApplication.processEvents()
    w.editor.suggest_notes()
    QApplication.processEvents()
    popup = w.editor._picker.popup()
    shot = w.grab()  # the list is a window of its own, so draw it in where it opened
    p = QPainter(shot)
    p.drawPixmap(w.mapFromGlobal(popup.mapToGlobal(QPoint(0, 0))), popup.grab())
    p.end()
    shot.save(str(OUT / "note-picker.png"))
    print("saved note-picker.png")
    popup.hide()
    w.editor.document().setModified(False)


def main():
    # start clean, and leave your own settings and drafts alone (Linux and macOS)
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    app = QApplication([])
    app.setStyle("Fusion")
    ui.load_bundled_fonts()
    app.setFont(ui.make_font(ui.UI_FONTS, 10))
    OUT.mkdir(parents=True, exist_ok=True)
    chrome._x11_compositing = lambda: True          # see-through corners
    ui.MainWindow.isActiveWindow = lambda _w: True  # the cat only moves in the window you are using
    QSettings("Raining Company", "Raining Md").setValue("guide_seen", True)
    if "--film" in sys.argv:
        QSettings("Raining Company", "Raining Md").setValue("welcome", False)
        w = ui.MainWindow()
        w.show()
        film(w)
        w.close()
        return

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
        run(0.4)
        w.toast.hide()
        snap(w, fname)
    w.apply_theme(ui.DARK)
    w.set_view(0)
    w.editor.setPlainText(SAMPLE)
    c = w.editor.textCursor()
    c.setPosition(w.editor.toPlainText().index("Writing is easier"))
    w.editor.setTextCursor(c)
    w.set_focus_mode(True)
    snap(w, "focus-mode.png")
    # maximised: the writing tools float as a pill at the bottom
    w._ready = False
    w.isMaximized = lambda: True  # as far as the bar knows: not every desktop lets a script maximise
    w.resize(1440, 880)
    w._bar_mode()
    run(0.4)
    w._place_overlays()
    w.toast.hide()
    snap(w, "floating-bar.png")
    w._ready = True
    del w.isMaximized
    w._bar_mode()  # dock the bar again
    w.resize(1120, 720)
    w.set_focus_mode(False)
    w._ready = False  # no toasts or slides in the remaining shots
    w.set_view(1)
    w.apply_theme(ui.DARK)
    w._ready = True
    w.notify("Saved notes.md")
    w.toast._t = 1.0
    w.toast._place()
    snap(w, "toast.png")
    w.toast.hide()
    top_bar(w)
    nexus(w)
    guide(w)
    w.close()

    app.setStyleSheet(ui.QSS.substitute(ui.theme_tokens(ui.DARK)) + __import__("string").Template(installer.EXTRA_QSS).substitute(ui.theme_tokens(ui.DARK)))
    wz = installer.Wizard()
    wz.show()
    for key, fname in (("welcome", "setup-welcome.png"), ("options", "setup-customize.png"), ("finish", "setup-finish.png")):
        wz.go(wz.keys.index(key))
        snap(wz, fname)


if __name__ == "__main__":
    main()
