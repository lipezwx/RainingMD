"""Three steps, shown once at the first start: link, look, go.

Each step is the real thing in small, not a picture of it. The same water, the
same drops and the same cat act out the sentence underneath, and on the last
step they are yours to play with."""
from __future__ import annotations

from ._qt import *  # noqa: F401,F403
from .theme import *  # noqa: F401,F403
from .chrome import rounded_path
from .links import NoteIndex
from .nexus import Water
from . import motion

LINE = "Water the plants in the [[Balcony garden]]"
LOOSE = {"Today": "", "Balcony garden": ""}
LINKED = {"Today": "[[Balcony garden]]", "Balcony garden": ""}
NOTEBOOK = {
    "Today": "[[Balcony garden]] [[Family recipes]] [[Reading list]]",
    "Balcony garden": "[[Rain barrel]] [[Seeds to try]]", "Rain barrel": "", "Seeds to try": "",
    "Family recipes": "[[Corn cake]] [[Bean soup]]", "Corn cake": "", "Bean soup": "",
    "Reading list": "", "Gift ideas": "", "Tax papers": "",
}


def steps() -> list[tuple[str, str]]:
    return [
        ("Link your notes as you write", "Type [[ and pick a note. That is all it takes to connect the two."),
        ("The Nexus shows how they connect",
         f"Open it with the drop at the top, or {native_keys('Ctrl+Shift+G')}. The note you are in holds the cat, and every ring is one link further away."),
        ("Click a drop to go there", "It comes to the middle and brings its own connections along. Drag to turn the water, scroll to come closer. Try it."),
    ]


class Typing(QWidget):
    """One line being written, as it looks in the editor."""

    def __init__(self, parent):
        super().__init__(parent)
        self.theme, self.n = DARK, 0
        self.font_ = make_font(WRITE_FONTS, 12)
        fm = QFontMetricsF(self.font_)
        self.resize(int(fm.horizontalAdvance(LINE)) + 48, int(fm.height()) + 26)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _e):
        t, p, fm = self.theme, QPainter(self), QFontMetricsF(self.font_)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(t.line, 1))
        p.setBrush(t.raised)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.setFont(self.font_)
        x, y, a, b = 24.0, (self.height() + fm.ascent() - fm.descent()) / 2, LINE.index("[["), LINE.index("]]")
        for start, end, colour in ((0, a, t.fg), (a, a + 2, t.muted), (a + 2, b, t.fg), (b, b + 2, t.muted)):
            part = LINE[start: min(end, self.n)]
            w = fm.horizontalAdvance(part)
            p.setPen(colour)
            p.drawText(QPointF(x, y), part)
            if start == a + 2 and part:
                p.drawLine(QPointF(x, y + 3), QPointF(x + w, y + 3))
            x += w
        if self.n < len(LINE):
            p.fillRect(QRectF(x + 1, y - fm.ascent(), 2, fm.height()), t.fg)


class Hand(QWidget):
    """A pointer that shows where to click, until you take over."""

    def __init__(self, parent):
        super().__init__(parent)
        self.theme, self.pressed = DARK, 0.0
        self.resize(44, 44)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def paintEvent(self, _e):
        t, p = self.theme, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if 0 < self.pressed < 1:
            c = QColor(t.fg)
            c.setAlphaF(1 - self.pressed)
            p.setPen(QPen(c, 2))
            r = 4 + 15 * self.pressed
            p.drawEllipse(QPointF(16, 14), r, r)
        arrow = QPolygonF([QPointF(16 + x, 14 + y) for x, y in ((0, 0), (0, 17), (4.6, 13), (7.6, 20), (10.6, 18.7), (7.7, 12), (13.6, 12))])
        p.setPen(QPen(t.bg, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(t.fg)
        p.drawPolygon(arrow)


class Dots(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.theme, self.at, self.count = DARK, 0, 3
        self.setFixedSize(64, 12)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        x = 0.0
        for i in range(self.count):
            w = 24.0 if i == self.at else 8.0
            p.setBrush(self.theme.fg if i == self.at else self.theme.dim)
            p.drawRoundedRect(QRectF(x, 2, w, 8), 4, 4)
            x += w + 8


class Guide(QWidget):
    finished = Signal()
    stepped = Signal(int)

    def __init__(self, parent, theme: Theme, last_word: str = "Start writing"):
        super().__init__(parent)
        self.radius, self.step, self.last_word = 0.0, -1, last_word
        self._run = 0          # goes up with every step, so a late timer knows it is late
        index = NoteIndex()
        self.graphs = [index.of_texts(t) for t in (LOOSE, LINKED, NOTEBOOK)]
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("How the Nexus works")

        self.water = Water(self)
        self.water.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.water.touched.connect(lambda _w: self._mine())
        self.water.open_note.connect(lambda _k: self.water.go_to("today"))  # nothing to open in here
        self.typing, self.hand = Typing(self), Hand(self)
        self.title, self.text = QLabel("", self), QLabel("", self)
        self.title.setFont(make_font(READ_FONTS, 20, QFont.Weight.DemiBold))
        self.text.setFont(make_font(UI_FONTS, 11))
        for w in (self.title, self.text):
            w.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            w.setWordWrap(True)
        self.dots = Dots(self)

        def button(text: str, name: str, clicked) -> QPushButton:
            b = QPushButton(text, self)
            b.setObjectName(name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False: clicked())
            return b

        self.b_skip = button("Skip", "quiet", self.finish)
        self.b_back = button("Back", "ghost", lambda: self.show_step(self.step - 1))
        self.b_next = button("Next", "primary", self.next)
        self.set_theme(theme)

    # ---- control ----
    def start(self):
        self.show()
        self.raise_()
        self.setFocus()
        self.show_step(0)

    def next(self):
        self.show_step(self.step + 1) if self.step < 2 else self.finish()

    def finish(self):
        if self.isHidden():
            return
        if not motion.REDUCED["on"] and self.isVisible():
            motion.Crossfade(self.window()).run(motion.MEDIUM)
        self._run += 1
        self.water.timer.stop()
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def set_theme(self, t: Theme):
        self.theme = t
        for w in (self.water, self.typing, self.hand, self.dots):
            w.theme = t
        self.text.setStyleSheet(f"color:{t.soft.name()}")
        self.update()

    def later(self, ms: int, do):
        """Do something in a moment, unless the step has changed by then."""
        run = self._run
        QTimer.singleShot(0 if motion.REDUCED["on"] else ms, self, lambda: do() if run == self._run else None)

    def show_step(self, i: int):
        i = max(0, min(2, i))
        came, self.step = self.step, i
        self._run += 1
        title, text = steps()[i]
        self.title.setText(title)
        self.text.setText(text)
        self.dots.at = i
        self.dots.update()
        self.b_back.setVisible(i > 0)
        self.b_next.setText(self.last_word if i == 2 else "Next")
        self.b_skip.setVisible(i < 2)
        self.typing.setVisible(i == 0)
        self.hand.hide()
        self.water.captions = i == 1
        self.water.trail.clear()
        self.water._set_hover("")
        self.water.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, i < 2)
        self._place()
        self.water.reset_view()
        if i == 0:
            self.typing.n = 0
            self.water.show_graph(self.graphs[0], "today", arrive=came < 0)
            self._type()
        else:
            self.water.show_graph(self.graphs[2], "today")
            if i == 2:
                self.later(1100, self._point)
        self.stepped.emit(i)

    # ---- step 1: the line writes itself, then the two notes meet ----
    def _type(self):
        t = self.typing
        t.n = len(LINE) if motion.REDUCED["on"] else t.n + 1
        t.update()
        if t.n < len(LINE):
            self.later(620 if t.n == LINE.index("[[") + 2 else 42, self._type)
        else:
            self.later(260, lambda: self.water.show_graph(self.graphs[1], "today"))

    # ---- step 3: show one click, then hand over ----
    def _point(self):
        key = "family recipes"
        if motion.REDUCED["on"] or key not in self.water._at_px:
            return
        x, y, size = self.water._at_px[key]
        to = QPointF(x - 14, y - size * 0.45 - 12)
        start = QPointF(to.x() + 210, to.y() + 120)
        self.hand.pressed = 0.0
        self.hand.show()
        self.hand.raise_()
        run = self._run

        def move(t):
            if run == self._run:
                self.hand.move((start + (to - start) * t).toPoint())

        def press():
            if run != self._run:
                return
            self.water._set_hover(key)
            motion.animate(self, 300, self._pressing)
            self.later(420, self._clicked)

        motion.animate(self, 950, move, press, QEasingCurve.Type.InOutCubic)

    def _pressing(self, t: float):
        self.hand.pressed = t
        self.hand.update()

    def _clicked(self):
        self.hand.hide()
        self.water.go_to("family recipes")
        self.later(1500, lambda: self._turn(0.6))
        self.later(2700, lambda: self._turn(0.0))

    def _turn(self, yaw: float):
        self.water._goal[0] = yaw
        self.water._wake()

    def _mine(self):
        """You touched the water: the demonstration is over."""
        if self.step == 2 and not self.hand.isHidden():
            self.hand.hide()
        self._run += 1

    # ---- keys and geometry ----
    def keyPressEvent(self, e):
        key, at = e.key(), self.focusWidget()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and isinstance(at, QPushButton) and at.hasFocus():
            at.click()
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.next()
        elif key == Qt.Key.Key_Left and self.step:
            self.show_step(self.step - 1)
        elif key == Qt.Key.Key_Escape:
            self.finish()

    def _place(self):
        w, h = self.width(), self.height()
        tw = min(560, w - 48)
        self.title.setGeometry((w - tw) // 2, 0, tw, max(30, self.title.heightForWidth(tw)))
        self.text.setGeometry((w - tw) // 2, 0, tw, max(20, self.text.heightForWidth(tw)))
        foot = 24 + 38 + 22 + self.text.height() + 8 + self.title.height() + 6
        self.water.top = 74.0 if self.step == 0 else 22.0
        self.water.foot = 8.0
        self.water.setGeometry(0, 0, w, max(120, h - foot))
        y = h - foot + 6
        self.title.move(self.title.x(), y)
        self.text.move(self.text.x(), y + self.title.height() + 8)
        row = h - 24 - 38
        for b in (self.b_skip, self.b_back, self.b_next):
            b.adjustSize()
        left = (w - tw) // 2
        self.b_next.setGeometry(left + tw - max(110, self.b_next.width()), row, max(110, self.b_next.width()), 38)
        self.b_back.setGeometry(left, row, max(84, self.b_back.width()), 38)
        self.b_skip.move(left if self.step == 0 else left + self.b_back.width() + 8, row + 2)
        self.dots.move((w - self.dots.width() + 8) // 2, row + 13)
        self.typing.move((w - self.typing.width()) // 2, 22)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def paintEvent(self, _e):
        p = QPainter(self)
        if self.radius:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillPath(rounded_path(QRectF(self.rect()), self.radius, top=False), self.theme.bg)
        else:
            p.fillRect(self.rect(), self.theme.bg)
