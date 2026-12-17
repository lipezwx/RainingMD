"""Fast checks for the parts that are easy to break: rendering, smart editing,
the outline, the dock, the radio and the crash-safe drafts. Run: pytest -q"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def spin(ms: int = 60):
    """Let queued signals and (reduced-motion) animations run."""
    from PySide6.QtWidgets import QApplication

    end = time.time() + ms / 1000
    while time.time() < end:
        QApplication.processEvents()


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def test_markdown_renders_extensions(qapp):
    from rainingmd.render import md_to_html

    html = md_to_html("# T\n\n~~gone~~\n\n- [ ] todo\n- [x] done\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "<h1>T</h1>" in html
    assert "<s>gone</s>" in html
    assert "☐ todo" in html and "☑ done" in html
    assert "<table" in html


def test_highlight_renders_outside_code_only(qapp):
    from rainingmd.render import md_to_html

    html = md_to_html("A ==bright== word and `==code==`\n\n```\n==fence==\n```\n")
    assert '<span class="mark">bright</span>' in html
    assert "<code>==code==</code>" in html and "==fence==" in html


def test_sectioned_conversion_matches_whole_document(qapp):
    from rainingmd.render import _convert, md_to_html
    from rainingmd.welcome import WELCOME

    long = "Intro\n\n" + "\n".join(f"# Part {i}\n\nSome *text* and ==marks==.\n\n- a\n- b\n\n```\n# not a heading\n```\n" for i in range(12))
    for doc in (long, WELCOME, (ROOT / "README.md").read_text(encoding="utf-8"), (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")):
        assert md_to_html(doc) == _convert(doc)
    # an edit re-uses every untouched section and still matches
    edited = long.replace("Part 5", "Part five")
    assert md_to_html(edited) == _convert(edited)


def test_sections_respect_fences_and_cross_references(qapp):
    from rainingmd.render import sections

    doc = "# A\n\n```\n\n# inside a fence\n~~~\n```\n\n# B\n"
    assert sections(doc) == ["# A\n\n```\n\n# inside a fence\n~~~\n```\n", "# B\n"]
    assert sections("# A\n\nSee [x].\n\n# B\n\n[x]: https://example.com\n") is None  # reference links span sections
    assert sections("# A\n\nNote[^1]\n\n# B\n\n[^1]: here\n") is None  # so do footnotes


# --------------------------------------------------------------------------- #
# Editing
# --------------------------------------------------------------------------- #
def test_smart_enter_continues_lists(window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent, QTextCursor

    e = window.editor
    e.setPlainText("1. first")
    e.moveCursor(QTextCursor.MoveOperation.End)
    e.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert e.toPlainText() == "1. first\n2. "


def test_wrap_adds_and_removes_markers(window):
    from PySide6.QtGui import QTextCursor

    e = window.editor
    e.setPlainText("a calm word")
    c = e.textCursor()
    c.setPosition(2)
    c.setPosition(6, QTextCursor.MoveMode.KeepAnchor)
    e.setTextCursor(c)
    e.wrap("**")
    assert e.toPlainText() == "a **calm** word" and e.textCursor().selectedText() == "calm"
    e.wrap("**")  # the same command again takes the markers off
    assert e.toPlainText() == "a calm word"


def test_outline_skips_code_fences(window):
    window.editor.setPlainText("# One\n\n```\n# not me\n```\n\n## Two\n")
    assert [(lvl, title) for lvl, title, _ in window.editor.headings()] == [(1, "One"), (2, "Two")]


def test_every_writing_command_has_a_button_and_a_shortcut(window):
    from PySide6.QtGui import QKeySequence

    from rainingmd.window import FORMATS

    shortcuts = {a.shortcut().toString() for a in window.actions()}
    for kind, label, key, *_ in FORMATS:
        button = window.dock_items[kind]
        assert label in button.toolTip()
        assert QKeySequence(key).toString() in shortcuts, key


# --------------------------------------------------------------------------- #
# Files and session
# --------------------------------------------------------------------------- #
def test_draft_round_trip(window, tmp_path):
    window.session.save_draft("unsaved words", tmp_path / "a.md")
    text, path = window.session.load_draft()
    assert text == "unsaved words" and path == tmp_path / "a.md"
    window.session.clear_draft()
    assert window.session.load_draft() is None


def test_save_adds_recent_and_clears_draft(window, tmp_path):
    p = tmp_path / "note.md"
    window.editor.setPlainText("hello")
    window.session.save_draft("hello", None)
    assert window._write(p)
    assert p.read_text(encoding="utf-8") == "hello"
    assert window.session.load_draft() is None
    assert window.session.recent()[0] == p


def test_preferences_read_back_as_types(window):
    s = window.session
    s.put("animations", "false")  # how some systems store a False
    assert s.flag("animations") is False and s.flag("never-set") is True
    s.put("font_pt", "15.5")
    assert s.number("font_pt", 13.5) == 15.5 and s.number("missing", 2.0) == 2.0


# --------------------------------------------------------------------------- #
# Look
# --------------------------------------------------------------------------- #
def test_brand_mark_matches_svg_box(qapp):
    from rainingmd.theme import brand_path

    r = brand_path().boundingRect()
    # centred in the 512 box: equal side margins, the bulb a touch low
    assert abs(r.center().x() - 256) < 2 and 252 <= r.center().y() <= 266
    assert r.top() >= 70 and r.bottom() <= 450


def test_assets_present():
    root = ROOT / "assets"
    for name in ("logo.svg", "logo.png", "icon.png", "icon.ico", "icon.icns", "brand/mark.svg"):
        assert (root / name).is_file(), name


def test_every_icon_has_a_file(qapp):
    from rainingmd.chrome import ICON_FILES, _svg_source

    for kind, name in ICON_FILES.items():
        assert "<svg" in _svg_source(name), kind


def test_small_text_meets_wcag_aa_in_both_themes(qapp):
    from rainingmd.theme import DARK, LIGHT, contrast

    for t in (DARK, LIGHT):
        assert contrast(t.subtle, t.bg) >= 4.5 and contrast(t.subtle, t.raised) >= 4.5, t.name
        assert contrast(t.fg, t.bg) >= 7


def test_theme_switch_changes_the_active_theme(window):
    from rainingmd.theme import DARK, LIGHT, active

    from PySide6.QtWidgets import QApplication

    window.apply_theme(LIGHT)
    assert active() is LIGHT and LIGHT.subtle.name() in QApplication.instance().styleSheet()
    window.apply_theme(DARK)
    assert active() is DARK


def test_bundled_fonts_resolve(qapp):
    from PySide6.QtGui import QFontInfo
    from rainingmd.theme import MONO_FONTS, READ_FONTS, UI_FONTS, WRITE_FONTS, load_bundled_fonts, make_font

    load_bundled_fonts()
    assert QFontInfo(make_font(UI_FONTS)).family() == "Inter"
    assert QFontInfo(make_font(READ_FONTS)).family() == "Literata"
    assert QFontInfo(make_font(MONO_FONTS)).family() == "iA Writer Mono S"
    f = QFontInfo(make_font(WRITE_FONTS, style="Regular"))
    assert f.family() == "iA Writer Quattro S" and f.styleName() == "Regular"


# --------------------------------------------------------------------------- #
# The dock
# --------------------------------------------------------------------------- #
def test_dock_floats_in_a_normal_window_and_can_dock(window):
    from rainingmd.chrome import DockBar

    window.resize(1100, 760)
    window.show()
    spin()
    assert not window.isMaximized()
    assert window.footer.floating and window.layout().indexOf(window.footer) == -1
    assert window.editor.bottom_pad >= DockBar.PILL_H
    pill = window.footer.geometry().adjusted(DockBar.SHADOW, DockBar.SHADOW, -DockBar.SHADOW, -DockBar.SHADOW)
    assert window.splitter.geometry().contains(pill)  # over the page, inside the window
    window.session.put("floating_bar", False)
    window._dock_mode()
    assert not window.footer.floating and window.layout().indexOf(window.footer) != -1
    assert window.editor.bottom_pad == 0


def test_dock_trims_tools_to_fit_a_narrow_window(window):
    window.show()
    window.resize(1300, 760)
    spin()
    assert window._dock_hidden == set()
    window.resize(560, 600)
    spin()
    assert window._dock_hidden  # something stepped out
    assert window.footer.width() <= window.splitter.width()
    assert window.dock_items["bold"].isVisible()  # the essentials always stay


def test_dock_rests_while_typing_and_wakes(window):
    window.show()
    spin()
    window.footer.rest()
    spin(80)
    assert window.footer.presence < 0.5
    window.footer.wake()
    spin(80)
    assert window.footer.presence == 1.0 and window.footer.graphicsEffect() is None


# --------------------------------------------------------------------------- #
# The radio (no network: the finder is replaced)
# --------------------------------------------------------------------------- #
LISTING = {
    "channel": "sloppyboy radio",
    "entries": [
        {"id": "aaaaaaaaaaa", "title": "Short", "duration": 200},
        {"id": "bbbbbbbbbbb", "title": "Long mix", "duration": 3600},
        {"id": "ccccccccccc", "title": "Live now", "live_status": "is_live"},
        {"id": "UCchannel_id_not_a_video", "title": "A channel"},
        None,
    ],
}


def test_candidates_keep_single_videos_only():
    from rainingmd.radio import candidates

    got = candidates(LISTING)
    assert [e["id"] for e in got] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    assert got[0]["channel"] == "sloppyboy radio"


def test_pick_prefers_long_and_unplayed():
    import random

    from rainingmd.radio import candidates, pick

    entries = candidates(LISTING)
    assert pick(entries, (), 20 * 60).id == "bbbbbbbbbbb"
    assert pick(entries, ("bbbbbbbbbbb",), 0, random.Random(1)).id == "aaaaaaaaaaa"
    assert pick(entries, ("bbbbbbbbbbb",), 20 * 60).id == "bbbbbbbbbbb"  # nothing else is long enough
    unknown = [{"id": "ddddddddddd", "title": "Live?", "channel": "", "duration": 0}]
    assert pick(entries + unknown, (), 20 * 60).id == "bbbbbbbbbbb"  # unknown length is not long enough
    assert pick(unknown, (), 20 * 60).id == "ddddddddddd"  # ...unless there is nothing else
    assert pick([], ()) is None


class FakePlayer:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, *a))


def wait_for(radio, timeout=3.0):
    end = time.time() + timeout
    while radio.state == "loading" and time.time() < end:
        spin(10)


def test_radio_plays_in_the_app_when_a_stream_is_found(window, monkeypatch):
    from rainingmd import radio as r

    monkeypatch.setattr(r.Finder, "listing", lambda self, src: r.candidates(LISTING))
    monkeypatch.setattr(r.Finder, "stream", lambda self, track: f"https://audio.example/{track.id}")
    player = FakePlayer()
    monkeypatch.setattr(r.Radio, "_ensure_player", lambda self: setattr(self, "_player", player) or True)
    notices = []
    window.radio.notice.connect(notices.append)
    window.radio.play("vgm")
    assert window.radio.state == "loading"
    for _ in range(50):
        spin(10)
        if ("play",) in player.calls:
            break
    sources = [c[1].toString() for c in player.calls if c[0] == "setSource" and c[1].toString()]
    assert sources and sources[0].startswith("https://audio.example/")
    assert notices and notices[-1].startswith("VGM")
    assert window.radio.track is not None and window.radio.track.id in window.radio._recent


def test_radio_hands_the_track_to_youtube_when_it_cannot_play_here(window, monkeypatch):
    from rainingmd import radio as r

    opened = []
    monkeypatch.setattr(r.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setattr(r.Finder, "listing", lambda self, src: r.candidates(LISTING))
    monkeypatch.setattr(r.Radio, "_ensure_player", lambda self: False)
    window.radio.play("lofi")
    wait_for(window.radio)
    assert window.radio.state == "off"
    assert opened == ["https://www.youtube.com/watch?v=bbbbbbbbbbb"]  # the long mix, not the short one


def test_radio_without_yt_dlp_opens_the_station(window, monkeypatch):
    from rainingmd import radio as r

    def no_ytdlp(self, src):
        raise ImportError("yt_dlp")

    opened = []
    monkeypatch.setattr(r.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setattr(r.Finder, "listing", no_ytdlp)
    monkeypatch.setattr(r.Radio, "_ensure_player", lambda self: False)
    window.radio.play("vgm")
    wait_for(window.radio)
    assert opened == [r.STATIONS["vgm"].page] and window.radio.state == "off"


def test_a_newer_press_wins(window, monkeypatch):
    from rainingmd import radio as r

    monkeypatch.setattr(r.Finder, "listing", lambda self, src: (time.sleep(0.05), r.candidates(LISTING))[1])
    monkeypatch.setattr(r.Radio, "_ensure_player", lambda self: False)
    monkeypatch.setattr(r.QDesktopServices, "openUrl", lambda url: None)
    window.radio.play("lofi")
    window.radio.stop()
    spin(200)
    assert window.radio.state == "off" and window.radio.track is None  # the late lofi pick was dropped


def test_start_up_does_not_load_the_music_stack():
    code = (
        "import sys;from PySide6.QtCore import QStandardPaths;QStandardPaths.setTestModeEnabled(True);"
        "from PySide6.QtWidgets import QApplication;app=QApplication([]);"
        "from rainingmd.window import MainWindow;w=MainWindow();w._welcome_pending=False;w.show();app.processEvents();"
        "print(sorted(m for m in ('yt_dlp','PySide6.QtMultimedia','markdown') if m in sys.modules),flush=True);"
        "import os;os._exit(0)"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                         env={**__import__("os").environ, "QT_QPA_PLATFORM": "offscreen"})
    assert out.stdout.strip().splitlines()[-1] == "[]", out.stderr[-500:]
