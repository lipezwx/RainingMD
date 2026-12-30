"""What you meet first: the three steps, and a top bar with only what you want on it."""
import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent


def press(widget, key):
    widget.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))


@pytest.fixture
def start(window, qapp):
    """Start the app again, with whatever the last run saved."""
    import main as ui

    opened = []

    def go(path=None, **settings):
        s = QSettings("Raining Company", "Raining Md")
        for k, v in settings.items():
            s.setValue(k, v)
        w = ui.MainWindow(path)
        w._welcome_pending = False
        w.show()
        opened.append(w)
        return w

    yield go
    for w in opened:
        w.editor.document().setModified(False)
        w.session.clear_draft()
        w.close()


# ---- the guide ----
def test_guide_plays_once_in_three_steps(start):
    w = start(guide_seen=False)
    g, seen = w.guide, [0]
    assert g is not None and g.step == 0 and "[[" in g.text.text() and not any(a.isEnabled() for a in w.writing_actions)
    g.stepped.connect(seen.append)
    press(g, Qt.Key.Key_Right)
    press(g, Qt.Key.Key_Left)
    press(g, Qt.Key.Key_Return)
    press(g, Qt.Key.Key_Return)
    assert seen == [0, 1, 0, 1, 2] and g.b_next.text() == "Start writing" and g.b_skip.isHidden()
    press(g, Qt.Key.Key_Return)
    assert w.guide is None and all(a.isEnabled() for a in w.writing_actions)
    assert start().guide is None


def test_guide_can_be_skipped_and_asked_for_again(start):
    w = start(guide_seen=False)
    w._escape()
    assert w.guide is None
    w.a_guide.trigger()
    assert w.guide is not None
    w.guide.b_skip.click()
    assert w.guide is None


def test_guide_waits_when_you_came_to_open_a_file(start, tmp_path):
    p = tmp_path / "a.md"
    p.write_text("# A")
    assert start(str(p), guide_seen=False).guide is None
    assert start(reopen=False).guide is not None  # still to come


def test_guide_follows_the_welcome(start, qapp):
    w = start(guide_seen=True)
    w._guide_pending = True
    w.play_welcome()
    assert w.guide is None
    w.welcome._finish()
    assert w.guide is not None


def test_last_step_is_yours_to_play_with(start):
    w = start(guide_seen=False)
    w.guide.show_step(2)
    w.guide.water.go_to("balcony garden")
    assert w.guide.water.center == "balcony garden" and w.guide.step == 2


# ---- the top bar ----
def shown(w):
    return [n for n, _l, _on in w.titlebar.BUTTONS if not w.titlebar.button(n).isHidden()]


def test_bar_starts_short_and_keeps_your_choice(start):
    w = start()
    w.resize(1100, 700)
    assert shown(w) == ["open", "save", "nexus", "view"] and not w.titlebar.b_menu.isHidden()
    w._set_button("theme", True)
    w._set_button("save", False)
    assert shown(w) == ["open", "nexus", "view", "theme"]
    again = start()
    again.resize(1100, 700)
    assert shown(again) == ["open", "nexus", "view", "theme"]


def test_hide_all_and_back(start):
    w = start()
    w.a_bar.trigger()
    assert shown(w) == [] and not w.titlebar.b_menu.isHidden() and not w.titlebar.b_close.isHidden()
    assert shown(start()) == []
    w._set_button("new", True)  # ticking one brings the bar back
    assert "new" in shown(w) and not w.a_bar.isChecked()
    w._set_button("new", False)
    for name in ("open", "save", "nexus", "view"):
        w._set_button(name, False)
    assert shown(w) == [] and shown(start()) == []  # none is a choice too


def test_menu_stays_open_while_you_tick(start, qapp):
    w = start()
    m = w.bar_menu(w)
    m.popup(w.mapToGlobal(w.rect().center()))
    a = m.actions()[0]
    m.setActiveAction(a)
    at = QPointF(m.actionGeometry(a).center())
    m.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease, at, at, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert a.isChecked() and m.isVisible() and "new" in shown(w)
    m.close()


def test_outline_gives_way_in_a_narrow_window(start):
    w = start()
    w._set_button("outline", True)
    w.resize(1100, 700)
    assert "outline" in shown(w)
    w.resize(640, 700)
    assert "outline" not in shown(w)
