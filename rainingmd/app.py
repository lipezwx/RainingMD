"""Application object and entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME, APP_VERSION, DESKTOP_ID, ORG_NAME
from .theme import IS_WIN, UI_FONTS, load_bundled_fonts, make_font
from .window import MainWindow

class App(QApplication):
    """Receives files opened from Finder (macOS sends a FileOpen event, not argv)."""

    def __init__(self, argv):
        super().__init__(argv)
        self.window: MainWindow | None = None
        self.pending: str | None = None

    def event(self, e):
        if e.type() == QEvent.Type.FileOpen:
            path = e.file()
            if self.window is not None:
                self.window.open_external(Path(path))
            else:
                self.pending = path
            return True
        return super().event(e)


def is_store_build() -> bool:
    """True when running from the Microsoft Store package, where Windows already knows the app's identity."""
    try:
        import ctypes

        length = ctypes.c_uint32(0)
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != 15700  # no package
    except Exception:
        return False


def main():
    if sys.platform == "win32" and not is_store_build():
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RainingCompany.RainingMd")
        except Exception:
            pass
    app = App(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(APP_VERSION)
    if not IS_WIN:
        app.setDesktopFileName(DESKTOP_ID)  # Linux: matches io.github.lipezwx.RainingMD.desktop (icon, dock)
    app.setStyle("Fusion")
    app.setFont(make_font(UI_FONTS, 10))
    if "--uninstall" in sys.argv:  # registered in Windows Apps & features
        import installer

        sys.exit(installer.run(uninstall=True, silent=installer.wants_silent(sys.argv[1:])))
    load_bundled_fonts()
    app.processEvents()  # lets macOS deliver a FileOpen that launched the app
    path = next((a for a in sys.argv[1:] if Path(a).is_file()), None) or app.pending
    win = MainWindow(path)
    app.window = win
    win.show()
    sys.exit(app.exec())
