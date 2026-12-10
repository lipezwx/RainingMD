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
    assert 90 <= r.left() <= 110 and 75 <= r.top() <= 95 and r.right() <= 420 and r.bottom() <= 505


def test_assets_present():
    root = Path(__file__).resolve().parent.parent / "assets"
    for name in ("logo.svg", "logo.png", "icon.png", "icon.ico", "icon.icns", "brand/mark.svg"):
        assert (root / name).is_file(), name
