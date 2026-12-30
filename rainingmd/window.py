"""The main window: wires editor, preview, chrome, files and settings together."""
from __future__ import annotations

import html as htmllib
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME, APP_VERSION, ORG_NAME
from .theme import *  # noqa: F401,F403
from .chrome import *  # noqa: F401,F403
from .editor import *  # noqa: F401,F403
from .render import *  # noqa: F401,F403
from .welcome import *  # noqa: F401,F403
from . import motion
from .links import NOTE_EXT, Graph, link_edits, safe_name, to_u16
from .motion import Crossfade, Toast
from .guide import Guide
from .nexus import NexusView, NexusWorker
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
    nexus_requested = Signal(int, str, str, str)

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
        # The three-step guide plays once, at the first start that is about looking
        # around: not when you came to open a file or to get lost writing back.
        self._guide_pending = not (path and Path(path).is_file()) and self.settings.value("guide_seen", False) not in (True, "true")
        self.guide: Guide | None = None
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
        self.nexus = NexusView(self)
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

        # The notes folder is read on a thread of its own, a moment after a file
        # is opened or saved, so [[ and the Nexus are ready before you ask.
        self.graph: Graph | None = None
        self._pseq = 0
        self._pthread = QThread(self)
        self._pworker = NexusWorker()
        self._pworker.moveToThread(self._pthread)
        self.nexus_requested.connect(self._pworker.build)
        self._pworker.done.connect(self._nexus_ready)
        self._pthread.start(QThread.Priority.LowPriority)
        self.nexus_timer = QTimer(self, singleShot=True, interval=400)
        self.nexus_timer.timeout.connect(self.read_folder)
        self.editor.note_names = self._note_names
        self.editor.link_followed.connect(self.follow)
        self.preview.anchorClicked.connect(lambda u: self.follow(bytes(u.toEncoded()).decode()))
        self.nexus.open_note.connect(self._open_from_nexus)
        self.nexus.link_all.connect(self._link_mentions)
        self.nexus.choose_folder.connect(self.choose_notes_folder)
        self.nexus.help_wanted.connect(self.show_guide)
        self.nexus.hint_done.connect(lambda: self.settings.setValue("nexus_hints", False))
        if self.settings.value("nexus_hints", True) in (False, "false"):
            self.nexus.hints.clear()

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
        tb.b_nexus.clicked.connect(lambda _=False: self.toggle_nexus())
        tb.asked.connect(lambda pos: self.bar_menu(self).exec(pos))
        self._show_buttons()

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
            self._welcome_pending = self._guide_pending = False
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
        if not self.footer.isVisible() or not self.nexus.isHidden():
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
        top = self.titlebar.geometry().bottom() + 1 if self.titlebar.isVisible() else 0
        m = self.layout().contentsMargins()
        page = QRect(m.left(), top, self.width() - m.left() - m.right(), self.height() - top - m.bottom())
        if not self.nexus.isHidden():
            self.nexus.radius = max(0.0, self._round_r() - 1) if self._corner == "alpha" else 0.0
            self.nexus.setGeometry(page)
            self.nexus.raise_()
        if self.guide is not None:
            self.guide.radius = max(0.0, self._round_r() - 1) if self._corner == "alpha" else 0.0
            self.guide.setGeometry(page)
            self.guide.raise_()
        if self.toast.isVisible():
            self.toast._place()
            self.toast.raise_()
        if self.welcome is not None:
            self.welcome.setGeometry(page)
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
        self._show_buttons()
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
        if self._guide_pending:
            self.show_guide()
        else:
            self.editor.setFocus()

    def show_guide(self):
        """How the Nexus works, in three steps. By itself only once; after that, when asked."""
        self._guide_pending = False
        if self.guide is not None:
            return
        if self.welcome is not None:
            self.welcome.skip()
        self.guide = Guide(self, self.theme, "Start writing" if self.nexus.isHidden() else "Back to my notes")
        self.guide.finished.connect(self._guide_done)
        for a in self.writing_actions:
            a.setEnabled(False)
        self._place_overlays()
        self.guide.start()

    def _guide_done(self):
        self.guide = None
        self.settings.setValue("guide_seen", True)
        writing = self.nexus.isHidden()
        for a in self.writing_actions:
            a.setEnabled(writing)
        (self.editor if writing else self.nexus.water).setFocus()

    # ---- which buttons the top bar shows ----
    def shown_buttons(self) -> list[str]:
        """The ones you ticked. Kept as names, so new buttons never undo a choice."""
        saved = self.settings.value("bar_buttons")
        if saved is None:
            return [name for name, _label, on in TitleBar.BUTTONS if on]
        return [name for name in str(saved).split(",") if name]

    def _show_buttons(self):
        shown = [] if self.settings.value("bar_hidden", False) in (True, "true") else self.shown_buttons()
        for name, _label, _on in TitleBar.BUTTONS:
            # in a narrow window the outline makes room for the file name; the menu still has it
            self.titlebar.button(name).setVisible(name in shown and not (name == "outline" and self._compact == 2))

    def _set_button(self, name: str, on: bool):
        shown = [n for n in self.shown_buttons() if n != name] + ([name] if on else [])
        self.settings.setValue("bar_buttons", ",".join(shown))
        if on and self.a_bar.isChecked():
            self.a_bar.setChecked(False)  # ticking a button means you want to see it
        self._show_buttons()

    def _hide_buttons(self, on: bool):
        self.settings.setValue("bar_hidden", bool(on))
        self._show_buttons()

    def bar_menu(self, parent) -> TickMenu:
        m = TickMenu(parent)
        m.setTitle("Top bar buttons")
        shown = self.shown_buttons()
        for name, label, _on in TitleBar.BUTTONS:
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(name in shown)
            a.toggled.connect(lambda on, n=name: self._set_button(n, on))
        m.addSeparator()
        m.addAction(self.a_bar)
        return m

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

    def _act(self, text, fn, key=None, writing=False) -> QAction:
        """`writing` actions change the text, so they rest while the Nexus covers it."""
        a = QAction(text, self)
        if writing:
            self.writing_actions.append(a)
        if key:
            a.setShortcut(QKeySequence(key))
        a.triggered.connect(lambda _=False, f=fn: f())
        self.addAction(a)
        return a

    def _build_actions(self):
        e = self.editor
        self.writing_actions: list[QAction] = []
        self.a_new = self._act("New", self.new_file, "Ctrl+N")
        self.a_open = self._act("Open\u2026", self.open_dialog, "Ctrl+O")
        self.a_save = self._act("Save", self.save, "Ctrl+S")
        self.a_saveas = self._act("Save as\u2026", self.save_as, "Ctrl+Shift+S")
        self.a_export = self._act("As HTML\u2026", self.export_html, "Ctrl+Shift+E")
        self.a_pdf = self._act("As PDF\u2026", self.export_pdf, "Ctrl+Shift+D")
        self.a_find = self._act("Find\u2026", self.find, "Ctrl+F")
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
        self.a_nexus = self._act("Nexus\u2026", self.toggle_nexus, "Ctrl+Shift+G")
        self.a_folder = self._act("Notes folder\u2026", self.choose_notes_folder)
        self.a_anim = QAction("Animations", self, checkable=True)
        self.a_anim.setChecked(not motion.REDUCED["on"])
        self.a_anim.toggled.connect(self._set_animations)
        self.a_reopen = QAction("Reopen last file at start", self, checkable=True)
        self.a_reopen.setChecked(self.settings.value("reopen", True) not in (False, "false"))
        self.a_reopen.toggled.connect(lambda on: self.settings.setValue("reopen", bool(on)))
        self.a_guide = self._act("How the Nexus works", self.show_guide)
        self.a_bar = QAction("Hide all buttons", self, checkable=True)
        self.a_bar.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.a_bar.setChecked(self.settings.value("bar_hidden", False) in (True, "true"))
        self.a_bar.toggled.connect(self._hide_buttons)
        self.addAction(self.a_bar)
        self.a_about = self._act("About Raining Md", self.about)
        self.a_quit = self._act("Quit", self.close, "Ctrl+Q")
        # Formatting shortcuts (buttons live in the footer)
        self._act("Bold", lambda: e.wrap("**"), "Ctrl+B", True)
        self._act("Italic", lambda: e.wrap("*"), "Ctrl+I", True)
        self._act("Strikethrough", lambda: e.wrap("~~"), "Ctrl+Shift+X", True)
        self._act("Heading", e.cycle_heading, "Ctrl+H", True)
        self._act("Quote", lambda: e.toggle_prefix("> "), "Ctrl+Shift+Q", True)
        self._act("List", lambda: e.toggle_prefix("- "), "Ctrl+Shift+L", True)
        self._act("Code", e.insert_code, "Ctrl+Shift+C", True)
        self._act("Link", e.insert_link, "Ctrl+K", True)
        self.a_highlight = self._act("Highlight", lambda: e.wrap("=="), "Ctrl+Shift+H", True)
        self.a_note_link = self._act("Link to a note", e.insert_note_link, "Ctrl+Shift+K", True)
        self._act("Follow link", e.follow_link, "Ctrl+Return", True)

    def show_menu(self):
        """Everything the app can do, short enough to stay in one column on a small laptop."""

        def sub(title: str, *actions, kind=RoundMenu) -> RoundMenu:
            s = kind(m)
            s.setTitle(title)
            for a in actions:
                s.addAction(a) if a else s.addSeparator()
            return s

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
        m.addAction(self.a_save)
        m.addAction(self.a_saveas)
        m.addMenu(sub("Export", self.a_export, self.a_pdf))
        m.addSeparator()
        for a in (self.a_find, self.a_outline, self.a_nexus, self.a_note_link):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_focus, self.a_view, self.a_theme, self.a_zen):
            m.addAction(a)
        m.addMenu(sub("Text size", self.a_zin, self.a_zout, self.a_zreset))
        m.addMenu(self.bar_menu(m))
        m.addSeparator()
        m.addMenu(sub("Settings", self.a_folder, None, self.a_welcome_start, self.a_reopen, self.a_anim, kind=TickMenu))
        m.addMenu(sub("Help", self.a_guide, self.a_welcome, self.a_about))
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
        self.nexus.set_theme(t)
        if self.welcome is not None:
            self.welcome.theme = t
            self.welcome.update()
        if self.guide is not None:
            self.guide.set_theme(t)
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
        self.nexus.water.set_animations()

    def set_view(self, mode: int):
        self.close_nexus()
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
        self.close_nexus()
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
        elif self.guide is not None:
            self.guide.finish()
        elif not self.nexus.isHidden():
            if self.nexus.escape():
                self.close_nexus()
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
        self.close_nexus()
        self.nexus_timer.start()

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
        self.close_nexus()
        self.nexus_timer.start()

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
            p.parent.mkdir(parents=True, exist_ok=True)  # [[Trips/Lisbon]] may name a new folder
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
        self.nexus_timer.start()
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
            f"<body><main>{without_note_links(md_to_html(self.editor.toPlainText()))}</main></body></html>"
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
        doc.setHtml(f"<html><head><style>{PREVIEW_CSS.substitute(tokens)}</style></head><body>{without_note_links(md_to_html(self.editor.toPlainText()))}</body></html>")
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
        self.close_nexus()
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

    def find(self):
        """In the Nexus, Ctrl+F finds a note; on the page, it finds words."""
        if not self.nexus.isHidden():
            self.nexus.search.setFocus()
            self.nexus.search.selectAll()
        else:
            self.findbar.open_bar()

    # ---- the Nexus: notes and the links between them ----
    def notes_root(self) -> Path | None:
        """The chosen notes folder, as long as the open note is in it; otherwise
        simply the folder the open note is in."""
        chosen = str(self.settings.value("notes_folder", "") or "")
        folder = Path(chosen) if chosen and Path(chosen).is_dir() else None
        if self.path is None:
            return folder
        return folder if folder and folder in self.path.parents else self.path.parent

    def read_folder(self):
        root = self.notes_root()
        self._pseq += 1
        if root is None:
            self.graph = None
            self._show_graph()
            return
        live = (str(self.path), self.editor.toPlainText()) if self.path else ("", "")
        self.nexus_requested.emit(self._pseq, str(root), *live)

    def _nexus_ready(self, seq: int, graph: Graph):
        if seq == self._pseq:
            self.graph = graph
            self._show_graph()

    def _show_graph(self, arrive: bool = False):
        if self.nexus.isHidden():
            return
        arrive = arrive or self.nexus.graph is None
        if self.graph is None:
            self.nexus.wait("Save this note, or choose the folder your notes live in, and they will gather here.", button=True)
        elif not self.graph.notes:
            self.nexus.wait("No notes in this folder yet. Write one, save it here, and it will be the first drop.", button=True)
        else:
            self.nexus.set_graph(self.graph, self.graph.key_of(self.path) or "", arrive)

    def toggle_nexus(self):
        if self.guide is not None:
            self.guide.finish()
        if not self.nexus.isHidden():
            self.close_nexus()
            return
        if self.welcome is not None:
            self._guide_pending = False  # you know where you are going
            self.welcome.skip()
        for a in self.writing_actions:
            a.setEnabled(False)
        self._nexus_button(True)
        self.nexus.search.clear()
        self.nexus.show()
        self._place_overlays()
        if self.graph is not None and self.graph.root == self.notes_root():
            self._show_graph(arrive=True)  # show what we know now, then look again
        elif self.notes_root() is None:
            self.graph = None
            self._show_graph()
        else:
            self.graph = None
            self.nexus.wait("Reading your notes\u2026")
        self.nexus.water.setFocus()
        self.read_folder()

    def close_nexus(self):
        if not self._ready or self.nexus.isHidden():
            return
        if not motion.REDUCED["on"] and self.isVisible():
            Crossfade(self).run(motion.MEDIUM)
        self.nexus.hide()
        self._nexus_button(False)
        for a in self.writing_actions:
            a.setEnabled(True)
        self.editor.setFocus()

    def _nexus_button(self, on: bool):
        b = self.titlebar.b_nexus
        b.setCheckable(on)
        b.setChecked(on)
        b.update()

    def choose_notes_folder(self):
        start = self.notes_root() or Path.home()
        name = QFileDialog.getExistingDirectory(self, "Choose the folder your notes live in", str(start))
        if not name:
            return
        self.settings.setValue("notes_folder", name)
        if self.path is not None and Path(name) not in self.path.parents:
            self.notify("This note is outside that folder, so its own folder is shown")
        else:
            self.notify(f"Notes folder: {Path(name).name}")
        self.graph = None
        if not self.nexus.isHidden():
            self.nexus.wait("Reading your notes\u2026")
        self.read_folder()

    def _note_names(self) -> list[str]:
        """Everything [[ can offer: written notes, and names still waiting."""
        g = self.graph
        if g is None:
            return []
        here = g.key_of(self.path)
        return sorted((g.link_text(k) for k in g.notes if k != here), key=str.casefold)

    def _open_from_nexus(self, key: str):
        n = self.graph.notes.get(key) if self.graph else None
        if n is None:
            return
        if n.path is not None and n.path == self.path:
            self.close_nexus()
        else:
            self._go_to_note(n.path, n.name if n.path else n.title)

    def _go_to_note(self, path: Path | None, name: str, heading: str = ""):
        """Open a note, or start it if it is only a name so far."""
        if path is None:
            root = self.notes_root()
            if root is None:  # nowhere to put it yet
                self.notify("Save this note first, then its links can open")
                return
            path = root / (safe_name(name) + ".md")
        if path != self.path:
            if not self.maybe_save():
                return
            if path.is_file():
                self.open_path(path)
            else:
                self._start_note(path)
                return
        self.close_nexus()
        if heading:
            want = heading.casefold()
            block = next((b for _, title, b in self.headings() if title.casefold() == want), None)
            if block is not None:
                self._goto_block(block)

    def _start_note(self, path: Path):
        """A name that was linked but never written becomes a page. Nothing is
        put on disk until you save it."""
        self._remember_position()
        self.path = path
        self.editor.setPlainText(f"# {path.stem}\n\n")
        self.editor.document().clearUndoRedoStacks()
        self.editor.document().setModified(True)
        c = self.editor.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        self.editor.setTextCursor(c)
        self._update_title()
        self.close_nexus()
        self.nexus_timer.start()
        self.notify(f"New note. Save to keep it as {path.name}")

    def follow(self, href: str):
        """A link was clicked, in the preview or with Ctrl in the editor."""
        low = href.lower()
        if low.startswith("note:"):
            name, _, heading = unquote(href[5:]).partition("#")
            if not name:
                self._go_to_note(self.path, "", heading)
                return
            g = self.graph
            key = g.resolve(name, g.key_of(self.path) or "") if g else None
            self._go_to_note(g.notes[key].path if key else None, name, heading)
        elif low.startswith(("http://", "https://", "mailto:")):
            QDesktopServices.openUrl(QUrl(href))
        elif href.startswith("#"):
            self.preview.scrollToAnchor(unquote(href[1:]))
        else:
            ref = unquote(href.split("#")[0])
            p = Path(QUrl(ref).toLocalFile()) if low.startswith("file:") else (self.path.parent if self.path else Path.home()) / ref
            # Only notes open from a click. A link in a downloaded file must not
            # be able to start a program.
            if p.suffix.lower() in NOTE_EXT and p.is_file():
                if self.maybe_save():
                    self.open_path(p.resolve())
            else:
                self.notify("No note at the end of that link" if p.suffix.lower() in NOTE_EXT else "Raining Md only opens notes and web links")

    def _link_mentions(self):
        """Turn the names this note already says into links, as one undo step."""
        g = self.graph
        key = g.key_of(self.path) if g else None
        if key is None:
            return
        text = self.editor.toPlainText()
        edits = link_edits(text, g, key)
        c = self.editor.textCursor()
        c.beginEditBlock()
        for a, b, new in edits:  # last first, so earlier positions stay true
            c.setPosition(to_u16(text, a))
            c.setPosition(to_u16(text, b), QTextCursor.MoveMode.KeepAnchor)
            c.insertText(new)
        c.endEditBlock()
        self.notify(f"{len(edits)} link{'' if len(edits) == 1 else 's'} added. Undo with {native_keys('Ctrl+Z')} on the page" if edits else "Nothing left to link")
        self.read_folder()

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
        for thread in (self._rthread, self._pthread):
            thread.quit()
            thread.wait(2000)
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
        elif self._guide_pending:
            self.show_guide()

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
