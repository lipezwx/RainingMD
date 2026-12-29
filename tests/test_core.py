"""Fast checks for the parts that are easy to break: rendering, smart editing,
the outline and the crash-safe drafts. Run: pytest -q"""
from pathlib import Path


def test_markdown_renders_extensions(qapp):
    from rainingmd.render import md_to_html

    html = md_to_html("# T\n\n~~gone~~\n\n- [ ] todo\n- [x] done\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "<h1>T</h1>" in html
    assert "<s>gone</s>" in html
    assert "☐ todo" in html and "☑ done" in html
    assert "<table" in html


def test_smart_enter_continues_lists(window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent, QTextCursor

    e = window.editor
    e.setPlainText("1. first")
    e.moveCursor(QTextCursor.MoveOperation.End)
    e.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert e.toPlainText() == "1. first\n2. "


def test_outline_skips_code_fences(window):
    window.editor.setPlainText("# One\n\n```\n# not me\n```\n\n## Two\n")
    assert [(lvl, title) for lvl, title, _ in window.headings()] == [(1, "One"), (2, "Two")]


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


def test_brand_mark_matches_svg_box(qapp):
    from rainingmd.theme import brand_path

    r = brand_path().boundingRect()
    # centred in the 512 box: equal side margins, the bulb a touch low
    assert abs(r.center().x() - 256) < 2 and 252 <= r.center().y() <= 266
    assert r.top() >= 70 and r.bottom() <= 450


def test_assets_present():
    root = Path(__file__).resolve().parent.parent / "assets"
    for name in ("logo.svg", "logo.png", "icon.png", "icon.ico", "icon.icns", "brand/mark.svg"):
        assert (root / name).is_file(), name


def test_highlight_renders_outside_code_only(qapp):
    from rainingmd.render import md_to_html

    html = md_to_html("A ==bright== word and `==code==`\n\n```\n==fence==\n```\n")
    assert '<span class="mark">bright</span>' in html
    assert "<code>==code==</code>" in html and "==fence==" in html


def test_every_icon_has_a_file(qapp):
    from rainingmd.chrome import ICON_FILES, _svg_source

    for kind, name in ICON_FILES.items():
        assert "<svg" in _svg_source(name), kind


def test_bar_floats_when_maximised_and_docks_back(window, monkeypatch):
    from rainingmd.chrome import DockBar

    monkeypatch.setattr(window, "isMaximized", lambda: True)
    window._bar_mode()
    assert window.footer.floating and window.layout().indexOf(window.footer) == -1
    assert window.editor.bottom_pad > DockBar.PILL_H
    monkeypatch.setattr(window, "isMaximized", lambda: False)
    window._bar_mode()
    assert not window.footer.floating and window.layout().indexOf(window.footer) != -1
    assert window.editor.bottom_pad == 0


def test_bundled_fonts_resolve(qapp):
    from PySide6.QtGui import QFontInfo
    from rainingmd.theme import MONO_FONTS, READ_FONTS, UI_FONTS, WRITE_FONTS, load_bundled_fonts, make_font

    load_bundled_fonts()
    assert QFontInfo(make_font(UI_FONTS)).family() == "Inter"
    assert QFontInfo(make_font(READ_FONTS)).family() == "Literata"
    assert QFontInfo(make_font(MONO_FONTS)).family() == "iA Writer Mono S"
    f = QFontInfo(make_font(WRITE_FONTS, style="Regular"))
    assert f.family() == "iA Writer Quattro S" and f.styleName() == "Regular"


def test_silent_switches():
    import installer

    for flag in ("--silent", "/S", "/VERYSILENT", "/quiet"):
        assert installer.wants_silent([flag])
    assert not installer.wants_silent([])
    assert not installer.wants_silent(["notes.md", "--uninstall"])


def _payload(tmp_path, monkeypatch, installer):
    """Point Setup at a tiny payload and record the Windows calls instead of making them."""
    import zipfile

    payload = tmp_path / "payload.zip"
    with zipfile.ZipFile(payload, "w") as z:
        z.writestr(installer.EXE_NAME, b"MZ")
        z.writestr("_internal/base.dll", b"x" * 2048)
    calls = []
    dest = tmp_path / "Programs" / "Raining Md"
    monkeypatch.setattr(installer.ui, "resource", lambda _name: str(payload))
    monkeypatch.setattr(installer, "default_dir", lambda: dest)
    monkeypatch.setattr(installer, "installed_dir", lambda: dest)
    monkeypatch.setattr(installer, "make_shortcut", lambda folder, _target: calls.append(folder))
    monkeypatch.setattr(installer, "write_registry", lambda _dest, kb, assoc: calls.append(("registry", kb, assoc)))
    monkeypatch.setattr(installer, "remove_shortcuts", lambda: calls.append("shortcuts removed"))
    monkeypatch.setattr(installer, "remove_registry", lambda: calls.append("registry removed"))
    monkeypatch.setattr(installer, "_powershell", lambda command, wait=True: calls.append(("powershell", wait)))
    return dest, calls


def test_silent_install_then_uninstall(qapp, tmp_path, monkeypatch):
    import installer

    dest, calls = _payload(tmp_path, monkeypatch, installer)
    assert installer.run(silent=True) == 0
    assert (dest / installer.EXE_NAME).read_bytes() == b"MZ"
    assert calls == ["Programs", "Desktop", ("registry", 2, True)]

    calls.clear()
    assert installer.run(uninstall=True, silent=True) == 0
    assert calls == ["shortcuts removed", "registry removed", ("powershell", False)]  # the folder goes last, detached


def test_silent_install_reports_failure(qapp, tmp_path, monkeypatch):
    import installer

    _payload(tmp_path, monkeypatch, installer)
    monkeypatch.setattr(installer.ui, "resource", lambda _name: str(tmp_path / "missing.zip"))
    assert installer.run(silent=True) == 1
