"""Small, quiet motion: everything here runs on one QVariantAnimation per effect,
eases out, finishes in under a third of a second and respects reduced motion."""
from __future__ import annotations

import os

from ._qt import *  # noqa: F401,F403
from .theme import UI_FONTS, active, ease_out, make_font, mix

# Set RAINING_MD_REDUCED_MOTION=1 (or untick "Animations" in the menu) to make
# every effect jump straight to its end state.
REDUCED = {"on": os.environ.get("RAINING_MD_REDUCED_MOTION") == "1"}

FAST, MEDIUM, SLOW = 140, 220, 320


def animate(owner: QObject, ms: int, on_value, on_done=None, curve=QEasingCurve.Type.OutCubic) -> QVariantAnimation:
    """Run on_value(t) for t in 0..1, then on_done(). Returns the animation."""
    a = QVariantAnimation(owner)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(1 if REDUCED["on"] else ms)
    a.setEasingCurve(curve)
    a.valueChanged.connect(lambda v: on_value(float(v)))
    if on_done is not None:
        a.finished.connect(on_done)
    a.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return a


def stop(anim: QVariantAnimation | None):
    """Stop an animation that may already have finished and deleted itself."""
    if anim is None:
        return
    try:
        anim.stop()
    except RuntimeError:
        pass


class Crossfade(QWidget):
    """Freezes a picture of `target`, lays it on top, then fades it away, so a
    theme switch dissolves instead of flashing."""

    def __init__(self, target: QWidget):
        super().__init__(target)
        self._pix = target.grab()
        self._alpha = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(target.rect())
        self.show()
        self.raise_()

    def run(self, ms: int = SLOW):
        def step(t):
            self._alpha = 1.0 - t
            self.update()

        animate(self, ms, step, self.deleteLater, QEasingCurve.Type.InOutSine)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setOpacity(self._alpha)
        p.drawPixmap(0, 0, self._pix)


class Toast(QWidget):
    """A pill that rises from the footer, says one short thing, and leaves.
    New messages replace the old one instead of stacking."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.text = ""
        self._t = 0.0
        self._font = make_font(UI_FONTS, 9.5, QFont.Weight.DemiBold)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._leave)
        self._anim: QVariantAnimation | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def show_message(self, text: str, ms: int = 1800):
        fm = QFontMetricsF(self._font)
        room = max(120, self.parentWidget().width() - 120)  # long track titles end in an ellipsis
        self.text = fm.elidedText(text, Qt.TextElideMode.ElideRight, room - 40)
        w, h = int(fm.horizontalAdvance(self.text) + 40), 34
        self.resize(w, h)
        self._place()
        self.show()
        self.raise_()
        self._run(1.0)
        self._timer.start(ms)

    def _place(self):
        par = self.parentWidget()
        bottom = getattr(par, "toast_bottom", lambda: par.height() - 20)()
        self.move((par.width() - self.width()) // 2, int(bottom - self.height() - 14 + (1 - ease_out(self._t)) * 12))

    def _run(self, target: float):
        stop(self._anim)
        start = self._t

        def step(v):
            self._t = start + (target - start) * v
            self._place()
            self.update()

        self._anim = animate(self, MEDIUM, step, (lambda: self.hide()) if target == 0 else None)

    def _leave(self):
        self._run(0.0)

    def paintEvent(self, _e):
        if self._t <= 0:
            return
        t = active()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(min(1.0, self._t * 1.4))
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(t.line, 1))
        p.setBrush(t.fg)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(t.bg)
        p.setFont(self._font)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text)


class HoverMixin:
    """Gives a painted button a 0..1 hover level that eases in and out, instead
    of snapping the highlight on and off."""

    _hover = 0.0

    def _hover_to(self, target: float):
        stop(getattr(self, "_hover_anim", None))
        start = self._hover

        def step(v):
            self._hover = start + (target - start) * v
            self.update()

        self._hover_anim = animate(self, FAST if target else MEDIUM, step)

    def enterEvent(self, e):
        self._hover_to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover_to(0.0)
        super().leaveEvent(e)


def blend(a: QColor, b: QColor, t: float) -> QColor:
    return mix(a, b, max(0.0, min(1.0, t)))
