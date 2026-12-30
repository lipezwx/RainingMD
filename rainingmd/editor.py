"""The writing surface: Markdown colouring, smart lists, focus mode and the find bar."""
from __future__ import annotations

import bisect
import re

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from .chrome import Bar, IconButton
from .links import RE_WIKI, from_u16, to_u16
from .render import note_href
from . import motion

# --------------------------------------------------------------------------- #
# Markdown syntax colouring
# --------------------------------------------------------------------------- #
class MdHighlighter(QSyntaxHighlighter):
    RE_FENCE = re.compile(r"^\s*(```|~~~)")
    RE_HEAD = re.compile(r"^(#{1,6})(\s+)(.*)$")
    RE_QUOTE = re.compile(r"^\s*(>\s?)+")
    RE_LIST = re.compile(r"^\s*([-*+]|\d+[.)])\s+(\[[ xX]\]\s+)?")
    RE_HR = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
    RE_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
    RE_ITAL_A = re.compile(r"(?<![*\w])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?!\*)")
    RE_ITAL_U = re.compile(r"(?<![_\w])_(?=[^\s_])([^_\n]+?)(?<=[^\s_])_(?![_\w])")
    RE_STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
    RE_LINK = re.compile(r"!?\[([^\]\n]*)\]\(([^)\n]*)\)")
    RE_URL = re.compile(r"https?://[^\s)>\]]+")
    RE_CODE = re.compile(r"`[^`\n]+`")
    RE_MARK = re.compile(r"==(?=\S)(.+?)(?<=\S)==")

    def __init__(self, doc):
        super().__init__(doc)
        self.set_theme(DARK)

    def set_theme(self, t: Theme):
        def fmt(color=None, bold=False, italic=False, strike=False, underline=False, bg=None):
            f = QTextCharFormat()
            if color is not None:
                f.setForeground(color)
            if bg is not None:
                f.setBackground(bg)
            if bold:
                f.setFontWeight(700)
            f.setFontItalic(italic)
            # iA Writer's files all say weight 400, so faces are picked by name
            if bold or italic:
                f.setFontStyleName("Bold Italic" if bold and italic else "Bold" if bold else "Italic")
            f.setFontStrikeOut(strike)
            f.setFontUnderline(underline)
            return f

        self.f_marker = fmt(t.muted)
        self.f_head = fmt(t.fg, bold=True)
        self.f_bold = fmt(t.fg, bold=True)
        self.f_ital = fmt(t.fg, italic=True)
        self.f_strike = fmt(t.muted, strike=True)
        self.f_link = fmt(t.fg, underline=True)
        self.f_url = fmt(t.muted)
        self.f_quote = fmt(t.soft, italic=True)
        self.f_list = fmt(t.muted, bold=True)
        self.f_code = fmt(t.fg, bg=t.panel2)
        self.f_fence = fmt(t.soft, bg=t.panel)
        self.f_mark = fmt(t.fg, bg=t.mark)
        self.rehighlight()

    RE_ASTRAL = re.compile("[\U00010000-\U0010FFFF]")

    def highlightBlock(self, text: str):
        # Qt counts UTF-16 units; Python counts code points. They only differ
        # when the line has emoji or other astral characters (found by one
        # C-level regex scan instead of a Python loop over every character).
        astral = [m.start() for m in self.RE_ASTRAL.finditer(text)] if text else []

        def u16(i: int) -> int:  # python index -> UTF-16 index
            return i + bisect.bisect_left(astral, i) if astral else i

        def put(s: int, e: int, f: QTextCharFormat):
            self.setFormat(u16(s), u16(e) - u16(s), f)

        in_code = self.previousBlockState() == 1
        if self.RE_FENCE.match(text):
            self.setCurrentBlockState(0 if in_code else 1)
            put(0, len(text), self.f_fence)
            return
        if in_code:
            self.setCurrentBlockState(1)
            put(0, len(text), self.f_fence)
            return
        self.setCurrentBlockState(0)

        if not text:
            return
        m = self.RE_HEAD.match(text) if text[0] == "#" else None
        if m:
            put(m.end(2), len(text), self.f_head)
            put(0, m.end(1), self.f_marker)
            return
        if self.RE_HR.match(text):
            put(0, len(text), self.f_marker)
            return
        m = self.RE_QUOTE.match(text)
        if m:
            put(0, len(text), self.f_quote)
            put(0, m.end(), self.f_marker)
        m = self.RE_LIST.match(text)
        if m:
            put(0, m.end(), self.f_list)

        # Cheap substring checks skip regex passes that cannot match; most
        # lines of prose contain none of these characters.
        star, under = "*" in text, "_" in text
        if star or under:
            for m in self.RE_BOLD.finditer(text):
                put(m.start(), m.end(), self.f_bold)
                put(m.start(), m.start() + 2, self.f_marker)
                put(m.end() - 2, m.end(), self.f_marker)
            for rx, ok in ((self.RE_ITAL_A, star), (self.RE_ITAL_U, under)):
                if not ok:
                    continue
                for m in rx.finditer(text):
                    put(m.start(), m.end(), self.f_ital)
                    put(m.start(), m.start() + 1, self.f_marker)
                    put(m.end() - 1, m.end(), self.f_marker)
        if "~~" in text:
            for m in self.RE_STRIKE.finditer(text):
                put(m.start(), m.end(), self.f_strike)
        if "http" in text:
            for m in self.RE_URL.finditer(text):
                put(m.start(), m.end(), self.f_url)
        if "](" in text:
            for m in self.RE_LINK.finditer(text):
                put(m.start(), m.end(), self.f_url)
                put(m.start(1), m.end(1), self.f_link)
        if "[[" in text:
            for m in RE_WIKI.finditer(text):
                put(m.start(), m.end(), self.f_marker)
                shown = 3 if m.group(3) else 1 if m.group(1).strip() else 2  # underline what the reader will see
                if m.group(shown):
                    put(m.start(shown), m.end(shown), self.f_link)
        if "==" in text:
            for m in self.RE_MARK.finditer(text):
                put(m.start(), m.end(), self.f_mark)
                put(m.start(), m.start() + 2, self.f_marker)
                put(m.end() - 2, m.end(), self.f_marker)
        if "`" in text:
            for m in self.RE_CODE.finditer(text):
                put(m.start(), m.end(), self.f_code)


# --------------------------------------------------------------------------- #
# Editor
# --------------------------------------------------------------------------- #
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])(\s+)(\[[ xX]\]\s+)?")
QUOTE_RE = re.compile(r"^(\s*>\s?)+")
PARA = "\u2029"
NOTE_OPEN_RE = re.compile(r"(?<!!)\[\[([^\[\]|#\n]*)$")  # a [[ being typed, up to the cursor


class MdEdit(QPlainTextEdit):
    link_followed = Signal(str)  # note:Name, https://... or a path

    def __init__(self):
        super().__init__()
        self.note_names = lambda: []  # the window fills this in from the notes folder
        self._picker: QCompleter | None = None
        self.setMouseTracking(True)   # the pointer turns into a hand over links while Ctrl is down
        self.theme = DARK
        self.focus_mode = False
        self.font_pt = 13.5
        self.bottom_pad = 0  # room kept free under the text for the floating bar
        self._col = 0.0
        self._margins = None
        self._focus_key = None
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setCursorWidth(2)
        self.setPlaceholderText("Start writing\u2026")
        self.highlighter = MdHighlighter(self.document())
        self.cursorPositionChanged.connect(self._on_cursor)
        self.document().blockCountChanged.connect(self._on_blocks)
        self.set_font_pt(self.font_pt)

    # ---- appearance ----
    def set_font_pt(self, pt: float):
        self.font_pt = pt
        f = make_font(WRITE_FONTS, pt, style="Regular")
        self.setFont(f)
        fm = QFontMetricsF(f)
        self.setTabStopDistance(4 * fm.horizontalAdvance(" "))
        # a comfortable measure: about 66 characters of running text
        self._col = fm.averageCharWidth() * 66
        self._relayout()

    def apply_theme(self, t: Theme):
        self.theme = t
        pal = self.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            pal.setColor(group, QPalette.ColorRole.Base, t.bg)
            pal.setColor(group, QPalette.ColorRole.Text, t.fg)
            pal.setColor(group, QPalette.ColorRole.Highlight, mix(t.bg, t.fg, 0.24))
            pal.setColor(group, QPalette.ColorRole.HighlightedText, t.fg)
            pal.setColor(group, QPalette.ColorRole.PlaceholderText, t.muted)
        self.setPalette(pal)
        self.highlighter.set_theme(t)
        self.update_extras(force=True)

    def _relayout(self):
        side = max(28, int((self.width() - self._col) / 2))
        vert = 44 if self.height() > 360 else 16
        m = (side, vert, side, vert + self.bottom_pad)
        if m != self._margins:  # avoid a full relayout when nothing moved
            self._margins = m
            self.setViewportMargins(*m)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def set_bottom_pad(self, px: int):
        self.bottom_pad = px
        self._relayout()

    # ---- focus mode and typewriter scrolling ----
    def set_focus_mode(self, on: bool):
        self.focus_mode = on
        self.setCenterOnScroll(on)
        self.update_extras(force=True)
        if on:
            QTimer.singleShot(0, self._center_cursor)

    def _on_blocks(self, *_):
        if self.focus_mode:
            self.update_extras()

    def _on_cursor(self):
        self.update_extras()
        if self.focus_mode:
            QTimer.singleShot(0, self._center_cursor)

    def _center_cursor(self):
        r = self.cursorRect()
        sb = self.verticalScrollBar()
        sb.setValue(sb.value() + r.center().y() - self.viewport().height() // 2)

    def update_extras(self, force: bool = False):
        """Dim everything but the current paragraph. The selections are text
        cursors, so they follow edits on their own; they are only rebuilt when
        the cursor moves to another paragraph, not on every keystroke."""
        if not self.focus_mode:
            if self._focus_key is not None or force:
                self._focus_key = None
                self.setExtraSelections([])
            return
        doc = self.document()
        cur = self.textCursor()
        # positionInBlock()==0 is part of the key: text typed at the very start
        # of a paragraph would otherwise be swallowed by the "before" range.
        key = (cur.blockNumber(), cur.positionInBlock() == 0, doc.blockCount(), self.theme.name)
        if key == self._focus_key and not force:
            return
        self._focus_key = key
        sels = []
        blk = cur.block()
        fmt = QTextCharFormat()
        fmt.setForeground(self.theme.dim)
        end_doc = max(0, doc.characterCount() - 1)
        start = blk.position()
        after = min(end_doc, blk.position() + blk.length())
        if start > 0:
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(doc)
            c.setPosition(0)
            c.setPosition(start, QTextCursor.MoveMode.KeepAnchor)
            s.cursor, s.format = c, fmt
            sels.append(s)
        if after < end_doc:
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(doc)
            c.setPosition(after)
            c.setPosition(end_doc, QTextCursor.MoveMode.KeepAnchor)
            s.cursor, s.format = c, fmt
            sels.append(s)
        self.setExtraSelections(sels)

    # ---- input ----
    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            step = 1 if e.angleDelta().y() > 0 else -1
            win = self.window()
            if hasattr(win, "zoom"):
                win.zoom(step)
            e.accept()
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        key, mods = e.key(), e.modifiers()
        if self.picking() and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Escape):
            e.ignore()  # these belong to the list of notes
            return
        plain = not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier))
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and plain and self._smart_enter():
            return
        if key == Qt.Key.Key_Tab and plain and not self.textCursor().hasSelection():
            self.insertPlainText("    ")
            return
        super().keyPressEvent(e)
        if e.text() or self.picking():
            self.suggest_notes()

    # ---- links between notes ----
    def picking(self) -> bool:
        return self._picker is not None and self._picker.popup().isVisible()

    def _before_cursor(self) -> tuple[str, int]:
        c = self.textCursor()
        line = c.block().text()
        return line, from_u16(line, c.positionInBlock())

    def suggest_notes(self):
        """Offer note names while a [[ is being typed."""
        line, col = self._before_cursor()
        m = NOTE_OPEN_RE.search(line[:col]) if "[[" in line else None
        want = m.group(1).strip().casefold() if m else ""
        names = [n for n in self.note_names() if want in n.casefold()] if m else []
        names.sort(key=lambda n: not n.casefold().startswith(want))  # names that start this way come first
        if not names:  # nothing by that name yet: fine, it becomes a note to write
            if self.picking():
                self._picker.popup().hide()
            return
        if self._picker is None:
            pk = self._picker = QCompleter(self)
            pk.setModel(QStringListModel(pk))
            pk.setWidget(self)
            pk.setMaxVisibleItems(7)
            pk.popup().setObjectName("notes")
            pk.activated.connect(self._picked)
        self._picker.model().setStringList(names)
        self._picker.setCompletionPrefix("")
        self._picker.popup().setCurrentIndex(self._picker.completionModel().index(0, 0))
        r = self.cursorRect().translated(self.viewport().pos())
        r.setWidth(300)
        r.adjust(0, 0, 0, 6)
        self._picker.complete(r)
        popup = self._picker.popup()  # Qt leaves the list's own padding out of its height
        rows = min(self._picker.maxVisibleItems(), len(names))
        popup.resize(popup.width(), popup.sizeHintForRow(0) * rows + 12)

    def _picked(self, name: str):
        line, col = self._before_cursor()
        m = NOTE_OPEN_RE.search(line[:col])
        if not m:
            return
        c = self.textCursor()
        base = c.block().position()
        closed = line[col:].startswith("]]")
        c.beginEditBlock()
        c.setPosition(base + to_u16(line, m.start(1)))
        c.setPosition(base + to_u16(line, col + (2 if closed else 0)), QTextCursor.MoveMode.KeepAnchor)
        c.insertText(name + "]]")
        c.endEditBlock()
        self.setTextCursor(c)

    def insert_note_link(self):
        """[[ ]] around the selection, or an empty pair with the list of notes open."""
        self.wrap("[[", "]]")
        if not self.textCursor().hasSelection():
            self.suggest_notes()

    def link_at(self, c: QTextCursor) -> str:
        """The link under a text cursor, in the form the preview uses, or \"\"."""
        line = c.block().text()
        col = from_u16(line, c.positionInBlock())
        for rx in (RE_WIKI, MdHighlighter.RE_LINK, MdHighlighter.RE_URL):
            for m in rx.finditer(line):
                if m.start() <= col <= m.end():
                    if rx is RE_WIKI:
                        return note_href(m.group(1).strip(), (m.group(2) or "").strip())
                    return m.group(2).split(' "')[0].strip(" <>") if rx is MdHighlighter.RE_LINK else m.group(0).rstrip(".,;:!?")
        return ""

    def follow_link(self):
        """Ctrl+Enter: go where the link under the cursor goes."""
        href = self.link_at(self.textCursor())
        if href:
            self.link_followed.emit(href)

    def _over_link(self, e) -> str:
        if not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return ""
        c = self.cursorForPosition(e.position().toPoint())
        # past the end of a line the nearest character is still that line's last one
        return self.link_at(c) if self.cursorRect(c).adjusted(-24, 0, 24, 0).contains(e.position().toPoint()) else ""

    def mouseMoveEvent(self, e):
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if self._over_link(e) else Qt.CursorShape.IBeamCursor)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        href = self._over_link(e) if e.button() == Qt.MouseButton.LeftButton else ""
        if href:
            self.link_followed.emit(href)
            return
        super().mousePressEvent(e)

    def _smart_enter(self) -> bool:
        c = self.textCursor()
        if c.hasSelection():
            return False
        line, col = c.block().text(), c.positionInBlock()
        if col != len(line):
            return False
        m = LIST_RE.match(line)
        if m:
            if not line[m.end():].strip():
                c.select(QTextCursor.SelectionType.LineUnderCursor)
                c.removeSelectedText()
                self.setTextCursor(c)
                return True
            marker = m.group(2)
            if marker[:-1].isdigit():
                marker = f"{int(marker[:-1]) + 1}{marker[-1]}"
            task = "[ ] " if m.group(4) else ""
            c.insertText("\n" + m.group(1) + marker + m.group(3) + task)
            self.setTextCursor(c)
            self.ensureCursorVisible()
            return True
        q = QUOTE_RE.match(line)
        if q:
            if not line[q.end():].strip():
                c.select(QTextCursor.SelectionType.LineUnderCursor)
                c.removeSelectedText()
            else:
                c.insertText("\n" + q.group(0))
            self.setTextCursor(c)
            self.ensureCursorVisible()
            return True
        return False

    # ---- formatting commands ----
    def wrap(self, left: str, right: str | None = None):
        right = left if right is None else right
        c = self.textCursor()
        c.beginEditBlock()
        if c.hasSelection():
            s, e = c.selectionStart(), c.selectionEnd()
            text = self.toPlainText()
            if text[max(0, s - len(left)):s] == left and text[e:e + len(right)] == right:
                c.setPosition(e)
                c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, len(right))
                c.removeSelectedText()
                c.setPosition(s)
                c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(left))
                c.removeSelectedText()
                c.setPosition(s - len(left))
                c.setPosition(e - len(left), QTextCursor.MoveMode.KeepAnchor)
            else:
                sel = c.selectedText()
                c.insertText(left + sel + right)
                c.setPosition(s + len(left))
                c.setPosition(s + len(left) + len(sel), QTextCursor.MoveMode.KeepAnchor)
        else:
            c.insertText(left + right)
            c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, len(right))
        c.endEditBlock()
        self.setTextCursor(c)
        self.setFocus()

    def toggle_prefix(self, prefix: str):
        c = self.textCursor()
        doc = self.document()
        blk = doc.findBlock(c.selectionStart())
        last = doc.findBlock(c.selectionEnd()).blockNumber()
        blocks = []
        while blk.isValid() and blk.blockNumber() <= last:
            blocks.append(blk)
            blk = blk.next()
        remove = all(b.text().startswith(prefix) for b in blocks)
        c.beginEditBlock()
        for b in blocks:
            cur = QTextCursor(b)
            if remove:
                cur.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, len(prefix))
                cur.removeSelectedText()
            else:
                cur.insertText(prefix)
        c.endEditBlock()
        self.setFocus()

    def cycle_heading(self):
        c = self.textCursor()
        blk = c.block()
        m = re.match(r"^(#{1,6})\s+", blk.text())
        cur = QTextCursor(blk)
        c.beginEditBlock()
        if m:
            n = len(m.group(1))
            cur.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, m.end())
            cur.insertText("" if n >= 3 else "#" * (n + 1) + " ")
        else:
            cur.insertText("# ")
        c.endEditBlock()
        self.setFocus()

    def insert_code(self):
        sel = self.textCursor().selectedText()
        if PARA in sel:
            self.textCursor().insertText("```\n" + sel.replace(PARA, "\n") + "\n```")
        else:
            self.wrap("`")

    def insert_link(self):
        c = self.textCursor()
        sel = c.selectedText()
        c.insertText(f"[{sel}](url)")
        end = c.position()
        c.setPosition(end - 4)
        c.setPosition(end - 1, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(c)
        self.setFocus()
# --------------------------------------------------------------------------- #
# Find bar
# --------------------------------------------------------------------------- #
class FindBar(Bar):
    def __init__(self, editor: MdEdit):
        super().__init__("top")
        self.editor = editor
        self.setMaximumHeight(50)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 12, 0)
        lay.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Find in document")
        self.edit.setMaximumWidth(360)
        self.info = QLabel("")
        self.info.setObjectName("stat")
        self.b_prev = IconButton("up", "Previous match", (32, 32), icon_px=17)
        self.b_next = IconButton("down", "Next match (Enter)", (32, 32), icon_px=17)
        self.b_close = IconButton("dismiss", "Close (Esc)", (32, 32), icon_px=17)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.b_prev)
        lay.addWidget(self.b_next)
        lay.addSpacing(8)
        lay.addWidget(self.info)
        lay.addStretch(2)
        lay.addWidget(self.b_close)
        self.edit.returnPressed.connect(lambda: self._go(False))
        self.edit.textChanged.connect(self._changed)
        self.b_next.clicked.connect(lambda _=False: self._go(False))
        self.b_prev.clicked.connect(lambda _=False: self._go(True))
        self.b_close.clicked.connect(lambda _=False: self.close_bar())

    def sizeHint(self):
        h = super().sizeHint()
        h.setHeight(50)
        return h

    def open_bar(self):
        sel = self.editor.textCursor().selectedText()
        if sel and PARA not in sel:
            self.edit.setText(sel)
        if not self.isVisible():  # slide up out of the footer
            self.setMaximumHeight(0)
            self.show()
            motion.animate(self, motion.MEDIUM, lambda t: self.setMaximumHeight(round(50 * t)))
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self):
        self.editor.setFocus()
        motion.animate(self, motion.FAST, lambda t: self.setMaximumHeight(round(50 * (1 - t))), self._closed)

    def _closed(self):
        self.hide()
        self.setMaximumHeight(50)

    def _changed(self, text: str):
        if not text:
            self.info.setText("")
            return
        n = self.editor.toPlainText().lower().count(text.lower())
        self.info.setText(f"{n} found" if n else "No results")
        c = self.editor.textCursor()
        c.setPosition(c.selectionStart())
        self.editor.setTextCursor(c)
        self._go(False)

    def _go(self, backward: bool):
        text = self.edit.text()
        if not text:
            return
        back = QTextDocument.FindFlag.FindBackward

        def attempt() -> bool:
            return self.editor.find(text, back) if backward else self.editor.find(text)

        if not attempt():
            c = self.editor.textCursor()
            c.movePosition(QTextCursor.MoveOperation.End if backward else QTextCursor.MoveOperation.Start)
            self.editor.setTextCursor(c)
            attempt()
