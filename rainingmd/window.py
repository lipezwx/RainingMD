"""The main window: wires editor, preview, dock, radio, files and settings together."""
from __future__ import annotations

import functools
import re
from pathlib import Path

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from . import APP_NAME, APP_VERSION, ORG_NAME, SUPPORT_URL
from .theme import *  # noqa: F401,F403
from .chrome import *  # noqa: F401,F403
from .editor import *  # noqa: F401,F403
from .render import *  # noqa: F401,F403
from .welcome import *  # noqa: F401,F403
from . import motion
from .motion import Crossfade, Toast
from .radio import STATIONS, Radio, StationButton
from .session import Session

VIEWS = (
    ("Writing", "Writing only. Click for side-by-side preview"),
    ("Side by side", "Side by side. Click for the finished page"),
    ("Finished page", "Finished page. Click to go back to writing"),
)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
MD_FILTER = "Markdown (*.md *.markdown *.mdown);;Text (*.txt);;All files (*)"
RE_WORD = re.compile(r"[\w'\u2019-]+")

# Writing commands. One row feeds the dock button, the keyboard shortcut and
# the tooltip, so the three can never disagree.
#   (icon, label, shortcut, dock group, what it does, more words for the tooltip)
FORMATS = (
    ("bold", "Bold", "Ctrl+B", 0, lambda e: e.wrap("**"), ""),
    ("italic", "Italic", "Ctrl+I", 0, lambda e: e.wrap("*"), ""),
    ("strike", "Strikethrough", "Ctrl+Shift+X", 0, lambda e: e.wrap("~~"), ""),
    ("heading", "Heading", "Ctrl+H", 0, MdEdit.cycle_heading, ": each click goes one level smaller"),
    ("quote", "Quote", "Ctrl+Shift+Q", 1, lambda e: e.toggle_prefix("> "), ""),
    ("list", "List", "Ctrl+Shift+L", 1, lambda e: e.toggle_prefix("- "), ""),
    ("code", "Code", "Ctrl+Shift+C", 1, MdEdit.insert_code, ""),
    ("link", "Link", "Ctrl+K", 1, MdEdit.insert_link, ""),
    ("highlight", "Highlight", "Ctrl+Shift+H", 2, lambda e: e.wrap("=="), ""),
)
# As the dock runs out of room, these step out first. Each stays in the menu
# and keeps its shortcut.
DOCK_TRIMS = (("readtime",), ("code", "link"), ("strike", "quote"), ("stats",))
DOCK_BUTTON = (36, 34)


class MainWindow(Frameless, Rounded, QWidget):
    render_requested = Signal(int, str, str, str)

    def __init__(self, path: str | None = None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self._round_setup()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(resource("icon.png"))))
        self.setMinimumSize(560, 420)
        self.resize(1120, 780)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)  # cursor feedback on the resize border

        self.session = s = Session(QSettings(ORG_NAME, APP_NAME))
        self.path: Path | None = None
        self.view_mode = 0
        self._was_max = False
        self._narrow = None
        self._dock_hidden: set[str] = {"?"}  # nothing fitted yet: the first fit applies everything
        self._loading = False
        self._count = (0, 0, False)  # words, characters, from a selection
        self._rest_at = QPoint()
        self.welcome: WelcomeOverlay | None = None
        motion.REDUCED["on"] = motion.REDUCED["on"] or not s.flag("animations")
        self._ready = False  # no transitions while the window is being built
        self._welcome_pending = not (path and Path(path).is_file()) and s.flag("welcome")
        use_theme(LIGHT if s.text("theme", "dark") == "light" else DARK)

        self.titlebar = self.caption = TitleBar(self)
        self.editor = MdEdit()
        self.preview = Preview()
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.editor)
        self.splitter.addWidget(self.preview)
        self.findbar = FindBar(self.editor)
        self.findbar.hide()
        self.radio = Radio(s, self)
        self.footer = self._build_dock()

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
        for view in (self.editor.viewport(), self.preview.viewport()):
            view.setMouseTracking(True)  # a moving mouse brings the resting dock back
            view.installEventFilter(self)

        self._build_actions()
        # Expensive work (preview render, word count) waits for a pause in
        # typing; the pause grows with the document so big files stay snappy.
        self.pv_timer = self._timer(160, self.refresh_preview)
        self.wc_timer = self._timer(120, self.update_words)
        # Relabelling the footer forces a layout pass, so even the line/column
        # readout is coalesced: one update per burst of keys, not per key.
        self.pos_timer = self._timer(45, self.update_position)
        # Unsaved writing is copied to disk a moment after you stop typing, so a
        # crash, power cut or forced restart never costs more than a sentence.
        self.draft_timer = self._timer(1500, self._save_draft)
        # Once the writer is typing, the floating dock steps back.
        self.rest_timer = self._timer(900, self._rest_dock)

        # Background Markdown conversion; only the newest page is shown.
        self._rseq = 0
        self._pending_key = None
        self._rthread = QThread(self)
        self._worker = RenderWorker()
        self._worker.moveToThread(self._rthread)
        self.render_requested.connect(self._worker.render)
        self._worker.done.connect(self._rendered)
        self.preview.dispose = self._dispose_doc
        self._rthread.start()

        e = self.editor
        e.textChanged.connect(self._text_changed)
        e.cursorPositionChanged.connect(self.pos_timer.start)
        e.selectionChanged.connect(self.wc_timer.start)
        e.verticalScrollBar().valueChanged.connect(self._sync_scroll)
        e.document().modificationChanged.connect(self._update_title)
        self.radio.notice.connect(self.notify)

        tb = self.titlebar
        tb.b_new.clicked.connect(lambda _=False: self.new_file())
        tb.b_open.clicked.connect(lambda _=False: self.open_dialog())
        tb.b_save.clicked.connect(lambda _=False: self.save())
        tb.b_view.clicked.connect(lambda _=False: self.cycle_view())
        tb.b_theme.clicked.connect(lambda _=False: self.toggle_theme())
        tb.b_menu.clicked.connect(lambda _=False: self.show_menu())
        tb.b_outline.clicked.connect(lambda _=False: self.show_outline())
        self.b_focus.clicked.connect(lambda checked=False: self.set_focus_mode(checked))

        QShortcut(QKeySequence("Escape"), self, activated=self._escape)
        for key, fn in ((Qt.Key.Key_MediaTogglePlayPause, self.radio.toggle), (Qt.Key.Key_MediaNext, self.radio.next), (Qt.Key.Key_MediaStop, self.radio.stop)):
            QShortcut(QKeySequence(key), self, activated=fn)

        e.set_font_pt(s.number("font_pt", 13.5))
        self.apply_theme(active())
        self.set_view(0)

        geo = s.settings.value("geometry")
        if geo is not None:
            try:
                self.restoreGeometry(geo)
            except TypeError:
                pass

        self._restore_start(path)
        self._update_title()
        self.update_stats()
        self._ready = True

    def _timer(self, ms: int, fn) -> QTimer:
        t = QTimer(self, singleShot=True, interval=ms)
        t.timeout.connect(fn)
        return t

    def _restore_start(self, path: str | None):
        """Start where the writer left off: the file they asked for, else any
        unsaved writing from last time, else the last file, else the welcome page."""
        if path and Path(path).is_file():
            self.open_path(Path(path))
            return
        draft = self.session.load_draft()
        if draft is not None:
            text, dpath = draft
            self._load(text, dpath if dpath and dpath.parent.is_dir() else None, modified=True)
            self._welcome_pending = False
            QTimer.singleShot(600, lambda: self.notify("Unsaved writing recovered"))
            return
        last = self.session.recent()
        if last and self.session.flag("reopen"):
            self.open_path(last[0])
            self._welcome_pending = False
            return
        self._load(WELCOME, None)

    # ---- feedback ----
    def notify(self, text: str):
        self.toast.show_message(text)

    def toast_bottom(self) -> int:
        if not self.footer.isVisible():
            return self.height() - 24
        if self.footer.floating:
            return self.footer.geometry().top() + DockBar.SHADOW - 6
        return self.footer.geometry().top()

    # ---- overlays and adaptive layout ----
    def eventFilter(self, obj, e):
        et = e.type()
        if obj is self.splitter:
            if et in (QEvent.Type.Resize, QEvent.Type.Move):
                self._place_overlays()
        elif et == QEvent.Type.MouseMove and self.footer.presence < 1:
            if (e.globalPosition().toPoint() - self._rest_at).manhattanLength() > 8:  # a real move, not a tremor
                self.footer.wake()
        return super().eventFilter(obj, e)

    def _place_overlays(self):
        self.waves.place(self.splitter.geometry())
        self.waves.raise_()
        self._layout_dock()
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

    def _adapt_title(self):
        """Narrow windows keep the title bar to the essentials."""
        narrow = self.width() < 720
        if narrow == self._narrow:
            return
        self._narrow = narrow
        self.titlebar.title.setVisible(not narrow)
        self.titlebar.b_outline.setVisible(not narrow)
        self._update_title()

    def play_welcome(self):
        if self.welcome is not None:
            return
        self.welcome = WelcomeOverlay(self)
        self.welcome.finished.connect(self._welcome_done)
        self._place_overlays()
        self.welcome.start()
        self.waves.raise_()  # the waves stay visible over the welcome screen

    def _welcome_done(self):
        self.welcome = None
        self.editor.setFocus()

    # ---- the dock ----
    def _build_dock(self) -> DockBar:
        """The writing tools in groups (text style, blocks, reading aids, music),
        with words and reading time at the end."""
        bar = DockBar()
        row = bar.row
        self.dock_items: dict[str, QWidget] = {}
        group = 0
        for kind, label, key, g, fn, more in FORMATS:
            if g != group:
                row.addWidget(Divider())
                group = g
            b = IconButton(kind, f"{label}{more}  ({key})", DOCK_BUTTON, icon_px=17, radius=None)
            b.clicked.connect(lambda _=False, f=fn: f(self.editor))
            row.addWidget(b)
            self.dock_items[kind] = b
        self.b_focus = IconButton("focus", "Focus: dim everything but the paragraph you are writing  (Ctrl+Shift+F)", DOCK_BUTTON, checkable=True, icon_px=17, radius=None)
        row.addWidget(self.b_focus)
        row.addWidget(Divider())
        for st in STATIONS.values():
            row.addWidget(StationButton(self.radio, st))
        self.dock_stretch = QWidget()  # docked: pushes the words to the right edge
        self.dock_stretch.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.dock_stretch.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(self.dock_stretch)
        self.stats_divider = Divider()  # floating: a hairline before the words instead
        row.addWidget(self.stats_divider)
        self.lbl_words = QLabel("")
        self.lbl_words.setObjectName("stat")
        row.addSpacing(6)
        row.addWidget(self.lbl_words)
        row.addSpacing(6)
        self.dock_items["stats"] = self.lbl_words
        return bar

    def _dock_mode(self):
        """Floating pill over the page (the default) or a strip along the bottom."""
        floating = self.session.flag("floating_bar")
        if floating != self.footer.floating:
            root = self.layout()
            if floating:
                root.removeWidget(self.footer)
                self.footer.set_floating(True)
                if not self.isFullScreen():
                    self.footer.show()
            else:
                self.footer.set_floating(False)
                root.insertWidget(root.indexOf(self.findbar) + 1, self.footer)
            self.dock_stretch.setVisible(not floating)
            self._dock_hidden = {"?"}  # force a full re-fit
        self._apply_page_pad()
        self._layout_dock()

    def _apply_page_pad(self):
        pad = self.footer.page_pad() if not self.footer.isHidden() else 0
        self.editor.set_bottom_pad(pad)
        self.preview.set_bottom_pad(pad)

    def _layout_dock(self):
        if not self.footer.floating:
            self._fit_dock(self.width() - 2 * self.layout().contentsMargins().left())
            return
        area = self.splitter.geometry()
        room = area.width() - 24
        self._fit_dock(room)
        w = min(self.footer.sizeHint().width(), room)
        y = area.bottom() + 1 - DockBar.GAP - DockBar.PILL_H - DockBar.SHADOW
        self.footer.setGeometry(area.center().x() - w // 2 + 1, y, w, self.footer.height())
        self.footer.raise_()

    def _fit_dock(self, room: int):
        """Show as much of the dock as fits; DOCK_TRIMS says what goes first."""
        for level in range(len(DOCK_TRIMS) + 1):
            hidden = {name for trim in DOCK_TRIMS[:level] for name in trim}
            if hidden != self._dock_hidden:
                self._dock_hidden = hidden
                for name, w in self.dock_items.items():
                    w.setVisible(name not in hidden)
                self.stats_divider.setVisible(self.footer.floating and "stats" not in hidden)
                self._set_words_label()
                self.footer.row.invalidate()
            if self.footer.sizeHint().width() <= room:
                return

    def _rest_dock(self):
        self._rest_at = QCursor.pos()
        if self.session.flag("dock_rests"):
            self.footer.rest()

    # ---- commands, menus ----
    def _act(self, text, fn, key=None) -> QAction:
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        a.triggered.connect(lambda _=False, f=fn: f())
        self.addAction(a)
        return a

    def _toggle(self, text: str, key: str, on_change=None) -> QAction:
        """A remembered on/off preference."""
        a = QAction(text, self, checkable=True)
        a.setChecked(self.session.flag(key))
        a.toggled.connect(lambda on: (self.session.put(key, bool(on)), on_change and on_change(on)))
        return a

    def _build_actions(self):
        e, r = self.editor, self.radio
        self.a_new = self._act("New", self.new_file, "Ctrl+N")
        self.a_open = self._act("Open\u2026", self.open_dialog, "Ctrl+O")
        self.a_save = self._act("Save", self.save, "Ctrl+S")
        self.a_saveas = self._act("Save as\u2026", self.save_as, "Ctrl+Shift+S")
        self.a_export = self._act("Export as HTML\u2026", self.export_html, "Ctrl+Shift+E")
        self.a_pdf = self._act("Export as PDF\u2026", self.export_pdf, "Ctrl+Shift+D")
        self.a_find = self._act("Find\u2026", self.findbar.open_bar, "Ctrl+F")
        self.a_outline = self._act("Outline\u2026", self.show_outline, "Ctrl+Shift+O")
        self.a_zin = self._act("Larger text", lambda: self.zoom(1), "Ctrl+=")
        self.a_zout = self._act("Smaller text", lambda: self.zoom(-1), "Ctrl+-")
        self.a_zreset = self._act("Reset text size", lambda: self.zoom(0), "Ctrl+0")
        self.a_focus = self._act("Focus mode", lambda: self.set_focus_mode(not e.focus_mode), "Ctrl+Shift+F")
        self.a_view = self._act("Cycle preview", self.cycle_view, "Ctrl+Shift+P")
        self.a_theme = self._act("Switch light / dark", self.toggle_theme, "Ctrl+Shift+T")
        self.a_zen = self._act("Distraction-free window", self.toggle_zen, "F11")
        self.a_music = self._act("Play or pause music", r.toggle, "Ctrl+Shift+M")
        self.a_next = self._act("Next track", r.next)
        self.a_stop = self._act("Stop music", r.stop)
        self.a_stations = [self._act(st.title, functools.partial(r.play, st.key)) for st in STATIONS.values()]
        self.a_welcome = self._act("Play welcome animation", self.play_welcome)
        self.a_support = self._act("Support Raining Md\u2026", self.support)
        self.a_about = self._act("About Raining Md", self.about)
        self.a_quit = self._act("Quit", self.close, "Ctrl+Q")
        self.prefs = [
            self._toggle("Floating toolbar", "floating_bar", lambda _on: self._dock_mode()),
            self._toggle("Fade toolbar while typing", "dock_rests", lambda on: on or self.footer.wake()),
            self._toggle("Reopen last file at start", "reopen"),
            self._toggle("Welcome animation at start", "welcome"),
            self._toggle("Animations", "animations", lambda on: motion.REDUCED.update(on=not on)),
        ]
        for _kind, label, key, _g, fn, _more in FORMATS:  # shortcuts for the dock's tools
            self._act(label, functools.partial(fn, e), key)

    def _submenu(self, parent: QMenu, title: str, items) -> QMenu:
        m = RoundMenu(parent)
        m.setTitle(title)
        for a in items:
            m.addSeparator() if a is None else m.addAction(a)
        parent.addMenu(m)
        return m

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
        for a in (self.a_save, self.a_saveas, self.a_export, self.a_pdf, None, self.a_find, self.a_outline, None):
            m.addSeparator() if a is None else m.addAction(a)
        r = self.radio
        self.a_music.setText({"playing": "Pause music", "paused": "Resume music"}.get(r.state, "Play music"))
        playing = r.state != "off"
        self.a_next.setEnabled(playing)
        self.a_stop.setEnabled(playing)
        self._submenu(m, "Music", [*self.a_stations, None, self.a_music, self.a_next, self.a_stop])
        self._submenu(m, "View", [self.a_focus, self.a_view, self.a_theme, self.a_zen, None, self.a_zin, self.a_zout, self.a_zreset])
        self._submenu(m, "Preferences", [*self.prefs, None, self.a_welcome])
        m.addSeparator()
        for a in (self.a_support, self.a_about, self.a_quit):
            m.addAction(a)
        btn = self.titlebar.b_menu
        m.exec(btn.mapToGlobal(QPoint(btn.width() - m.sizeHint().width(), btn.height() + 4)))
        m.deleteLater()

    # ---- theme and view ----
    def apply_theme(self, t: Theme):
        if self._ready and self.isVisible() and not motion.REDUCED["on"]:
            Crossfade(self).run()  # dissolve from the old page to the new one
        use_theme(t)
        QApplication.instance().setStyleSheet(QSS.substitute(theme_tokens(t)))
        self.editor.apply_theme(t)
        self.refresh_preview()
        self.update()  # every painted widget reads the active theme
        self.session.put("theme", t.name)

    def toggle_theme(self):
        self.apply_theme(LIGHT if active() is DARK else DARK)
        self.notify("Light" if active() is LIGHT else "Dark")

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
        name, tip = VIEWS[mode]
        if self._ready:
            self.notify(name)
        b = self.titlebar.b_view
        b.mode = mode
        b.setToolTip(native_keys(tip + "  (Ctrl+Shift+P)"))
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
        typing = self._ready and not self._loading and self.editor.hasFocus()
        if typing and self.footer.floating and self.footer.presence >= 1 and not self.rest_timer.isActive():
            self.rest_timer.start()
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
        t, pt, base = active(), round(self._preview_pt(), 2), self._base_url()
        text = self.editor.toPlainText()
        key = (text, t.name, pt, base)
        if self.preview.is_current(key):
            return
        self._rseq += 1
        self._pending_key = key
        # Fonts are resolved here, on the GUI thread; the worker converts and builds the page.
        self.render_requested.emit(self._rseq, text, preview_css(t, pt), base)

    def _dispose_doc(self, doc):
        """Tearing down a long page takes as long as building it, so that also
        happens on the render thread, never between two keystrokes."""
        doc.setParent(None)
        doc.moveToThread(self._rthread)
        doc.deleteLater()

    def _rendered(self, seq: int, doc):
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
        self.session.put("font_pt", pt)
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
        self._apply_page_pad()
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
    def update_stats(self):
        self.update_words()
        self.update_position()

    def update_position(self):
        c = self.editor.textCursor()
        self._pos_text = f"Line {c.blockNumber() + 1}, column {c.positionInBlock() + 1}"
        self._stats_tip()

    def _stats_tip(self):
        words, chars, _ = self._count
        mins = max(1, round(words / 230)) if words else 0
        read = f"\n{mins} min read" if mins else ""
        self.lbl_words.setToolTip(f"{chars:,} characters{read}\n{getattr(self, '_pos_text', '')}")

    def update_words(self):
        sel = self.editor.textCursor().selectedText()
        text = sel or self.editor.toPlainText()
        self._count = (len(RE_WORD.findall(text)), len(text), bool(sel))
        if self._set_words_label():
            self._layout_dock()  # the dock grows with its label
        self._stats_tip()

    def _set_words_label(self) -> bool:
        words, _, sel = self._count
        label = f"{words:,} word{'' if words == 1 else 's'}" + (" selected" if sel else "")
        if words and not sel and "readtime" not in self._dock_hidden:
            label += f"  \u00b7  {max(1, round(words / 230))} min read"
        if label == self.lbl_words.text():
            return False
        self.lbl_words.setText(label)
        return True

    def _update_title(self, *_):
        name = self.path.name if self.path else "Untitled"
        dirty = self.editor.document().isModified()
        self.titlebar.set_title(name, dirty)
        self.titlebar.b_save.setToolTip(native_keys("Save  (Ctrl+S)" if dirty or self.path is None else "Saved  (Ctrl+S)"))
        self.setWindowTitle(f"{name}{'*' if dirty else ''} \u2013 {APP_NAME}")

    # ---- files ----
    def _confirm(self, title, text, buttons) -> str:
        return ThemedDialog(self, title, text, buttons).ask()

    def _alert(self, title: str, err: OSError, name: str = ""):
        detail = str(err.strerror or err)
        self._confirm(title, f"{name}: {detail}" if name else detail, [("Close", "cancel", True)])

    def _stem(self) -> str:
        return self.path.stem if self.path else "Untitled"

    def _ask_path(self, title: str, ext: str, filt: str, start: Path | None = None) -> Path | None:
        start = start or (self.path.parent if self.path else Path.home()) / f"{self._stem()}.{ext}"
        name, _ = QFileDialog.getSaveFileName(self, title, str(start), filt)
        return Path(name) if name else None

    def _load(self, text: str, path: Path | None, modified: bool = False):
        """Put a document on the page: a file, a recovered draft or a blank sheet."""
        self._remember_position()
        self.path = path
        self._loading = True
        self.editor.setPlainText(text)
        self._loading = False
        doc = self.editor.document()
        doc.clearUndoRedoStacks()
        doc.setModified(modified)
        if not modified:
            self.session.clear_draft()
        self._update_title()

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
        if self.maybe_save():
            self._load("", None)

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
            self._alert("Couldn\u2019t open the file", err, p.name)
            return
        self._load(text, p)
        self.session.add_recent(p)
        # come back to the paragraph you were writing last time
        c = self.editor.textCursor()
        c.setPosition(min(self.session.position(p), len(text)))
        self.editor.setTextCursor(c)
        QTimer.singleShot(0, self.editor.centerCursor)

    def save(self) -> bool:
        return self.save_as() if self.path is None else self._write(self.path)

    def save_as(self) -> bool:
        p = self._ask_path("Save Markdown file", "md", MD_FILTER, self.path)
        return p is not None and self._write(p if p.suffix else p.with_suffix(".md"))

    def _write(self, p: Path) -> bool:
        try:
            p.write_text(self.editor.toPlainText(), encoding="utf-8", newline="\n")
        except OSError as err:
            self._alert("Couldn\u2019t save the file", err, p.name)
            return False
        self.path = p
        self.editor.document().setModified(False)
        self.session.clear_draft()
        self.session.add_recent(p)
        self._update_title()
        self.notify(f"Saved {p.name}")
        return True

    def export_html(self):
        p = self._ask_path("Export as HTML", "html", "HTML (*.html)")
        if p is None:
            return
        try:
            p.write_text(html_page(self.editor.toPlainText(), active(), self._stem()), encoding="utf-8")
        except OSError as err:
            self._alert("Couldn\u2019t export", err)
            return
        self.notify(f"Exported {p.name}")

    def export_pdf(self):
        p = self._ask_path("Export as PDF", "pdf", "PDF (*.pdf)")
        if p is not None:
            write_pdf(str(p), self.editor.toPlainText(), self._stem())
            self.notify(f"Exported {p.name}")

    def support(self):
        QDesktopServices.openUrl(QUrl(SUPPORT_URL))

    def about(self):
        r = self._confirm(
            f"{APP_NAME} {APP_VERSION}",
            "A calm place to write Markdown.\n\nFree and open source. Your files never leave your computer; "
            "the radio is the only part that goes online, and only when you press play.\n\n"
            "Made by the Raining Company. Set in Inter, iA Writer Quattro and Literata; icons by Lucide.",
            [("Close", "cancel", False), ("Support Raining Md", "support", True)],
        )
        if r == "support":
            self.support()

    def _save_draft(self):
        if self.editor.document().isModified():
            self.session.save_draft(self.editor.toPlainText(), self.path)

    def _remember_position(self):
        if self.path is not None:
            self.session.remember_position(self.path, self.editor.textCursor().position())

    def _open_recent(self, p: Path):
        if p.is_file() and self.maybe_save():
            self.open_path(p)

    def show_outline(self):
        """Jump to any heading. The one you are inside is marked."""
        m = RoundMenu(self)
        heads = self.editor.headings()
        here = self.editor.textCursor().blockNumber()
        current = max((h for h in heads if h[2] <= here), key=lambda h: h[2], default=None)
        if not heads:
            m.addAction("No headings yet. Start a line with # to add one.").setEnabled(False)
        top = min((h[0] for h in heads), default=1)
        for level, title, num in heads[:60]:
            label = "    " * (level - top) + (title if len(title) < 60 else title[:57] + "\u2026")
            a = m.addAction(("\u25cf  " if (level, title, num) == current else "     ") + label)
            a.triggered.connect(lambda _=False, n=num: self.editor.goto_block(n))
        btn = self.titlebar.b_outline
        m.exec(btn.mapToGlobal(QPoint(0, btn.height() + 4)))
        m.deleteLater()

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
        files = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        imgs = [f for f in files if f.suffix.lower() in IMAGE_EXT]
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
        doc = next((f for f in files if f.is_file()), None)
        if doc is not None and self.maybe_save():
            self.open_path(doc)

    # ---- window plumbing ----
    def closeEvent(self, e):
        if not self.maybe_save():
            e.ignore()
            return
        self.session.put("geometry", self.saveGeometry())
        self._remember_position()
        self.radio.shutdown()
        self._rthread.quit()
        self._rthread.wait(2000)
        e.accept()

    def paintEvent(self, _e):
        t = active()
        self._round_paint(QPainter(self), t.bg, None if is_flat(self) else t.line)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._round_apply()
        if hasattr(self, "waves"):
            self._adapt_title()
            self._place_overlays()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:
            m = 0 if is_flat(self) else self.EDGE
            self.layout().setContentsMargins(m, m, m, m)
            self.titlebar.set_maximised(self.isMaximized())
            self._round_apply()
            self._place_overlays()
            self.update()
        super().changeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._round_apply()
        self._dock_mode()
        self.editor.setFocus()
        if self._welcome_pending:
            self._welcome_pending = False
            self.play_welcome()  # before the first paint, so the editor never flashes
