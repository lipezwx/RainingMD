"""Time the paths a writer feels: start-up, typing in a long file, the word
count, the preview and theme switches. Run from the repo root:

    QT_QPA_PLATFORM=offscreen python tools/bench.py

Each number is the median of several runs, in milliseconds. Compare a branch
against main before merging anything that touches the editor or the window.
"""
from __future__ import annotations

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["RAINING_MD_REDUCED_MOTION"] = "1"

PARAGRAPH = (
    "Rain on the window, **a kettle** somewhere, and a sentence that will not end. "
    "She wrote *slowly*, with `code` now and then, a [link](https://example.com) and ==a mark==.\n\n"
)
LONG = "# A long draft\n\n" + "\n".join(f"## Part {i}\n\n- one\n- two\n\n{PARAGRAPH * 3}" for i in range(400))


def median_ms(fn, runs: int = 7) -> float:
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return statistics.median(out)


def cold_start_ms() -> float:
    """A fresh interpreter: import the app, build the window, paint it once."""
    code = (
        "import os,time;t=time.perf_counter();"
        "from PySide6.QtCore import QStandardPaths;QStandardPaths.setTestModeEnabled(True);"
        "from PySide6.QtWidgets import QApplication;app=QApplication([]);"
        "from rainingmd.theme import load_bundled_fonts;load_bundled_fonts();"
        "from rainingmd.window import MainWindow;w=MainWindow();w._welcome_pending=False;w.show();"
        "app.processEvents();w.grab();print((time.perf_counter()-t)*1000,flush=True);os._exit(0)"
    )
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    runs = [float(subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env=env, text=True).split()[-1]) for _ in range(5)]
    return statistics.median(runs)


def main():
    from PySide6.QtCore import QSettings, QStandardPaths, Qt
    from PySide6.QtGui import QKeyEvent, QTextCursor
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    QStandardPaths.setTestModeEnabled(True)
    QSettings("Raining Company", "Raining Md").clear()
    from rainingmd.render import md_to_html
    from rainingmd.theme import DARK, LIGHT, load_bundled_fonts
    from rainingmd.window import MainWindow

    load_bundled_fonts()
    w = MainWindow()
    w._welcome_pending = False
    w.resize(1200, 800)
    w.show()
    app.processEvents()
    e = w.editor
    results = {}

    results["cold start (import + window + first paint)"] = cold_start_ms()
    results["load 280 kB document (colouring included)"] = median_ms(lambda: (e.setPlainText(LONG), app.processEvents()), 5)

    def type_burst():
        c = e.textCursor()
        c.setPosition(len(LONG) // 2)
        e.setTextCursor(c)
        for ch in "calm words ":
            e.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier, ch))
        app.processEvents()

    results["type 11 keys mid-document"] = median_ms(type_burst)
    results["word count, whole document"] = median_ms(w.update_words)
    results["markdown to HTML, whole document"] = median_ms(lambda: md_to_html(LONG), 5)

    def bold_toggle():
        c = e.textCursor()
        c.setPosition(len(LONG) // 2)
        c.setPosition(len(LONG) // 2 + 4, QTextCursor.MoveMode.KeepAnchor)
        e.setTextCursor(c)
        e.wrap("**")

    results["bold a word mid-document"] = median_ms(bold_toggle)
    try:
        from rainingmd.theme import active
    except ImportError:  # older versions kept the theme on the window
        def active():
            return w.theme

    results["theme switch (editor view)"] = median_ms(lambda: (w.apply_theme(LIGHT if active() is DARK else DARK), app.processEvents()), 5)
    w.findbar.show()
    results["find-as-you-type count"] = median_ms(lambda: w.findbar._changed("kettle"))
    w.findbar.hide()

    # Split view after an edit: the render thread's share, then the GUI thread's.
    from rainingmd.render import build_document, preview_css

    w.set_view(1)
    css = preview_css(DARK, 12.0)
    edits = iter(range(10**6))

    def build():
        return build_document(md_to_html(LONG.replace("## Part 200", f"## Part 200 v{next(edits)}")), css)

    results["split view: render thread after an edit"] = median_ms(build, 5)
    docs = [build() for _ in range(5)]
    keys = iter(range(10**6))

    def swap():  # show the page and finish its (lazy) layout
        w.preview.show_document(("bench", next(keys)), docs.pop())
        w.preview.document().size()
        app.processEvents()

    results["split view: GUI thread to show the page"] = median_ms(swap, 5)

    width = max(len(k) for k in results)
    for k, v in results.items():
        print(f"{k:<{width}}  {v:8.1f} ms")
    e.document().setModified(False)
    w.close()


if __name__ == "__main__":
    main()
