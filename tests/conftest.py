import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["RAINING_MD_REDUCED_MOTION"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings, QStandardPaths

    QStandardPaths.setTestModeEnabled(True)
    s = QSettings("Raining Company", "Raining Md")
    s.clear()
    s.setValue("guide_seen", True)
    import main as ui

    w = ui.MainWindow()
    w._welcome_pending = False
    w.session.clear_draft()
    yield w
    w.editor.document().setModified(False)
    w.session.clear_draft()
    w.close()
