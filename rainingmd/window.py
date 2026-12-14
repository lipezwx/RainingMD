"""The main window: wires editor, preview, chrome, files and settings together."""
from __future__ import annotations

import html as htmllib
import re
import sys
from pathlib import Path

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME, APP_VERSION, ORG_NAME
from .theme import *  # noqa: F401,F403
from .chrome import *  # noqa: F401,F403
from .editor import *  # noqa: F401,F403
from .render import *  # noqa: F401,F403
from .welcome import *  # noqa: F401,F403
from . import motion
from .motion import Crossfade, Toast
from .session import Session

# --------------------------------------------------------------------------- #
# Main window
# --------------------------------------------------------------------------- #
VIEW_TIPS = ["Writing only. Click for side-by-side preview", "Side by side. Click for the finished page", "Finished page. Click to go back to writing"]
VIEW_NAMES = ["Writing", "Side by side", "Finished page"]
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
MD_FILTER = "Markdown (*.md *.markdown *.mdown);;Text (*.txt);;All files (*)"


class MainWindow(Rounded, QWidget):
    render_requested = Signal(int, str, str, str)

    # Margin around the content that acts as the resize border. Windows gets
    # native resize edges from WM_NCHITTEST; elsewhere the window manager is
    # asked to resize via startSystemResize (X11, Wayland and macOS).
    EDGE = 1 if IS_WIN else 5

    def __init__(self, path: str | None = None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self._round_setup()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(resource("icon.png"))))
        self.setMinimumSize(560, 420)
        self.resize(1120, 780)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)  # cursor feedback on the resize border

        self.settings = QSettings(ORG_NAME, APP_NAME)
        self.path: Path | None = None
        self.view_mode = 0
        self._was_max = False
        self._compact = None
        self.welcome: WelcomeOverlay | None = None
        self.session = Session(self.settings)
        motion.REDUCED["on"] = motion.REDUCED["on"] or self.settings.value("animations", True) in (False, "false")
        self._ready = False  # no transitions while the window is being built
        self._welcome_pending = not (path and Path(path).is_file()) and self.settings.value("welcome", True) not in (False, "false")
        self.theme = LIGHT if self.settings.value("theme", "dark") == "light" else DARK
        try:
            pt = float(self.settings.value("font_pt", 13.5))
        except (TypeError, ValueError):
            pt = 13.5

        self.titlebar = TitleBar(self)
        self.editor = MdEdit()
        self.preview = Preview()
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.editor)
        self.splitter.addWidget(self.preview)
        self.findbar = FindBar(self.editor)
        self.findbar.hide()
        self.footer = self._build_footer()

        root = QVBoxLayout(self)
        root.setContentsMargins(*(self.EDGE,) * 4)
        root.setSpacing(0)
        root.addWidget(self.titlebar)
        root.addWidget(self.splitter, 1)
        root.addWidget(self.findbar)
        root.addWidget(self.footer)

        self.toast = Toast(self)
        for w in (self.titlebar, self.footer, self.findbar):
            w.setCursor(Qt.CursorShape.ArrowCursor)
        self.waves = WaveOverlay(self)
        self.splitter.installEventFilter(self)

        self._build_actions()
        # Expensive work (preview render, word count) waits for a pause in
        # typing; the pause grows with the document so big files stay snappy.
        self.pv_timer = QTimer(self, singleShot=True, interval=160)
        self.pv_timer.timeout.connect(self.refresh_preview)
        self.wc_timer = QTimer(self, singleShot=True, interval=120)
        self.wc_timer.timeout.connect(self.update_words)
        # Relabelling the footer forces a layout pass, so even the line/column
        # readout is coalesced: one update per burst of keys, not per key.
        self.pos_timer = QTimer(self, singleShot=True, interval=45)
        self.pos_timer.timeout.connect(self.update_position)
        # Unsaved writing is copied to disk a moment after you stop typing, so a
        # crash, power cut or forced restart never costs more than a sentence.
        self.draft_timer = QTimer(self, singleShot=True, interval=1500)
        self.draft_timer.timeout.connect(self._save_draft)

        # Background Markdown conversion; only the newest request is shown.
        self._rseq = 0
        self._html_src: str | None = None
        self._html = ""
        self._rthread = QThread(self)
        self._worker = RenderWorker()
        self._worker.moveToThread(self._rthread)
        self.render_requested.connect(self._worker.render)
        self._worker.done.connect(self._rendered)
        self.preview.dispose = self._dispose_doc
        self._rthread.start()

        self.editor.textChanged.connect(self._text_changed)
        self.editor.cursorPositionChanged.connect(self.pos_timer.start)
        self.editor.selectionChanged.connect(self.wc_timer.start)
        self.editor.verticalScrollBar().valueChanged.connect(self._sync_scroll)
        self.editor.document().modificationChanged.connect(self._update_title)

        tb = self.titlebar
        tb.b_new.clicked.connect(lambda _=False: self.new_file())
        tb.b_open.clicked.connect(lambda _=False: self.open_dialog())
        tb.b_save.clicked.connect(lambda _=False: self.save())
        tb.b_view.clicked.connect(lambda _=False: self.cycle_view())
        self.b_focus.clicked.connect(lambda checked=False: self.set_focus_mode(checked))
        tb.b_theme.clicked.connect(lambda _=False: self.toggle_theme())
        tb.b_menu.clicked.connect(lambda _=False: self.show_menu())
        tb.b_outline.clicked.connect(lambda _=False: self.show_outline())

        QShortcut(QKeySequence("Escape"), self, activated=self._escape)

        self.editor.set_font_pt(pt)
        self.apply_theme(self.theme)
        self.set_view(0)

        geo = self.settings.value("geometry")
        if geo is not None:
            try:
                self.restoreGeometry(geo)
            except TypeError:
                pass

        self._restore_start(path)
        self._update_title()
        self.update_stats()
        self._ready = True

    def _restore_start(self, path: str | None):
        """Start where the writer left off: the file they asked for, else any
        unsaved writing from last time, else the last file, else the welcome page."""
        if path and Path(path).is_file():
            self.open_path(Path(path))
            return
        draft = self.session.load_draft()
        if draft is not None:
            text, dpath = draft
            self.path = dpath if dpath and dpath.parent.is_dir() else None
            self.editor.setPlainText(text)
            self.editor.document().clearUndoRedoStacks()
            self.editor.document().setModified(True)
            self._welcome_pending = False
            QTimer.singleShot(600, lambda: self.notify("Unsaved writing recovered"))
            return
        last = self.session.recent()
        if last and self.settings.value("reopen", True) not in (False, "false"):
            self.open_path(last[0])
            self._welcome_pending = False
            return
        self.editor.setPlainText(WELCOME)
        self.editor.document().setModified(False)
        self.editor.document().clearUndoRedoStacks()

    # ---- feedback ----
    def notify(self, text: str):
        self.toast.show_message(text, self.theme)

    def toast_bottom(self) -> int:
        if not self.footer.isVisible():
            return self.height() - 24
        if self.footer.floating:
            return self.footer.geometry().top() + DockBar.SHADOW - 6
        return self.footer.geometry().top()

    # ---- overlays and adaptive layout ----
    def eventFilter(self, obj, e):
        if obj is self.splitter and e.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self._place_overlays()
        return super().eventFilter(obj, e)

    def _place_overlays(self):
        self.waves.place(self.splitter.geometry())
        self.waves.raise_()
        if self.footer.floating:
            area = self.splitter.geometry()
            w = min(self.footer.sizeHint().width(), area.width() - 24)
            h = self.footer.height()
            self.footer.setGeometry(area.center().x() - w // 2 + 1, area.bottom() - h - 6, w, h)
            self.footer.raise_()
        if self.toast.isVisible():
            self.toast._place()
            self.toast.raise_()
        if self.welcome is not None:
            top = self.titlebar.geometry().bottom() + 1 if self.titlebar.isVisible() else 0
            m = self.layout().contentsMargins()
            self.welcome.setGeometry(m.left(), top, self.width() - m.left() - m.right(), self.height() - top - m.bottom())
            self.welcome.radius = max(0.0, self._round_r() - 1) if self._corner == "alpha" else 0.0
            self.welcome.raise_()
            self.waves.raise_()

    def _adapt(self):
        """Trim chrome as the window narrows so nothing collides or clips."""
        w = self.width()
        compact = 0 if w >= 900 else 1 if w >= 720 else 2
        if compact == self._compact:
            return
        self._compact = compact
        self.titlebar.title.setVisible(compact < 2)
        self._update_title()
        self.titlebar.b_outline.setVisible(compact < 2)
        for b in self.fmt_buttons[6:8]:  # code and link stay in the shortcuts and menu
            b.setVisible(compact < 2)
        self.update_words()

    def play_welcome(self):
        if self.welcome is not None:
            return
        self.welcome = WelcomeOverlay(self, self.theme)
        self.welcome.finished.connect(self._welcome_done)
        self._place_overlays()
        self.welcome.start()
        self.waves.raise_()  # the waves stay visible over the welcome screen

    def _welcome_done(self):
        self.welcome = None
        self.editor.setFocus()

    def _set_welcome_on_start(self, on: bool):
        self.settings.setValue("welcome", bool(on))

    # ---- construction helpers ----
    def _build_footer(self) -> DockBar:
        """The writing tools, in three groups: text style, blocks, and the two
        reading aids (highlight and focus). Words and reading time on the right."""
        bar = DockBar()
        lay = bar.row
        e = self.editor
        self.fmt_buttons, self.fmt_dividers = [], []
        groups = [
            [
                ("bold", "Bold  (Ctrl+B)", lambda: e.wrap("**")),
                ("italic", "Italic  (Ctrl+I)", lambda: e.wrap("*")),
                ("strike", "Strikethrough  (Ctrl+Shift+X)", lambda: e.wrap("~~")),
                ("heading", "Heading: each click goes one level smaller  (Ctrl+H)", e.cycle_heading),
            ],
            [
                ("quote", "Quote  (Ctrl+Shift+Q)", lambda: e.toggle_prefix("> ")),
                ("list", "List  (Ctrl+Shift+L)", lambda: e.toggle_prefix("- ")),
                ("code", "Code  (Ctrl+Shift+C)", e.insert_code),
                ("link", "Link  (Ctrl+K)", e.insert_link),
            ],
            [("highlight", "Highlight  (Ctrl+Shift+H)", lambda: e.wrap("=="))],
        ]
        for gi, group in enumerate(groups):
            if gi:
                d = Divider()
                lay.addWidget(d)
                self.fmt_dividers.append(d)
            for kind, tip, fn in group:
                b = IconButton(kind, tip, (36, 34), icon_px=17)
                b.clicked.connect(lambda _=False, f=fn: f())
                lay.addWidget(b)
                self.fmt_buttons.append(b)
        self.b_focus = IconButton("focus", "Focus: dim everything but the paragraph you are writing  (Ctrl+Shift+F)", (36, 34), checkable=True, icon_px=17)
        lay.addWidget(self.b_focus)
        self.bar_stretch = QWidget()
        self.bar_stretch.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.bar_stretch.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(self.bar_stretch)
        self.stats_divider = Divider()
        self.stats_divider.hide()  # only the floating pill needs it
        lay.addWidget(self.stats_divider)
        self.lbl_words = QLabel("")
        self.lbl_words.setObjectName("stat")
        lay.addSpacing(6)
        lay.addWidget(self.lbl_words)
        lay.addSpacing(6)
        return bar

    def _bar_mode(self):
        """Maximised: the bar floats as a pill over the page. Otherwise it docks."""
        if not hasattr(self, "bar_stretch"):
            return
        floating = self.isMaximized() and not self.isFullScreen()
        if floating == self.footer.floating:
            return
        root = self.layout()
        if floating:
            root.removeWidget(self.footer)
            self.footer.set_floating(True)
            self.footer.show()
        else:
            self.footer.set_floating(False)
            root.insertWidget(root.indexOf(self.findbar) + 1, self.footer)
        self.bar_stretch.setVisible(not floating)
        self.stats_divider.setVisible(floating)
        self.footer.adjustSize()
        pad = self.footer.height() - DockBar.SHADOW + 8 if floating else 0
        self.editor.set_bottom_pad(pad)
        self.preview.set_bottom_pad(pad)

    def _act(self, text, fn, key=None) -> QAction:
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        a.triggered.connect(lambda _=False, f=fn: f())
        self.addAction(a)
        return a

    def _build_actions(self):
        e = self.editor
        self.a_new = self._act("New", self.new_file, "Ctrl+N")
        self.a_open = self._act("Open\u2026", self.open_dialog, "Ctrl+O")
        self.a_save = self._act("Save", self.save, "Ctrl+S")
        self.a_saveas = self._act("Save as\u2026", self.save_as, "Ctrl+Shift+S")
        self.a_export = self._act("Export as HTML\u2026", self.export_html, "Ctrl+Shift+E")
        self.a_pdf = self._act("Export as PDF\u2026", self.export_pdf, "Ctrl+Shift+D")
        self.a_find = self._act("Find\u2026", self.findbar.open_bar, "Ctrl+F")
        self.a_zin = self._act("Larger text", lambda: self.zoom(1), "Ctrl+=")
        self.a_zout = self._act("Smaller text", lambda: self.zoom(-1), "Ctrl+-")
        self.a_zreset = self._act("Reset text size", lambda: self.zoom(0), "Ctrl+0")
        self.a_focus = self._act("Focus mode", lambda: self.set_focus_mode(not e.focus_mode), "Ctrl+Shift+F")
        self.a_view = self._act("Cycle preview", self.cycle_view, "Ctrl+Shift+P")
        self.a_theme = self._act("Switch light / dark", self.toggle_theme, "Ctrl+Shift+T")
        self.a_zen = self._act("Distraction-free window", self.toggle_zen, "F11")
        self.a_welcome = self._act("Play welcome animation", self.play_welcome)
        self.a_welcome_start = QAction("Welcome animation at start", self, checkable=True)
        self.a_welcome_start.setChecked(self.settings.value("welcome", True) not in (False, "false"))
        self.a_welcome_start.toggled.connect(self._set_welcome_on_start)
        self.a_outline = self._act("Outline\u2026", self.show_outline, "Ctrl+Shift+O")
        self.a_anim = QAction("Animations", self, checkable=True)
        self.a_anim.setChecked(not motion.REDUCED["on"])
        self.a_anim.toggled.connect(self._set_animations)
        self.a_reopen = QAction("Reopen last file at start", self, checkable=True)
        self.a_reopen.setChecked(self.settings.value("reopen", True) not in (False, "false"))
        self.a_reopen.toggled.connect(lambda on: self.settings.setValue("reopen", bool(on)))
        self.a_about = self._act("About Raining Md", self.about)
        self.a_quit = self._act("Quit", self.close, "Ctrl+Q")
        # Formatting shortcuts (buttons live in the footer)
        self._act("Bold", lambda: e.wrap("**"), "Ctrl+B")
        self._act("Italic", lambda: e.wrap("*"), "Ctrl+I")
        self._act("Strikethrough", lambda: e.wrap("~~"), "Ctrl+Shift+X")
        self._act("Heading", e.cycle_heading, "Ctrl+H")
        self._act("Quote", lambda: e.toggle_prefix("> "), "Ctrl+Shift+Q")
        self._act("List", lambda: e.toggle_prefix("- "), "Ctrl+Shift+L")
        self._act("Code", e.insert_code, "Ctrl+Shift+C")
        self._act("Link", e.insert_link, "Ctrl+K")
        self.a_highlight = self._act("Highlight", lambda: e.wrap("=="), "Ctrl+Shift+H")

    def show_menu(self):
        m = RoundMenu(self)
        m.addAction(self.a_new)
        m.addAction(self.a_open)
        recent = self.session.recent()
        if recent:
            rm = RoundMenu(m)
            rm.setTitle("Open recent")
            for rp in recent:
                act = rm.addAction(rp.name)
                act.setToolTip(str(rp))
                act.triggered.connect(lambda _=False, x=rp: self._open_recent(x))
            rm.addSeparator()
            rm.addAction("Clear list", self.session.clear_recent)
            m.addMenu(rm)
        for a in (self.a_save, self.a_saveas, self.a_export, self.a_pdf):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_find)
        m.addAction(self.a_outline)
        m.addSeparator()
        for a in (self.a_zin, self.a_zout, self.a_zreset):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_focus, self.a_view, self.a_theme, self.a_zen):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_welcome)
        m.addAction(self.a_welcome_start)
        m.addAction(self.a_reopen)
        m.addAction(self.a_anim)
        m.addAction(self.a_about)
        m.addAction(self.a_quit)
        btn = self.titlebar.b_menu
        pos = btn.mapToGlobal(QPoint(btn.width() - m.sizeHint().width(), btn.height() + 4))
        m.exec(pos)

    # ---- theme and view ----
    def apply_theme(self, t: Theme):
        if self._ready and self.isVisible() and not motion.REDUCED["on"]:
            Crossfade(self).run()  # dissolve from the old page to the new one
        self.theme = t
        QApplication.instance().setStyleSheet(QSS.substitute(theme_tokens(t)))
        for w in self.findChildren(Bar) + [self.footer]:
            w.theme = t
            w.update()
        for b in self.findChildren(IconButton) + self.findChildren(BrandMark) + self.findChildren(Divider):
            b.theme = t
            b.update()
        self.waves.set_theme(t)
        if self.welcome is not None:
            self.welcome.theme = t
            self.welcome.update()
        self.editor.apply_theme(t)
        self.refresh_preview()
        self.update()
        self.settings.setValue("theme", t.name)

    def toggle_theme(self):
        self.apply_theme(LIGHT if self.theme is DARK else DARK)
        self.notify("Light" if self.theme is LIGHT else "Dark")

    def _set_animations(self, on: bool):
        motion.REDUCED["on"] = not on
        self.settings.setValue("animations", bool(on))

    def set_view(self, mode: int):
        prev, self.view_mode = self.view_mode, mode
        animate = self._ready and self.isVisible() and not motion.REDUCED["on"]
        total = max(2, self.splitter.width())
        if animate and prev == 0 and mode == 1:
            # the page slides in from the right edge
            self.preview.show()
            self.splitter.setSizes([total, 0])
            motion.animate(self.splitter, motion.SLOW, lambda t: self.splitter.setSizes([round(total * (1 - t / 2)), round(total * t / 2)]))
        elif animate and prev == 1 and mode == 2:
            ed = self.splitter.sizes()[0]
            motion.animate(
                self.splitter, motion.MEDIUM, lambda t: self.splitter.setSizes([round(ed * (1 - t)), total - round(ed * (1 - t))]),
                lambda: self.editor.setVisible(self.view_mode != 2),
            )
        else:
            self.editor.setVisible(mode != 2)
            self.preview.setVisible(mode != 0)
            if mode == 1:
                self.splitter.setSizes([1, 1])
        if self._ready:
            self.notify(VIEW_NAMES[mode])
        b = self.titlebar.b_view
        b.mode = mode
        b.setToolTip(native_keys(VIEW_TIPS[mode] + "  (Ctrl+Shift+P)"))
        b.setChecked(False)
        b.update()
        self.refresh_preview()
        QTimer.singleShot(0, self._sync_scroll)
        if mode != 2:
            self.editor.setFocus()

    def cycle_view(self):
        self.set_view((self.view_mode + 1) % 3)

    def set_focus_mode(self, on: bool):
        self.editor.set_focus_mode(on)
        self.b_focus.setChecked(on)
        self.editor.setFocus()

    def _text_changed(self):
        n = self.editor.document().characterCount()
        self.draft_timer.start()
        self.wc_timer.setInterval(120 if n < 30_000 else 300 if n < 300_000 else 800)
        self.wc_timer.start()
        if self.view_mode:  # no preview on screen, no rendering
            self.pv_timer.setInterval(160 if n < 30_000 else 400 if n < 300_000 else 1000)
            self.pv_timer.start()

    def _preview_pt(self) -> float:
        return max(9.0, self.editor.font_pt - 1.5)

    def _base_url(self) -> str:
        return QUrl.fromLocalFile(str(self.path.parent) + "/").toString() if self.path else ""

    def refresh_preview(self):
        if self.view_mode == 0:
            return
        text, pt = self.editor.toPlainText(), self._preview_pt()
        base = self._base_url()
        key = (text, self.theme.name, round(pt, 2), base)
        if key == self.preview._key:
            return
        self._rseq += 1
        self._pending_key = key
        # Fonts are resolved here, on the GUI thread; the worker builds the page.
        self.render_requested.emit(self._rseq, text, preview_css(self.theme, pt), base)

    def _dispose_doc(self, doc):
        """Tearing down a long page takes as long as building it, so that also
        happens on the render thread, never between two keystrokes."""
        doc.setParent(None)
        doc.moveToThread(self._rthread)
        doc.deleteLater()

    def _rendered(self, seq: int, text: str, html: str, doc):
        self._html_src, self._html = text, html
        if seq != self._rseq or self.view_mode == 0:
            self._dispose_doc(doc)  # a newer request is on its way, or the preview is hidden
            return
        self.preview.show_document(self._pending_key, doc)
        QTimer.singleShot(0, self._sync_scroll)

    def _sync_scroll(self, *_):
        if self.view_mode != 1:
            return
        es, ps = self.editor.verticalScrollBar(), self.preview.verticalScrollBar()
        ps.setValue(0 if es.maximum() <= 0 else round(ps.maximum() * es.value() / es.maximum()))

    def zoom(self, step: int):
        pt = 13.5 if step == 0 else min(28.0, max(9.0, self.editor.font_pt + step))
        self.editor.set_font_pt(pt)
        self.settings.setValue("font_pt", pt)
        self.refresh_preview()
        self.notify(f"Text size {round(pt / 13.5 * 100)}%")

    def toggle_zen(self):
        if self.isFullScreen():
            self.titlebar.show()
            self.footer.show()
            self.showMaximized() if self._was_max else self.showNormal()
        else:
            self._was_max = self.isMaximized()
            self.titlebar.hide()
            self.footer.hide()
            self.showFullScreen()
        self.editor.setFocus()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def _escape(self):
        if self.welcome is not None:
            self.welcome.skip()
        elif self.findbar.isVisible():
            self.findbar.close_bar()
        elif self.isFullScreen():
            self.toggle_zen()

    # ---- statistics and title ----
    RE_WORD = re.compile(r"[\w'\u2019-]+")

    def update_stats(self):
        self.update_words()
        self.update_position()

    def update_position(self):
        c = self.editor.textCursor()
        self._pos_text = f"Line {c.blockNumber() + 1}, column {c.positionInBlock() + 1}"
        self._stats_tip()

    def _stats_tip(self):
        self.lbl_words.setToolTip(f"{getattr(self, '_chars', 0):,} characters\n{getattr(self, '_pos_text', '')}")

    def update_words(self):
        sel = self.editor.textCursor().selectedText()
        text = sel if sel else self.editor.toPlainText()
        words = sum(1 for _ in self.RE_WORD.finditer(text))
        self._chars = len(text)
        mins = 0 if words == 0 else max(1, round(words / 230))
        label = f"{words:,} word{'' if words == 1 else 's'}" + (" selected" if sel else "")
        if mins and not sel and self._compact != 2:
            label += f"  \u00b7  {mins} min read"
        if label != self.lbl_words.text():
            self.lbl_words.setText(label)
            if self.footer.floating:
                self._place_overlays()  # the pill grows with its label
        self._stats_tip()

    def _update_title(self, *_):
        name = self.path.name if self.path else "Untitled"
        dirty = self.editor.document().isModified()
        self.titlebar.set_title(name, dirty)
        self.titlebar.b_save.setToolTip(native_keys("Save  (Ctrl+S)" if dirty or self.path is None else "Saved  (Ctrl+S)"))
        self.setWindowTitle(f"{name}{'*' if dirty else ''} \u2013 {APP_NAME}")

    # ---- files ----
    def _confirm(self, title, text, buttons) -> str:
        return ThemedDialog(self, self.theme, title, text, buttons).ask()

    def maybe_save(self) -> bool:
        if not self.editor.document().isModified():
            return True
        name = self.path.name if self.path else "Untitled"
        r = self._confirm(
            "Save changes?",
            f"\u201c{name}\u201d has changes that haven\u2019t been saved.",
            [("Cancel", "cancel", False), ("Discard", "discard", False), ("Save", "save", True)],
        )
        if r == "save":
            return self.save()
        if r == "discard":
            self.session.clear_draft()
            return True
        return False

    def new_file(self):
        if not self.maybe_save():
            return
        self._remember_position()
        self.path = None
        self.editor.clear()
        self.editor.document().setModified(False)
        self.editor.document().clearUndoRedoStacks()
        self.session.clear_draft()
        self._update_title()

    def open_dialog(self):
        if not self.maybe_save():
            return
        start = str(self.path.parent) if self.path else str(Path.home())
        name, _ = QFileDialog.getOpenFileName(self, "Open Markdown file", start, MD_FILTER)
        if name:
            self.open_path(Path(name))

    def open_path(self, p: Path):
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            self._confirm("Couldn\u2019t open the file", f"{p.name}: {err.strerror or err}", [("Close", "cancel", True)])
            return
        self._remember_position()
        self.path = p
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self.editor.document().clearUndoRedoStacks()
        self.session.clear_draft()
        self.session.add_recent(p)
        # come back to the paragraph you were writing last time
        c = self.editor.textCursor()
        c.setPosition(min(self.session.position(p), len(text)))
        self.editor.setTextCursor(c)
        QTimer.singleShot(0, self.editor.centerCursor)
        self._update_title()

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        start = str(self.path) if self.path else str(Path.home() / "Untitled.md")
        name, _ = QFileDialog.getSaveFileName(self, "Save Markdown file", start, MD_FILTER)
        if not name:
            return False
        p = Path(name)
        if not p.suffix:
            p = p.with_suffix(".md")
        return self._write(p)

    def _write(self, p: Path) -> bool:
        try:
            p.write_text(self.editor.toPlainText(), encoding="utf-8", newline="\n")
        except OSError as err:
            self._confirm("Couldn\u2019t save the file", f"{p.name}: {err.strerror or err}", [("Close", "cancel", True)])
            return False
        self.path = p
        self.editor.document().setModified(False)
        self.session.clear_draft()
        self.session.add_recent(p)
        self._update_title()
        self.notify(f"Saved {p.name}")
        return True

    def export_html(self):
        stem = self.path.stem if self.path else "Untitled"
        start = str((self.path.parent if self.path else Path.home()) / f"{stem}.html")
        name, _ = QFileDialog.getSaveFileName(self, "Export as HTML", start, "HTML (*.html)")
        if not name:
            return
        css = EXPORT_CSS.substitute(theme_tokens(self.theme))
        page = (
            f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{htmllib.escape(stem)}</title><style>{css}</style></head>"
            f"<body><main>{md_to_html(self.editor.toPlainText())}</main></body></html>"
        )
        try:
            Path(name).write_text(page, encoding="utf-8")
        except OSError as err:
            self._confirm("Couldn\u2019t export", str(err.strerror or err), [("Close", "cancel", True)])
            return
        self.notify(f"Exported {Path(name).name}")

    def export_pdf(self):
        from PySide6.QtCore import QMarginsF
        from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter

        stem = self.path.stem if self.path else "Untitled"
        start = str((self.path.parent if self.path else Path.home()) / f"{stem}.pdf")
        name, _ = QFileDialog.getSaveFileName(self, "Export as PDF", start, "PDF (*.pdf)")
        if not name:
            return
        # Always print on white paper with dark text, whatever theme is on screen.
        tokens = theme_tokens(LIGHT)
        tokens.update(bg="#ffffff", fg="#111111", panel="#f3f3f3", panel2="#ececec", line="#cccccc", soft="#444444")
        tokens.update(mark="#f6e3a8")
        tokens.update(
            ui=css_families(UI_FONTS), read=css_families(READ_FONTS), display=css_families(DISPLAY_FONTS),
            mono=css_families(MONO_FONTS), body="11", code="9.5", h1="23", h2="17", h3="13.5",
        )
        doc = QTextDocument()
        doc.setHtml(f"<html><head><style>{PREVIEW_CSS.substitute(tokens)}</style></head><body>{md_to_html(self.editor.toPlainText())}</body></html>")
        w = QPdfWriter(name)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        w.setPageMargins(QMarginsF(20, 20, 20, 20), QPageLayout.Unit.Millimeter)
        w.setTitle(stem)
        doc.print_(w)
        self.notify(f"Exported {Path(name).name}")

    def about(self):
        self._confirm(
            f"{APP_NAME} {APP_VERSION}",
            "A calm place to write Markdown.\n\nFree and open source. Your files never leave your computer.\n\n"
            "Made by the Raining Company. Set in Inter, iA Writer Quattro and Literata; icons by Lucide.",
            [("Close", "cancel", True)],
        )

    def _save_draft(self):
        if self.editor.document().isModified():
            self.session.save_draft(self.editor.toPlainText(), self.path)

    def _remember_position(self):
        if self.path is not None:
            self.session.remember_position(self.path, self.editor.textCursor().position())

    def _open_recent(self, p: Path):
        if p.is_file() and self.maybe_save():
            self.open_path(p)

    RE_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

    def headings(self) -> list[tuple[int, str, int]]:
        """(level, title, block number) for every heading outside code fences."""
        out, fence, blk = [], False, self.editor.document().firstBlock()
        while blk.isValid():
            line = blk.text()
            if line.lstrip().startswith(("```", "~~~")):
                fence = not fence
            elif not fence and line.startswith("#"):
                m = self.RE_HEADING.match(line)
                if m:
                    out.append((len(m.group(1)), m.group(2), blk.blockNumber()))
            blk = blk.next()
        return out

    def show_outline(self):
        """Jump to any heading. The one you are inside is marked."""
        m = RoundMenu(self)
        heads = self.headings()
        here = self.editor.textCursor().blockNumber()
        current = max((h for h in heads if h[2] <= here), key=lambda h: h[2], default=None)
        if not heads:
            a = m.addAction("No headings yet. Start a line with # to add one.")
            a.setEnabled(False)
        top = min((h[0] for h in heads), default=1)
        for level, title, num in heads[:60]:
            label = "    " * (level - top) + (title if len(title) < 60 else title[:57] + "\u2026")
            a = m.addAction(("\u25cf  " if (level, title, num) == current else "     ") + label)
            a.triggered.connect(lambda _=False, n=num: self._goto_block(n))
        btn = self.titlebar.b_outline
        m.exec(btn.mapToGlobal(QPoint(0, btn.height() + 4)))

    def _goto_block(self, n: int):
        blk = self.editor.document().findBlockByNumber(n)
        c = self.editor.textCursor()
        c.setPosition(blk.position())
        self.editor.setTextCursor(c)
        self.editor.centerCursor()
        self.editor.setFocus()

    # ---- resize edges (non-Windows) ----
    def _edges_at(self, pt: QPoint):
        if IS_WIN or self.isMaximized() or self.isFullScreen():
            return None
        b, w, h = self.EDGE + 3, self.width(), self.height()
        edges = Qt.Edge(0)
        if pt.x() < b:
            edges |= Qt.Edge.LeftEdge
        elif pt.x() >= w - b:
            edges |= Qt.Edge.RightEdge
        if pt.y() < b:
            edges |= Qt.Edge.TopEdge
        elif pt.y() >= h - b:
            edges |= Qt.Edge.BottomEdge
        return edges if edges != Qt.Edge(0) else None

    _EDGE_CURSORS = {
        "lr": Qt.CursorShape.SizeHorCursor, "tb": Qt.CursorShape.SizeVerCursor,
        "tlbr": Qt.CursorShape.SizeFDiagCursor, "trbl": Qt.CursorShape.SizeBDiagCursor,
    }

    def mouseMoveEvent(self, e):
        edges = self._edges_at(e.position().toPoint())
        if edges is None:
            self.unsetCursor()
        else:
            l, r = bool(edges & Qt.Edge.LeftEdge), bool(edges & Qt.Edge.RightEdge)
            t, b = bool(edges & Qt.Edge.TopEdge), bool(edges & Qt.Edge.BottomEdge)
            key = "tlbr" if (t and l) or (b and r) else "trbl" if (t and r) or (b and l) else "lr" if (l or r) else "tb"
            self.setCursor(self._EDGE_CURSORS[key])
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        edges = self._edges_at(e.position().toPoint())
        if e.button() == Qt.MouseButton.LeftButton and edges is not None and self.windowHandle():
            self.windowHandle().startSystemResize(edges)
            return
        super().mousePressEvent(e)

    def leaveEvent(self, e):
        self.unsetCursor()
        super().leaveEvent(e)

    def open_external(self, p: Path):
        """A file handed over by the system (Finder, a second launch...)."""
        if self.welcome is not None:
            self.welcome.skip()
        if p.is_file() and self.maybe_save():
            self.open_path(p)
        self.raise_()
        self.activateWindow()

    # ---- drag and drop ----
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        imgs = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in IMAGE_EXT]
        if imgs:  # pictures go into the text as Markdown images, not opened as files
            links = []
            for img in imgs:
                ref = img.as_posix()
                if self.path is not None:
                    try:
                        ref = img.relative_to(self.path.parent).as_posix()
                    except ValueError:
                        pass
                links.append(f"![{img.stem}]({ref.replace(' ', '%20')})")
            self.editor.textCursor().insertText("\n".join(links))
            self.notify("Image added" if len(imgs) == 1 else f"{len(imgs)} images added")
            return
        for url in e.mimeData().urls():
            if url.isLocalFile() and Path(url.toLocalFile()).is_file():
                if self.maybe_save():
                    self.open_path(Path(url.toLocalFile()))
                break

    # ---- window plumbing ----
    def closeEvent(self, e):
        if not self.maybe_save():
            e.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self._remember_position()
        self._rthread.quit()
        self._rthread.wait(2000)
        e.accept()

    def paintEvent(self, _e):
        flat = self.isMaximized() or self.isFullScreen()
        self._round_paint(QPainter(self), self.theme.bg, None if flat else self.theme.line)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._round_apply()
        if not hasattr(self, "waves"):
            return
        self._adapt()
        self._place_overlays()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:
            flat = self.isMaximized() or self.isFullScreen()
            m = 0 if flat else self.EDGE
            self.layout().setContentsMargins(m, m, m, m)
            self._bar_mode()
            self.titlebar.b_max.kind = "restore" if self.isMaximized() else "max"
            self.titlebar.b_max.setToolTip("Restore" if self.isMaximized() else "Maximise")
            self.titlebar.b_max.update()
            self._round_apply()
            self._place_overlays()
            self.update()
        super().changeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._round_apply()
        self._bar_mode()
        self.editor.setFocus()
        if self._welcome_pending:
            self._welcome_pending = False
            self.play_welcome()  # before the first paint, so the editor never flashes

    def nativeEvent(self, event_type, message):
        """Windows: native resize edges and a real caption area (Aero Snap, shake, drag-to-maximise)."""
        if sys.platform == "win32" and bytes(event_type) == b"windows_generic_MSG":
            import ctypes
            import ctypes.wintypes as wt

            msg = wt.MSG.from_address(int(message))
            if msg.message == 0x0084:  # WM_NCHITTEST
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                dpr = self.devicePixelRatioF()
                pt = self.mapFromGlobal(QPoint(round(x / dpr), round(y / dpr)))
                w, h, b = self.width(), self.height(), 7
                if not (self.isMaximized() or self.isFullScreen()):
                    left, right, top, bottom = pt.x() < b, pt.x() >= w - b, pt.y() < b, pt.y() >= h - b
                    if top and left:
                        return True, 13
                    if top and right:
                        return True, 14
                    if bottom and left:
                        return True, 16
                    if bottom and right:
                        return True, 17
                    if left:
                        return True, 10
                    if right:
                        return True, 11
                    if top:
                        return True, 12
                    if bottom:
                        return True, 15
                if self.titlebar.isVisible() and 0 <= pt.y() < self.titlebar.height() + 1:
                    child = self.childAt(pt)
                    if not isinstance(child, QAbstractButton):
                        return True, 2  # HTCAPTION
        return super().nativeEvent(event_type, message)
