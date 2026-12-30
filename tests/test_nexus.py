"""The Nexus in the window: opening, wandering, writing links, and staying safe."""
import math
import time

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QTextCursor

from rainingmd.links import NoteIndex
from rainingmd.nexus import MAX_DROPS, lay_out, relation
from rainingmd.scene import Camera, Scene


def wait(qapp, until, s=4.0):
    end = time.time() + s
    while not until():
        assert time.time() < end, "timed out"
        qapp.processEvents()
        time.sleep(0.005)


def press(widget, key, text="", mods=Qt.KeyboardModifier.NoModifier):
    widget.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, mods, text))


@pytest.fixture
def notes(tmp_path):
    for name, text in {
        "Rain": "# Rain\n\nSee [[Tea]] and [[Someday]].\n\nThe garden is wet.",
        "Tea": "# Tea\n\n## Black\n\nBack to [[Rain]].", "Garden": "Green.", "Alone": "Nobody links here.",
    }.items():
        (tmp_path / f"{name}.md").write_text(text, encoding="utf-8")
    return tmp_path


@pytest.fixture
def app(qapp, window, notes):
    window.open_path(notes / "Rain.md")
    window.read_folder()
    wait(qapp, lambda: window.graph is not None)
    window.toggle_nexus()
    return window


# ---- layout ----
def test_layout_is_steady_and_ordered_by_distance(notes):
    g = NoteIndex().build(notes)
    a, b = lay_out(g, "rain"), lay_out(g, "rain")
    assert {k: (s.x, s.z) for k, s in a.spots.items()} == {k: (s.x, s.z) for k, s in b.spots.items()}
    assert set(a.spots) | set(a.falling) == set(g.notes) and set(a.falling) == {"alone"}
    assert a.spots["rain"].ring == 0 and a.spots["tea"].ring == a.spots["garden"].ring == a.spots["?someday"].ring == 1
    assert all(math.hypot(s.x, s.z) == pytest.approx(a.rings[s.ring - 1]) for s in a.spots.values() if s.ring)


def test_a_few_neighbours_never_hide_behind_the_cat():
    for n in range(1, 7):
        g = NoteIndex().of_texts({"me": " ".join(f"[[n{i}]]" for i in range(n)), **{f"n{i}": "" for i in range(n)}})
        assert all(s.z > 0 or abs(s.x) > 1.2 for s in lay_out(g, "me").spots.values() if s.ring)


def test_layout_copes_with_big_folders(tmp_path):
    for i in range(700):
        (tmp_path / f"n{i}.md").write_text(f"[[n{i // 7}]]")
    out = lay_out(NoteIndex().build(tmp_path), "n0")
    assert len(out.spots) == MAX_DROPS and out.hidden == 700 - MAX_DROPS


def test_the_camera_frames_the_rings_and_reads_back_its_own_pixels():
    from PySide6.QtCore import QRectF

    c = Camera()
    for w, h in ((900, 700), (420, 640), (1600, 500)):
        box = QRectF(20, 60, w - 40, h - 100)
        c.frame(w, h, 7.5, 2.4, box)
        for a in range(12):
            x, y, _ = c.project(7.5 * math.cos(a), 0, 7.5 * math.sin(a))
            assert box.adjusted(-3, -3, 3, 3).contains(x, y)
    c.yaw, c.pitch, c.zoom = 0.8, 1.1, 1.7
    c.update()
    assert c.project(*c.place(123, 77, 9.0))[:2] == pytest.approx((123, 77))


def test_ties_are_said_in_words(notes):
    g = NoteIndex().build(notes)
    ring = {k: s.ring for k, s in lay_out(g, "rain").spots.items()}
    said = {k: relation(g, "rain", k, ring.get(k, -1)) for k in g.notes}
    assert said == {"rain": "you are here", "tea": "linked both ways", "?someday": "not written yet", "garden": "mentioned, not linked", "alone": "no links yet"}


# ---- in the window ----
def test_opens_on_the_open_note_and_escape_leaves(app):
    v = app.nexus
    assert not v.isHidden() and v.water.center == "rain" and app.titlebar.b_nexus.isChecked()
    assert "Tea" in v.shore.list.toPlainText() and "Garden" in v.shore.list.toPlainText()
    v.search.setText("te")
    app._escape()
    assert not v.isHidden() and v.search.text() == ""
    app._escape()
    assert v.isHidden() and not app.titlebar.b_nexus.isChecked()


def test_formatting_keys_cannot_change_text_behind_the_nexus(app):
    assert app.writing_actions and not any(a.isEnabled() for a in app.writing_actions)
    app.close_nexus()
    assert all(a.isEnabled() for a in app.writing_actions)


def test_wander_then_open(app, notes):
    w = app.nexus.water
    w.go_to("tea")
    assert w.center == "tea" and app.path == notes / "Rain.md"  # looking is not opening
    press(w, Qt.Key.Key_Backspace)
    assert w.center == "rain"
    press(w, Qt.Key.Key_Right)
    press(w, Qt.Key.Key_Return)
    assert w.center in ("tea", "garden", "?someday")
    w.go_to("tea")
    press(w, Qt.Key.Key_Return)
    assert app.path == notes / "Tea.md" and app.nexus.isHidden()


def test_the_mouse_clicks_turns_and_zooms(app):
    app.resize(1100, 760)
    app.show()
    w = app.nexus.water
    w.grab()  # places the drops

    def mouse(kind, at, button=Qt.MouseButton.LeftButton):
        e = QMouseEvent(kind, at, at, button, button, Qt.KeyboardModifier.NoModifier)
        {QEvent.Type.MouseButtonPress: w.mousePressEvent, QEvent.Type.MouseMove: w.mouseMoveEvent, QEvent.Type.MouseButtonRelease: w.mouseReleaseEvent}[kind](e)

    x, y, size = w._at_px["tea"]
    tea = QPointF(x, y - size * 0.4)
    mouse(QEvent.Type.MouseButtonPress, tea)
    mouse(QEvent.Type.MouseMove, tea + QPointF(90, 0))
    mouse(QEvent.Type.MouseButtonRelease, tea + QPointF(90, 0))
    assert w.center == "rain" and w.cam.yaw != 0  # a drag turns the water and is never a click
    w.reset_view()
    w.zoom_by(2)
    assert w.cam.zoom == 2 and w.cam.yaw == 0
    w.reset_view()
    w.grab()
    mouse(QEvent.Type.MouseMove, tea)
    assert w.hover == "tea"
    mouse(QEvent.Type.MouseButtonPress, tea)
    mouse(QEvent.Type.MouseButtonRelease, tea)
    assert w.center == "tea" and not app.nexus.b_back.isHidden() and "Rain" in app.nexus.b_back.text()
    app.nexus.b_back.click()
    assert w.center == "rain" and app.nexus.b_back.isHidden()


def test_hints_leave_once_you_have_done_what_they_say(app):
    v = app.nexus
    assert "Click a drop" in v.hint.text()
    for what in ("click", "turn", "zoom"):
        v.water.touched.emit(what)
    assert v.hint.isHidden() and app.settings.value("nexus_hints") in (False, "false")


def test_without_a_graphics_card_the_picture_is_drawn_flat(qapp, app, monkeypatch):
    monkeypatch.setenv("RAINING_MD_FLAT", "1")
    monkeypatch.setattr(Scene, "_tried", False)
    monkeypatch.setattr(Scene, "_one", None)
    app.resize(1000, 700)
    app.show()
    assert Scene.open() is None
    w = app.nexus.water
    w.scene = None
    wait(qapp, lambda: w._t >= 1)
    img = w.grab().toImage()
    x, y, size = w._at_px["tea"]
    dpr = img.devicePixelRatio()
    assert img.pixelColor(round(x * dpr), round((y - size * 0.3) * dpr)).lightness() > 120  # a cream drop on ink


def test_search_finds_and_enter_goes(app):
    v = app.nexus
    press(v.water, Qt.Key.Key_A, "a")
    v.search.setText("alo")
    assert v.water.matches() == ["alone"]
    v._pick()
    assert v.water.center == "alone" and v.search.text() == ""


def test_an_unwritten_note_is_only_saved_when_you_save(app, notes):
    app._open_from_nexus("?someday")
    p = notes / "Someday.md"
    assert app.path == p and app.editor.toPlainText() == "# Someday\n\n" and not p.exists()
    assert app._write(p) and p.read_text() == "# Someday\n\n"


def test_link_mentions_is_one_undo(qapp, app):
    before = app.editor.toPlainText()
    app._link_mentions()
    assert "The [[garden]] is wet." in app.editor.toPlainText()
    wait(qapp, lambda: "garden" in app.graph.links.get("rain", {}))
    app.editor.undo()
    assert app.editor.toPlainText() == before


def test_unsaved_note_without_a_folder_explains_itself(window):
    window.path = None
    window.toggle_nexus()
    assert not window.nexus.empty.isHidden() and "folder" in window.nexus.empty.text() and not window.nexus.b_empty.isHidden()


# ---- links on the page ----
def test_picker_completes_a_note_name(qapp, app):
    app.close_nexus()
    e = app.editor
    e.setPlainText("\U0001f327 with ")
    e.moveCursor(QTextCursor.MoveOperation.End)
    e.note_names = lambda: ["Garden", "Tea"]
    app.show()
    for ch in "[[te":
        press(e, Qt.Key.Key_T, ch)
    assert e.picking() and e._picker.currentCompletion() == "Tea"
    e._picked("Tea")
    assert e.toPlainText() == "\U0001f327 with [[Tea]]"
    e._picker.popup().hide()


def test_ctrl_click_follows_and_plain_click_does_not(app, notes):
    app.close_nexus()
    app.show()
    e, went = app.editor, []
    e.setPlainText("[[Tea]] and [site](https://example.com)")
    e.link_followed.disconnect()
    e.link_followed.connect(went.append)
    c = QTextCursor(e.document())
    c.setPosition(3)
    at = QPointF(e.cursorRect(c).center())
    for mods in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier):
        e.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, at, at, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, mods))
    assert went == ["note:Tea"]
    c.setPosition(20)
    assert e.link_at(c) == "https://example.com"


def test_following_links_opens_notes_and_headings(app, notes):
    app.follow("note:Tea%23Black")
    assert app.path == notes / "Tea.md" and app.editor.textCursor().block().text() == "## Black"
    app.follow("Rain.md")
    assert app.path == notes / "Rain.md"


def test_links_cannot_start_programs_or_leave_the_folder(app, notes, monkeypatch):
    import rainingmd.window as win

    opened = []
    monkeypatch.setattr(win.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    (notes / "evil.exe").write_text("x")
    for href in ("evil.exe", (notes / "evil.exe").as_uri(), "javascript:alert(1)", "smb://host/x"):
        app.follow(href)
    assert opened == [] and app.path == notes / "Rain.md"
    app.follow("https://example.com/a?b=1")
    assert opened == ["https://example.com/a?b=1"]
    app.follow("note:..%2F..%2Fescape")
    assert app.path == notes / "escape.md"


def test_preview_shows_links_and_exports_drop_them(qapp):
    from rainingmd.render import md_to_html, without_note_links

    html = md_to_html("[[Tea]] [[Tea|a <b> cup]] [[Tea#Black]] `[[code]]` [[#Here]] ![[pic]]\n\n    [[block]]\n")
    assert '<a class="note" href="note:Tea">Tea</a>' in html
    assert 'href="note:Tea">a &lt;b&gt; cup</a>' in html and 'href="note:Tea%23Black">Tea: Black</a>' in html
    assert "<code>[[code]]</code>" in html and "[[block]]" in html and "![[pic]]" in html
    out = without_note_links(html + '<a href="https://x.y">web</a>')
    assert "note:" not in out and "a &lt;b&gt; cup" in out and '<a href="https://x.y">web</a>' in out
