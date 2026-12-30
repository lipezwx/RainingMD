"""The Nexus: every note in the folder, and the water between them.

The open note is the drop with the cat in it, and it has just landed. Each ring
around it is one link further away. Notes no link reaches are still falling;
names that are linked but not written yet are hollow drops, waiting.

Distance means something here, which is the point: the picture is laid out from
links, not shaken into place, so the same notes always land in the same spots.
`scene` draws it in three dimensions; where that is not possible the same
layout and camera are drawn flat, below."""
from __future__ import annotations

import functools
import html as htmllib
import math
import random
import time
from pathlib import Path
from urllib.parse import quote, unquote

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from .chrome import rounded_path
from .links import Graph, NoteIndex, plain, shorten
from .scene import GLYPHS, Bead, Camera, Cat, Frame, Scene
from . import motion

MAX_RINGS = 4       # links further away than this share the last ring
MAX_DROPS = 420     # beyond this a picture stops helping; search still finds the rest
MAX_FALLING = 60
GLIDE = 640         # ms for the notes to change places: long enough to follow one with your eyes
MIDDLE = 2.7        # how tall the drop in the middle stands


class NexusWorker(QObject):
    """Reads the folder on its own thread; the window only swaps the result in."""

    done = Signal(int, object)

    def __init__(self):
        super().__init__()
        self.index = NoteIndex()

    @Slot(int, str, str, str)
    def build(self, seq: int, root: str, live_path: str, live_text: str):
        try:
            graph = self.index.build(Path(root), (Path(live_path), live_text) if live_path else None)
        except Exception:  # an unreadable folder must never take the app down
            graph = Graph(Path(root))
        try:
            self.done.emit(seq, graph)
        except RuntimeError:  # the window closed while the folder was being read
            pass


# --------------------------------------------------------------------------- #
# Layout: links in, places on the water out. Pure arithmetic, so it can be tested.
# --------------------------------------------------------------------------- #
class Spot:
    """Where one drop is, in the scene's own units."""

    __slots__ = ("x", "y", "z", "size", "ring", "alpha")

    def __init__(self, x: float, z: float, size: float, ring: int, y: float = 0.0, alpha: float = 1.0):
        self.x, self.y, self.z, self.size, self.ring, self.alpha = x, y, z, size, ring, alpha

    def toward(self, b: "Spot", t: float, lift: float = 0.0) -> "Spot":
        def f(p, q):
            return p + (q - p) * t

        return Spot(f(self.x, b.x), f(self.z, b.z), f(self.size, b.size), b.ring, f(self.y, b.y) + lift, f(self.alpha, b.alpha))


class Layout:
    def __init__(self):
        self.spots: dict[str, Spot] = {}                          # notes on the water
        self.falling: dict[str, tuple[float, float, float]] = {}  # notes no link reaches: across, down (0..1), size
        self.rings: list[float] = []                              # how far out each ring is
        self.hidden = 0                                           # notes left out of the picture

    @property
    def span(self) -> float:
        return max(5.4, self.rings[-1] if self.rings else 0.0)


def spread(angles: list[float], gap: float) -> list[float]:
    """Nudge sorted angles apart until neighbours have `gap` between them, going
    round the circle. Order is kept, so threads still do not cross."""
    n = len(angles)
    if n < 2:
        return angles
    gap = min(gap, math.tau / n * 0.98)
    a = list(angles)
    for _ in range(80):
        moved = 0.0
        for i in range(n):
            j = (i + 1) % n
            short = gap - ((a[j] - a[i]) if j else (a[0] + math.tau - a[-1]))
            if short > 1e-4:
                a[i] -= short / 2
                a[j] += short / 2
                moved = max(moved, short)
        if moved < 0.002:
            break
    return a


def lay_out(g: Graph, center: str) -> Layout:
    out = Layout()
    rings, parent, loose = g.rings(center)
    if len(rings) > MAX_RINGS + 1:
        rings = rings[:MAX_RINGS] + [[k for r in rings[MAX_RINGS:] for k in r]]
    room = MAX_DROPS
    for i, r in enumerate(rings):
        out.hidden += max(0, len(r) - room)
        rings[i] = sorted(r, key=lambda k: -g.degree(k))[:room] if len(r) > room else r
        room -= len(rings[i])
    for i, r in enumerate(rings[1:]):
        base = (3.5, 5.7, 7.5, 9.0)[i]
        out.rings.append(max(base, (out.rings[-1] + 1.7) if out.rings else 0, min(base * 1.45, len(r) * 0.86 / math.tau)))
    out.spots[center] = Spot(0, 0, MIDDLE, 0)

    # Each note gets a slice of the circle as wide as what hangs off it, and
    # passes its slice on to the notes reached through it: threads never cross
    # on the way out.
    shown = {k for r in rings for k in r}
    kids: dict[str, list[str]] = {}
    for r in rings[1:]:
        for k in r:
            p = parent[k]
            while p not in shown:
                p = parent[p]
            kids.setdefault(p, []).append(k)
    leaves: dict[str, int] = {}
    for r in reversed(rings):
        for k in r:
            leaves[k] = max(1, sum(leaves[c] for c in kids.get(k, ()) if c in leaves))
    weight = {k: n ** 0.7 for k, n in leaves.items()}
    angle = {center: 0.0}
    todo = [(center, 0.0, math.tau)]
    while todo:
        key, start, span = todo.pop()
        mine = kids.get(key, [])
        total = sum(weight[c] for c in mine)
        # a small branch stays close behind its parent instead of fanning wide
        use = span if key == center else min(span, 0.5 + 0.6 * leaves[key])
        a = start + (span - use) / 2
        for c in mine:
            s = use * weight[c] / total
            angle[c] = a + s / 2
            todo.append((c, a, s))
            a += s

    # Turn the whole picture until the first ring keeps clear of the drop in the
    # middle, which would hide what is right behind it.
    if len(rings) > 1 and len(rings[1]) < 24:
        def crowding(turn: float) -> float:
            total = -0.02 * math.cos(turn)
            for i, r in enumerate(rings[1:3]):
                for k in r:
                    x, z = out.rings[i] * math.cos(angle[k] + turn), math.sin(angle[k] + turn)
                    if z < 0:
                        total += (2.0, 0.7)[i] * math.exp(-((x / 1.6) ** 4))
                    elif i == 0:  # its name lies right in front of it
                        total += math.exp(-((x / 2.0) ** 4)) * (1.0 - 0.12 * z)
            return total

        turn = min((math.tau * n / 72 for n in range(72)), key=crowding)
        angle = {k: a + turn for k, a in angle.items()}

    for i, r in enumerate(rings[1:], 1):
        radius = out.rings[i - 1]
        crowded = len(r) > math.tau * radius / 1.25
        order = sorted(r, key=lambda k: angle[k] % math.tau)
        angle.update(zip(order, spread([angle[k] % math.tau for k in order], (0.5 if crowded else 1.5) / radius)))
        for n, k in enumerate(order):
            f = 1.0 + (0.07 * (n % 3 - 1) if crowded else 0.0)
            size = min(1.7, (1.02, 0.86, 0.72, 0.64)[i - 1] + 0.17 * math.sqrt(max(0, g.degree(k) - 1)))
            if crowded and len(r) > 60:
                size *= 0.78
            out.spots[k] = Spot(radius * f * math.cos(angle[k]), radius * f * math.sin(angle[k]), size, i)

    falling = loose[:MAX_FALLING]
    out.hidden += len(loose) - len(falling)
    rows = 1 if len(falling) <= 6 else 2 if len(falling) <= 20 else 3
    cols = math.ceil(len(falling) / rows) or 1
    for n, k in enumerate(falling):
        rnd = random.Random(k)  # the same note falls in the same place every time
        row, col = n % rows, n // rows
        across = (col + 0.5 + (0.5 * row / rows if rows > 1 else 0) + rnd.uniform(-0.12, 0.12)) / (cols + (0.5 if rows > 1 else 0))
        out.falling[k] = (min(0.97, max(0.03, across)), (row + 0.5 + rnd.uniform(-0.16, 0.16)) / rows, (0.72, 0.62, 0.52)[rows - 1])
    return out


def relation(g: Graph, center: str, key: str, ring: int) -> str:
    """How a note is tied to the one in the middle, in words."""
    if key == center:
        return "you are here"
    if g.notes[key].path is None:
        return "not written yet"
    here, there = key in g.back.get(center, ()), key in g.links.get(center, ())
    if here and there:
        return "linked both ways"
    if here:
        return "links to this note"
    if there:
        return "linked from this note"
    if key in g.mentions.get(center, ()) or key in g.mentioned.get(center, ()):
        return "mentioned, not linked"
    if ring < 0:
        return "no path from here" if g.degree(key) else "no links yet"
    return f"{ring} links away" if ring < MAX_RINGS else f"{MAX_RINGS} or more links away"


# --------------------------------------------------------------------------- #
# Shapes: both drops come from the brand mark, one unit high, tip up, standing
# on the origin
# --------------------------------------------------------------------------- #
@functools.lru_cache(maxsize=1)
def cat_drop() -> QPainterPath:
    path = brand_path()
    r = path.boundingRect()
    return QTransform().scale(1 / r.height(), 1 / r.height()).translate(-r.center().x(), -r.bottom()).map(path)


@functools.lru_cache(maxsize=1)
def drop() -> QPainterPath:
    p = QPainterPath(QPointF(0, -1))
    p.cubicTo(-0.159, -0.768, -0.377, -0.585, -0.377, -0.377)
    p.arcTo(QRectF(-0.377, -0.754, 0.754, 0.754), 180, 180)
    p.cubicTo(0.377, -0.585, 0.159, -0.768, 0, -1)
    return p


class Taken:
    """Places on the picture that are already in use, kept in squares so asking stays quick."""

    CELL = 72.0

    def __init__(self):
        self.cells: dict[tuple[int, int], list[QRectF]] = {}

    def _around(self, r: QRectF):
        for i in range(int(r.left() // self.CELL), int(r.right() // self.CELL) + 1):
            for j in range(int(r.top() // self.CELL), int(r.bottom() // self.CELL) + 1):
                yield i, j

    def add(self, r: QRectF):
        for c in self._around(r):
            self.cells.setdefault(c, []).append(r)

    def free(self, r: QRectF) -> bool:
        return not any(r.intersects(q) for c in self._around(r) for q in self.cells.get(c, ()))


# --------------------------------------------------------------------------- #
# The water
# --------------------------------------------------------------------------- #
class Water(QWidget):
    open_note = Signal(str)
    centered = Signal(str)
    typed = Signal(str)
    touched = Signal(str)     # "click", "turn" or "zoom": the hint knows when it is no longer needed

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = DARK
        self.graph: Graph | None = None
        self.center = ""
        self.hover = ""
        self.query = ""
        self.trail: list[str] = []     # where you have been, for the way back
        self.lay = Layout()
        self.captions = False          # the guide names the rings
        self.top, self.foot = 58.0, 30.0   # room for what lies over the picture
        self.keep_clear: list[QRectF] = []
        # the picture
        self.scene: Scene | None = None
        self._opened = False
        self.cam, self.cat = Camera(), Cat()
        self._goal = [0.0, self.cam.pitch, 1.0]   # yaw, pitch, zoom the camera is on its way to
        self._view_from = self._view_to = self._view()
        self._from: dict[str, Spot] = {}
        self._t = 1.0
        self._leap = False             # the middle drop comes from above, not from its ring
        self._anim = None
        self._order: list[str] = []
        self._at_px: dict[str, tuple[float, float, float]] = {}  # x, y of the foot and size, in pixels
        self._bits: list[list[float]] = []                       # spray and Markdown in the air
        self._scale, self._cost = 1.0, 8.0
        self._names: QPixmap | None = None
        self._names_key = None
        self._shown: set[str] = set()
        self._widths: dict[tuple[str, int], tuple[str, float]] = {}
        # the hand
        self._press: QPointF | None = None
        self._turning = False
        self._last = QPointF()
        self._still_rain: QPixmap | None = None
        self._still_key = None
        self._now = time.monotonic()
        self._zzz = 0.0
        self.timer = QTimer(self, timeout=self._tick)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Nexus")
        self.f_near = make_font(UI_FONTS, 10, QFont.Weight.Medium)
        self.f_far = make_font(UI_FONTS, 9)
        self.f_mid = make_font(READ_FONTS, 13.5, QFont.Weight.DemiBold)

    # ---- content ----
    def show_graph(self, g: Graph, center: str, arrive: bool = False):
        """A new picture. `arrive` lets the drop fall in, for when the Nexus opens."""
        old, view = {} if arrive else self._world(), self._view()
        same = not arrive and self.graph is not None and center == self.center
        self.graph, self.center = g, center
        self.trail = [k for k in self.trail if k in g.notes]
        if self.hover not in g.notes:
            self.hover = ""
        if arrive:
            self._goal = [0.0, math.radians(34), 1.0]
            self.cam.yaw, self.cam.pitch, self.cam.zoom = -0.55, math.radians(60), 0.72
            if motion.REDUCED["on"]:
                self.cam.yaw, self.cam.pitch, self.cam.zoom = self._goal
        self._relayout()
        if same and self._same_places(old):
            self._threads()
            self.update()
            return
        self._move(old, None if arrive else view)

    def _view(self) -> tuple[float, float, float]:
        return self.cam.fit, self.cam.ox, self.cam.oy

    def _same_places(self, old: dict[str, Spot]) -> bool:
        new = self.lay.spots
        return self._t >= 1 and all(k in old and abs(old[k].x - s.x) + abs(old[k].z - s.z) < 0.01 for k, s in new.items()) and set(old) == set(new) | set(self.lay.falling)

    def go_to(self, key: str, remember: bool = True):
        if not self.graph or key not in self.graph.notes or key == self.center:
            return
        if remember:
            self.trail.append(self.center)
        old, view = self._world(), self._view()
        self.center, self.hover = key, ""
        self._relayout()
        self._move(old, view)
        self.centered.emit(key)

    def go_back(self):
        if self.trail:
            self.go_to(self.trail.pop(), remember=False)

    def _relayout(self):
        self.lay = lay_out(self.graph, self.center) if self.graph and self.center else Layout()
        self._order = list(self.lay.spots)
        self._frame_camera()

    def _frame_camera(self):
        """Fit the rings between what lies over the picture, and leave the sky its band."""
        sky = min(118.0, max(74.0, self.height() * 0.16)) if self.lay.falling else 0.0
        box = QRectF(34, self.top + sky, max(60, self.width() - 68), max(60, self.height() - self.top - sky - self.foot - 26))
        yaw, pitch = self.cam.yaw, self.cam.pitch
        self.cam.yaw, self.cam.pitch = 0.0, math.radians(34)  # framed for the resting view; turning must not zoom
        self.cam.frame(self.width(), self.height(), self.lay.span, MIDDLE * 0.9, box)
        self.cam.yaw, self.cam.pitch = yaw, pitch
        self.cam.update()
        self._view_to = self._view()

    def _place(self, key: str) -> Spot:
        s = self.lay.spots.get(key)
        if s is not None:
            return s
        # falling notes stay in the sky behind the water, whichever way you turn it
        across, down, size = self.lay.falling[key]
        sky = min(118.0, max(74.0, self.height() * 0.16))
        depth = self.cam.fit + 2.0
        x, y, z = self.cam.place(24 + across * (self.width() - 48), self.top + 12 + down * (sky - 26) + size * 14, depth)
        return Spot(x, z, size * self.cam.fit / 24, -1, y)

    def _world(self) -> dict[str, Spot]:
        """Where every drop is right now, half way between places or not."""
        keys = list(self.lay.spots) + list(self.lay.falling)
        if self._t >= 1:
            return {k: self._place(k) for k in keys}
        e, out = 1 - (1 - self._t) ** 3, {}
        for k in keys:
            to, start = self._place(k), self._from.get(k)
            if k == self.center:
                if self._leap:                      # falls in from above
                    out[k] = Spot(to.x, to.z, to.size, 0, 10 * (1 - min(1.0, self._t / 0.7) ** 2))
                else:                               # lifts off its ring and drops into the middle
                    out[k] = start.toward(to, e, math.sin(math.pi * e) * 1.9) if start else to
            else:
                out[k] = start.toward(to, e) if start else to
        return out

    def _move(self, old: dict[str, Spot], view: tuple[float, float, float] | None):
        """Let everything glide from where it was. No `view` to come from means the drop falls in."""
        self._from = {}
        for k in list(self.lay.spots) + list(self.lay.falling):
            s = self._place(k)
            if k in old:
                self._from[k] = old[k]
            elif s.ring > 0:  # new here: it spreads out from the middle
                self._from[k] = Spot(s.x * 0.7, s.z * 0.7, s.size * 0.5, s.ring, 0.0, 0.0)
            elif s.ring < 0:
                self._from[k] = Spot(s.x, s.z, s.size, -1, s.y + 1.5, 0.0)
        self._leap = view is None or self.center not in old
        self._view_from = view or self._view_to
        self._t = 0.0
        self._threads()
        motion.stop(self._anim)
        self._anim = motion.animate(self, GLIDE, self._step, self._landed, QEasingCurve.Type.Linear)
        self._wake()

    def _step(self, t: float):
        """The camera steps back or closer along with the notes, so nothing jumps."""
        self._t, e = t, 1 - (1 - t) ** 3
        self.cam.fit, self.cam.ox, self.cam.oy = (a + (b - a) * e for a, b in zip(self._view_from, self._view_to))
        self.cam.update()
        self.update()

    def _landed(self):
        self._step(1.0)
        if not motion.REDUCED["on"]:
            self.cat.land(1.0 if self._leap else 0.8)
            self._splash(0, MIDDLE * 0.3, 1.0, 4)
            if self.scene:
                self.scene.ripple(0, 0, 0.55, self.cat.t)
        self._wake()

    def _splash(self, x: float, z: float, power: float, words: int):
        """Spray, and the Markdown it was made of."""
        for i in range(8 + words):
            word, a = i >= 8, random.uniform(0, math.tau)
            s = random.uniform(0.8, 1.9) * power
            self._bits.append([x + math.cos(a) * 0.8, 0.1, z + math.sin(a) * 0.8, math.cos(a) * s, random.uniform(3.2, 5.0 if word else 4.2) * power, math.sin(a) * s,
                               0.0, random.uniform(0.9, 1.3), random.uniform(0.42, 0.6) if word else random.uniform(0.14, 0.26),
                               1 + random.randrange(len(GLYPHS)) if word else 0, random.uniform(-0.4, 0.4), random.uniform(-2, 2) if word else 0.0, 9.0])

    def _threads(self):
        """Hand the lines to the scene: a line is a link, dots are a name only mentioned."""
        if not self.scene or not self.graph:
            return
        g, spots, rows = self.graph, self.lay.spots, []
        at = {k: i for i, k in enumerate(self._order)}
        few = len(spots) < 40
        for kind, dotted in ((g.links, 0.0), (g.mentions, 1.0)):
            for a, row in kind.items():
                if a not in spots:
                    continue
                for b in row:
                    both = not dotted and a in g.links.get(b, ())
                    if b not in spots or (both and a > b):
                        continue
                    sa, sb = spots[a], spots[b]
                    fa, fb = self._from.get(a, sa), self._from.get(b, sb)
                    # the thread a note was reached by leads; the others stay in the background
                    leads = few or (abs(sa.ring - sb.ring) == 1 and min(sa.ring, sb.ring) < 2)
                    rows.append(((fa.x, fa.z), (sa.x, sa.z), (fb.x, fb.z), (sb.x, sb.z), at[a], at[b], (0.50 if leads else 0.22) + 0.12 * dotted, dotted, 0.0 if both else 1.0,
                                 1.0 if a in self._from and b in self._from and min(fa.alpha, fb.alpha) > 0.5 and fa.y + fb.y < 1 else 0.0))
        self.scene.set_threads(self, rows)

    def set_query(self, text: str):
        self.query = text.strip().casefold()
        self._wake()

    def matches(self) -> list[str]:
        """Notes whose name has the words you typed, best first."""
        if not self.graph or not self.query:
            return []
        q = self.query
        hits = [n for n in self.graph.notes.values() if q in n.name.casefold() or q in n.title.casefold()]
        hits.sort(key=lambda n: (not n.name.casefold().startswith(q), q not in n.name.casefold(), -self.graph.degree(n.key), n.name.casefold()))
        return [n.key for n in hits]

    # ---- time ----
    def _busy(self) -> bool:
        """Something you started is still moving."""
        c, (yaw, pitch, zoom) = self.cam, self._goal
        return self._t < 1 or self._turning or bool(self._bits) or abs(c.yaw - yaw) + abs(c.pitch - pitch) + abs(c.zoom - zoom) > 0.002

    def _wake(self):
        self.update()
        if not self.isVisible() or not self.graph:
            return
        if motion.REDUCED["on"]:
            self.cam.yaw, self.cam.pitch, self.cam.zoom = self._goal
            self.cam.update()
            self._bits.clear()
            return
        if not self.timer.isActive():
            self._now = time.monotonic()
        self.timer.start(max(16, int(self._cost * 1.4)))

    def _tick(self):
        now = time.monotonic()
        dt, self._now = min(0.05, now - self._now), now
        busy = self._busy()
        # The cat and the rain go on living while you look, and rest when you
        # look elsewhere, or when there is no graphics card to draw them.
        alive = self.scene is not None and not self.scene.slow and self.window().isActiveWindow() and not motion.REDUCED["on"]
        if not self.isVisible() or not (busy or alive):
            self.timer.stop()
            return
        self.timer.setInterval(max(16 if busy else 40, int(self._cost * 1.4)))
        c, k = self.cam, 1 - math.exp(-dt * 9)
        c.yaw += (self._goal[0] - c.yaw) * k
        c.pitch += (self._goal[1] - c.pitch) * k
        c.zoom += (self._goal[2] - c.zoom) * k
        c.update()
        if self.cat.step(dt, c.yaw) and self._t >= 1 and self.scene:
            self.scene.ripple(0, 0, 0.12, self.cat.t)
        if self.cat.sleepy > 0.85 and self.cat.t > self._zzz:
            self._zzz = self.cat.t + 1.5
            r = c.right
            self._bits.append([r[0] * 1.0, MIDDLE * 0.72, r[2] * 1.0, r[0] * 0.14, 0.42, r[2] * 0.14, 0.0, 2.6, 0.34, 1 + len(GLYPHS), 0.1, 0.12, -0.03])
        for b in self._bits[:]:
            b[6] += dt
            b[4] -= b[12] * dt
            for i in (0, 1, 2):
                b[i] += b[i + 3] * dt
            b[10] += b[11] * dt
            if b[6] > b[7] or (b[4] < 0 and b[1] < 0):
                self._bits.remove(b)
        self.update()

    # ---- input ----
    def showEvent(self, e):
        super().showEvent(e)
        if not self._opened:
            self._opened = True
            self.scene = Scene.open()
        self._threads()
        self._wake()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.graph and self.center:
            self._frame_camera()
            self.update()

    def set_animations(self):
        if not motion.REDUCED["on"]:
            self._wake()

    def _at(self, pos: QPointF) -> str:
        best, reach = "", 1e9
        for k, (x, y, size) in self._at_px.items():
            d = math.hypot(pos.x() - x, (pos.y() - (y - size * 0.42)) * 0.8)
            if d < max(14.0, size * 0.5) and d < reach:
                best, reach = k, d
        return best

    def _set_hover(self, key: str):
        if key != self.hover:
            self.hover = key
            self._cursor()
            self._wake()

    def _cursor(self):
        S = Qt.CursorShape
        self.setCursor(S.ClosedHandCursor if self._turning else S.PointingHandCursor if self.hover else S.OpenHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._press is not None and not self._turning and (pos - self._press).manhattanLength() > 6:
            self._turning = True
            self._cursor()
            self.touched.emit("turn")
        if self._turning:
            d = pos - self._last
            self._goal[0] -= d.x() * 0.0065
            self._goal[1] = min(Camera.PITCH[1], max(Camera.PITCH[0], self._goal[1] + d.y() * 0.005))
            self._wake()
        else:
            self._set_hover(self._at(pos))
            mid = self._at_px.get(self.center)
            if mid:
                self.cat.look = (max(-1.0, min(1.0, (pos.x() - mid[0]) / 260)), max(-1.0, min(1.0, (pos.y() - mid[1] + mid[2] * 0.5) / 220)))
                self.cat.idle = 0.0
                self.cat.wake()
                if self.hover == self.center:
                    self.cat.pet((pos - self._last).manhattanLength())
        self._last = pos

    def leaveEvent(self, e):
        self._set_hover("")
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self.setFocus()
        self._last = e.position()
        if e.button() == Qt.MouseButton.BackButton:
            self.go_back()
        elif e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        turned, self._press, self._turning = self._turning, None, False
        key = "" if turned else self._at(e.position())
        self._cursor()
        if key == self.center and key:
            self.open_note.emit(key)
        elif key:
            self.touched.emit("click")
            self.go_to(key)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self._at(e.position()):
            self.reset_view()

    def reset_view(self):
        self._goal = [0.0, math.radians(34), 1.0]
        self.cam.yaw = math.remainder(self.cam.yaw, math.tau)  # the short way round
        self._wake()

    def zoom_by(self, factor: float):
        self._goal[2] = min(3.4, max(0.55, self._goal[2] * factor))
        self.touched.emit("zoom")
        self._wake()

    def wheelEvent(self, e):
        d = e.pixelDelta().y() * 1.6 or e.angleDelta().y()
        self.zoom_by(math.exp(d * 0.0014))
        e.accept()

    def event(self, e):
        if e.type() == QEvent.Type.NativeGesture and e.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            self.zoom_by(1 + e.value())
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        key = e.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.hover and self.hover != self.center:
                self.touched.emit("click")
                self.go_to(self.hover)
            elif self.center:
                self.open_note.emit(self.center)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._walk(1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1)
        elif key == Qt.Key.Key_Backspace:
            self.go_back()
        elif e.text() in ("+", "=", "-", "0"):
            self.reset_view() if e.text() == "0" else self.zoom_by(0.8 if e.text() == "-" else 1.25)
        elif e.text() and e.text().isprintable() and not e.text().isspace():
            self.typed.emit(e.text())  # just start typing to search
        else:
            super().keyPressEvent(e)

    def _walk(self, step: int):
        """Arrow keys go round the first ring, clockwise on screen."""
        turn = self.cam.yaw
        ring = sorted((k for k, s in self.lay.spots.items() if s.ring == 1),
                      key=lambda k: (math.atan2(self.lay.spots[k].z, self.lay.spots[k].x) + turn) % math.tau) or list(self.lay.falling)
        if not ring:
            return
        i = ring.index(self.hover) + step if self.hover in ring else 0
        self._set_hover(ring[i % len(ring)])

    # ---- painting ----
    def _tone(self, t: float, alpha: float = 1.0) -> QColor:
        c = mix(self.theme.bg, self.theme.fg, t)
        c.setAlphaF(clamp01(alpha))
        return c

    def paintEvent(self, _e):
        if not self.graph or self.center not in self.lay.spots:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g, spots = self.graph, self._world()
        found = set(self.matches()) if self.query else None
        lit = {self.hover, *g.touching(self.hover)} if self.hover else None

        def strength(k: str) -> float:
            if found is not None:
                return 1.0 if k in found else 0.25
            return 1.0 if lit is None or k in lit else 0.45

        px = {}
        for k, s in spots.items():
            x, y, unit = self.cam.project(s.x, s.y, s.z)
            px[k] = (x, y, s.size * unit)
        self._at_px = px
        if not (self.scene and self._paint_deep(p, spots, strength, found)):
            self._paint_flat(p, spots, px, strength, found)
        self._paint_names(p, spots, px, strength, found)

    def _paint_deep(self, p: QPainter, spots, strength, found) -> bool:
        began = time.perf_counter()
        if not self.scene.owns(self):
            self._threads()
        f, g = Frame(), self.graph
        f.t, f.cat, f.span, f.rings = self.cat.t, self.cat, self.lay.span, self.lay.rings
        f.mix, f.grow = 1 - (1 - self._t) ** 3, (1 - (1 - self._t) ** 3 if self._leap else 1.0)
        f.dim_threads = 0.4 if self.hover or found is not None else 1.0
        for k, s in spots.items():
            hollow, hot = g.notes[k].path is None, 1.0 if k == self.hover or (found and k in found) else 0.0
            if k == self.center:
                f.middle = Bead(s.x, s.y, s.z, s.size, 0.0, hot, hollow, s.alpha)
                continue
            far = 0.0 if s.ring == 1 else 0.10 if s.ring == 2 else 0.26 if s.ring > 0 else 0.34
            dim = 0.0 if hot else 1 - strength(k) * (1 - far * (0.3 if hollow else 1))
            f.beads.append(Bead(s.x, s.y, s.z, s.size, dim, hot, hollow, s.alpha))
        if self.hover in self.lay.spots:
            f.hot, f.hot_ring = self._order.index(self.hover), spots[self.hover].ring
        for x, y, z, _vx, _vy, _vz, age, life, size, cell, rot, _spin, g_ in self._bits:
            u = age / life
            f.sprites.append((x, y, z, size, cell, rot, math.sin(math.pi * u) if g_ < 0 else min(1.0, (1 - u) * 2.4)))
        scale = self.devicePixelRatioF() * self._scale
        img = self.scene.render(round(self.width() * scale), round(self.height() * scale), self.cam, f, self.theme, scale)
        if img is None or img.isNull():
            self.scene = None  # the driver gave up: draw flat from here on
            return False
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self._scale != 1.0)
        p.drawImage(QRectF(self.rect()), img)
        # Slow machine? Draw fewer pixels before drawing fewer pictures.
        self._cost += ((time.perf_counter() - began) * 1000 - self._cost) * 0.12
        if self._cost > 24 and self._scale > 0.6:
            self._scale, self._cost = self._scale - 0.1, 14.0
        return True

    # ---- the same picture, flat ----
    def _curve(self, a: Spot, b: Spot) -> QPainterPath:
        """Water finds the way around: a thread between two notes leans toward
        the middle, unless it already runs straight out from it."""
        pull = 0.0 if min(a.x * a.x + a.z * a.z, b.x * b.x + b.z * b.z) < 0.02 else 0.34
        cx, cz = (a.x + b.x) / 2 * (1 - pull), (a.z + b.z) / 2 * (1 - pull)
        path = QPainterPath()
        for i in range(17):
            t = i / 16
            u = 1 - t
            x, y, _ = self.cam.project(u * u * a.x + 2 * u * t * cx + t * t * b.x, 0, u * u * a.z + 2 * u * t * cz + t * t * b.z)
            path.lineTo(x, y) if i else path.moveTo(x, y)
        return path

    def _rain(self) -> QPixmap:
        """Thin, still rain above the water. Drawn once."""
        dpr, h = self.devicePixelRatioF(), max(1, round(self.cam.h / 2 + self.cam.oy))
        key = (self.width(), h, self.theme.name, dpr)
        if key != self._still_key or self._still_rain is None:
            pm = QPixmap(max(1, round(self.width() * dpr)), round(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            rnd = random.Random(7)
            for _ in range(self.width() // 12):
                x, y, n = rnd.uniform(0, self.width()), rnd.uniform(-20, h - 34), rnd.uniform(14, 34)
                p.setPen(QPen(self._tone(1.0, rnd.uniform(0.05, 0.15) * clamp01(1 - y / h)), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x, y), QPointF(x - n * 0.12, y + n))
            p.end()
            self._still_rain, self._still_key = pm, key
        return self._still_rain

    def _paint_flat(self, p: QPainter, spots, px, strength, found):
        g = self.graph
        p.drawPixmap(0, 0, self._rain())
        grow = 0.55 + 0.45 * self._t if self._leap else 1.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        hot_ring = spots[self.hover].ring if self.hover in spots else 0
        for i, r in enumerate(self.lay.rings or [3.0], 1):
            pts = [self.cam.project(r * grow * math.cos(a * math.tau / 72), 0, r * grow * math.sin(a * math.tau / 72)) for a in range(72)]
            p.setPen(QPen(self._tone(0.62 if i == hot_ring else 0.22 - 0.025 * i), 1.2))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y, _ in pts]))
        few = len(spots) < 40
        for kind, dotted in ((g.links, False), (g.mentions, True)):
            for a, row in kind.items():
                if a not in self.lay.spots:
                    continue
                for b in row:
                    if b not in self.lay.spots or (not dotted and a in g.links.get(b, ()) and a > b):
                        continue
                    hot = bool(self.hover) and self.hover in (a, b)
                    leads = few or (abs(spots[a].ring - spots[b].ring) == 1 and min(spots[a].ring, spots[b].ring) < 2)
                    s = min(strength(a), strength(b)) * min(spots[a].alpha, spots[b].alpha)
                    ink = self._tone(0.95 if hot else 0.42 if leads else 0.2, 1.0 if hot else s)
                    pen = QPen(ink, 2.0 if dotted or hot else 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                    if dotted:
                        pen.setDashPattern([0.1, 2.9])
                    p.strokePath(self._curve(spots[a], spots[b]), pen)
        for k in sorted(spots, key=lambda k: (spots[k].ring >= 0, px[k][1])):  # far shore first
            self._flat_drop(p, k, spots[k], px[k], strength(k) * spots[k].alpha, found is not None and k in found)

    def _flat_drop(self, p: QPainter, key: str, s: Spot, at, alpha: float, found: bool):
        t, n, (x, y, size) = self.theme, self.graph.notes[key], at
        is_mid, hot = key == self.center, key == self.hover
        alpha = max(0.6, alpha) if is_mid else alpha
        size *= 1.12 if hot and not is_mid else 1.0
        flat = max(0.2, math.sin(self.cam.pitch)) * 0.62
        if s.ring >= 0:  # the small ripple it stands in
            p.setBrush(Qt.BrushStyle.NoBrush)
            for f, tone in ((0.42, 0.42), (0.66, 0.2)):
                p.setPen(QPen(self._tone(tone, alpha), 1.1))
                p.drawEllipse(QPointF(x, y), size * f, size * f * flat)
        place = QTransform().translate(x, y).scale(size, size)
        shape = place.map(cat_drop() if is_mid and n.path else drop())
        p.fillPath(place.map(drop()), t.bg)  # threads end behind a drop: they never show through it, or through the cat
        if n.path is None:
            pen = QPen(self._tone(1.0 if hot or is_mid else 0.72, alpha), 1.5)
            pen.setDashPattern([2.6, 2.0])
            p.strokePath(shape, pen)
            return
        far = 1.0 if is_mid or hot or found else 0.92 if s.ring == 1 else 0.74 if s.ring >= 0 else 0.6
        p.fillPath(shape, self._tone(far, alpha))

    # ---- names ----
    def _paint_names(self, p: QPainter, spots, px, strength, found):
        c = self.cam
        key = (id(self.lay), self._t, c.yaw, c.pitch, c.zoom, self.width(), self.height(), self.theme.name, self.hover, self.query,
               self.devicePixelRatioF(), len(self.keep_clear), self.captions)
        if key != self._names_key or self._names is None:  # the names only move when the picture does
            dpr = self.devicePixelRatioF()
            if self._names is None or self._names.size() != self.size() * dpr:
                self._names = QPixmap(self.size() * dpr)
                self._names.setDevicePixelRatio(dpr)
            self._names.fill(Qt.GlobalColor.transparent)
            q = QPainter(self._names)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._draw_names(q, spots, px, strength, found)
            q.end()
            self._names_key = key
        p.drawPixmap(0, 0, self._names)

    def _fit(self, name: str, font: QFont, wide: int) -> tuple[str, float]:
        key = (name, wide + font.weight())
        if key not in self._widths:
            fm = QFontMetricsF(font)
            text = fm.elidedText(name, Qt.TextElideMode.ElideRight, wide)
            self._widths[key] = (text, fm.horizontalAdvance(text))
        return self._widths[key]

    def _draw_names(self, p: QPainter, spots, px, strength, found):
        """Nearest first. A name that would sit on another waits for the pointer."""
        g, t = self.graph, self.theme
        cx, cy, cs = px[self.center]
        taken = Taken()
        for r in (QRectF(cx - cs * 0.38, cy - cs, cs * 0.76, cs * 1.06), *self.keep_clear):
            taken.add(r)
        for k, (x, y, s) in px.items():  # a name never covers another note
            if k != self.center and -40 < x < self.width() + 40:
                taken.add(QRectF(x - s * 0.3, y - s * 0.85, s * 0.6, s * 0.8))
        touching = set(g.touching(self.hover)) if self.hover else set()
        busy = sum(1 for s in spots.values() if s.ring > 0) / max(1.0, self.cam.zoom ** 2) > 60
        pouring = len(self.lay.falling) > 14
        was, self._shown = self._shown, set()

        def rank(k):
            s = spots[k]
            return (k != self.center, k != self.hover, not (found and k in found), k not in touching, s.ring if s.ring >= 0 else 9, k not in was, -g.degree(k), k)

        if self.captions:
            self._draw_captions(p, taken)
        for k in sorted(spots, key=rank):
            s, (x, y, size) = spots[k], px[k]
            is_mid, hot = k == self.center, k == self.hover
            asked = is_mid or hot or k in touching or (found is not None and k in found)
            if not asked and ((busy and s.ring > 2) or (pouring and s.ring < 0)):
                continue  # in a big notebook, far names wait until you point at them
            if not -40 < x < self.width() + 40 or not 0 < y < self.height() + size:
                continue
            font = self.f_mid if is_mid else self.f_near if s.ring == 1 or hot else self.f_far
            text, w = self._fit(g.notes[k].name, font, 280 if is_mid or hot else 150 if s.ring == 1 else 116)
            fm = QFontMetricsF(font)
            h = fm.height()
            under = y + (10 if is_mid else max(5, size * 0.16))
            side, level = size * 0.42 + 7, y - size * 0.45 - h / 2
            for lx, ly in ((x - w / 2, under), (x + side, level), (x - side - w, level), (x - w / 2, y - size - h - 4)):
                r = QRectF(min(max(6.0, lx), self.width() - w - 6) if asked or ly == under else lx, ly, w, h)
                pad = r.adjusted(-5, -1, 5, 1)
                fits = pad.left() >= 0 and pad.right() <= self.width() and pad.bottom() <= self.height() and taken.free(pad)
                if is_mid or hot or fits:
                    break
            else:
                continue
            taken.add(pad)
            self._shown.add(k)
            a = strength(k) * s.alpha
            p.setFont(font)
            if hot and not is_mid:
                taken.add(self._card(p, k, text, r, s.ring))
                continue
            if found and k in found:  # found the way ==highlight== is: in honey
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(t.mark)
                p.drawRoundedRect(pad, 4, 4)
            elif is_mid or s.ring == 1:  # lift the name off the threads that pass under it
                back = QColor(t.bg)
                back.setAlphaF(0.72 * s.alpha)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(back)
                p.drawRoundedRect(pad, 6, 6)
            p.setPen(self._tone(1.0 if asked else 0.9 if s.ring == 1 else 0.68, a))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _card(self, p: QPainter, key: str, text: str, r: QRectF, ring: int) -> QRectF:
        """The note under the pointer: its name, and how it is tied to the middle."""
        t, tie = self.theme, relation(self.graph, self.center, key, ring)
        fm = QFontMetricsF(self.f_far)
        w = max(r.width(), fm.horizontalAdvance(tie)) + 26
        box = QRectF(r.center().x() - w / 2, r.top() - 5, w, r.height() + fm.height() + 15)
        mx, my, ms = self._at_px[self.center]  # step aside rather than sit on the cat
        if box.intersects(QRectF(mx - ms * 0.36, my - ms * 0.7, ms * 0.72, ms * 0.7)):
            box.moveLeft(mx + ms * 0.4 if box.center().x() > mx else mx - ms * 0.4 - w)
        box.moveLeft(min(max(6.0, box.left()), self.width() - w - 6))
        box.moveTop(min(box.top(), self.height() - box.height() - 6))
        p.setPen(QPen(t.line, 1))
        p.setBrush(t.raised)
        p.drawRoundedRect(box, 11, 11)
        p.setPen(t.fg)
        p.drawText(QRectF(box.left(), box.top() + 6, w, r.height()), Qt.AlignmentFlag.AlignCenter, text)
        p.setFont(self.f_far)
        p.setPen(t.soft)
        p.drawText(QRectF(box.left(), box.top() + 7 + r.height(), w, fm.height()), Qt.AlignmentFlag.AlignCenter, tie)
        return box

    def _draw_captions(self, p: QPainter, taken: Taken):
        """For the guide: say what the rings and the rain are, right where they are."""
        p.setFont(self.f_far)
        fm = QFontMetricsF(self.f_far)
        busy = [(x, y - s * 0.4) for x, y, s in self._at_px.values()]
        for i, r in enumerate(self.lay.rings, 1):
            text, at = f"{i} link{'s' if i > 1 else ''} away", []
            for n in range(-7, 8):  # along the near side, wherever there is most room
                a = n * 0.17 + self.cam.yaw
                x, y, _ = self.cam.project(r * math.sin(a), 0, r * math.cos(a))
                room = min(math.hypot((x - dx) * 0.6, y - dy) for dx, dy in busy)
                at.append((min(room, 60) - abs(n), x, y))
            _, x, y = max(at)
            w = fm.horizontalAdvance(text) + 18
            box = QRectF(x - w / 2, y - fm.height() / 2 - 3, w, fm.height() + 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.theme.fg)
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            p.setPen(self.theme.bg)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            taken.add(box)
            busy.append((x, y))


# --------------------------------------------------------------------------- #
# The page beside the water: what links here, and what this note links to
# --------------------------------------------------------------------------- #
class Shore(QWidget):
    followed = Signal(str)
    write = Signal()
    link_all = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = DARK
        self.setFixedWidth(288)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 14, 20)
        lay.setSpacing(0)
        self.title = QLabel("")
        self.title.setFont(make_font(READ_FONTS, 17, QFont.Weight.DemiBold))
        self.title.setWordWrap(True)
        self.meta = QLabel("")
        self.meta.setObjectName("stat")
        self.meta.setWordWrap(True)
        self.list = QTextBrowser()
        self.list.setOpenLinks(False)
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.document().setDocumentMargin(0)
        self.list.anchorClicked.connect(lambda u: self.followed.emit(unquote(bytes(u.toEncoded()).decode().partition(":")[2])))
        self.b_open = QPushButton("Open note")
        self.b_open.setObjectName("primary")
        self.b_link = QPushButton("")
        self.b_link.setObjectName("ghost")
        self.b_open.clicked.connect(lambda _=False: self.write.emit())
        self.b_link.clicked.connect(lambda _=False: self.link_all.emit())
        for b in (self.b_open, self.b_link):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(self.title)
        lay.addSpacing(6)
        lay.addWidget(self.meta)
        lay.addSpacing(18)
        lay.addWidget(self.list, 1)
        lay.addSpacing(12)
        buttons = QVBoxLayout()
        buttons.setContentsMargins(0, 0, 10, 0)
        buttons.setSpacing(8)
        buttons.addWidget(self.b_link)
        buttons.addWidget(self.b_open)
        lay.addLayout(buttons)

    def show_note(self, g: Graph, key: str, is_open: bool):
        t, n = self.theme, g.notes[key]
        back, out = g.back.get(key, {}), g.links.get(key, {})
        says, said = g.mentions.get(key, {}), g.mentioned.get(key, {})
        self.title.setText(htmllib.escape(shorten(n.name, 90)))
        self.meta.setText("Not written yet" if n.path is None else shorten(n.excerpt, 90))
        self.meta.setVisible(bool(self.meta.text()))

        def rows(title: str, keys, lines: dict[str, str] | None = None) -> str:
            if not keys:
                return ""
            h = f"<p style='color:{t.muted.name()}; font-size:8.5pt; font-weight:600; margin:0 0 7px 0'>{title}</p>"
            for k in sorted(keys, key=lambda k: g.notes[k].name.casefold()):
                line = shorten(plain(lines[k]), 64) if lines else ""
                h += (f"<p style='margin:0 0 {2 if line else 9}px 0'><a href='drop:{quote(k)}' style='color:{t.fg.name()}; text-decoration:none; font-weight:600'>"
                      f"{htmllib.escape(g.notes[k].name)}</a></p>")
                if line:
                    h += f"<p style='color:{t.soft.name()}; font-size:9pt; margin:0 0 11px 0'>{htmllib.escape(line)}</p>"
            return h + "<p style='margin:0 0 6px 0; font-size:4pt'>&nbsp;</p>"

        # the sentence is worth showing where another note does the linking; your own you know
        body = rows("Links here", back, back) + rows("This note links to", out) + rows("Mentioned, not linked", says.keys() | said.keys())
        if not body:
            body = f"<p style='color:{t.soft.name()}; line-height:145%'>No connections yet. Type <b>[[</b> while you write and pick a note.</p>"
        self.list.setHtml(f"<body style='font-family:{css_families(UI_FONTS)}; font-size:10pt; color:{t.fg.name()}'>{body}</body>")
        self.b_open.setText(open_label(g, key, is_open))
        self.b_link.setVisible(is_open and bool(says))
        self.b_link.setText(f"Link {len(says)} mention{'' if len(says) == 1 else 's'}")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(self.theme.line)
        p.drawLine(0, 0, 0, self.height())


def open_label(g: Graph, key: str, is_open: bool) -> str:
    return "Write this note" if g.notes[key].path is None else "Back to writing" if is_open else "Open note"


# --------------------------------------------------------------------------- #
# The whole view
# --------------------------------------------------------------------------- #
class NexusView(QWidget):
    open_note = Signal(str)
    link_all = Signal()
    choose_folder = Signal()
    help_wanted = Signal()
    hint_done = Signal()

    HINTS = (("click", "Click a drop to bring it to the middle"), ("turn", "Drag the water to turn it"), ("zoom", "Scroll to come closer"))

    def __init__(self, parent):
        super().__init__(parent)
        self.theme = DARK
        self.radius = 0.0
        self.graph: Graph | None = None
        self.home = ""      # the note open in the editor
        self.hints = [k for k, _ in self.HINTS]  # what has not been tried yet
        self.water = Water(self)
        self.shore = Shore(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.water, 1)
        lay.addWidget(self.shore)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Find a note")
        self.search.setAccessibleName("Find a note")

        def quiet(text: str, tip: str, clicked) -> QPushButton:
            b = QPushButton(text, self)
            b.setObjectName("quiet")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False: clicked())
            return b

        self.b_back = quiet("", "Back to the note before  (Backspace)", self._back)
        self.b_help = quiet("?", "How the Nexus works", self.help_wanted.emit)
        self.b_help.setAccessibleName("How the Nexus works")
        self.b_folder = quiet("", "Choose the folder your notes live in", self.choose_folder.emit)
        self.hint = QLabel("", self)
        self.hint.setObjectName("stat")
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.empty = QLabel("", self)
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setFont(make_font(READ_FONTS, 13))
        # the one button that matters: under the empty message, and over the water when there is no room beside it
        self.b_empty = QPushButton("Choose a folder", self)
        self.b_float = QPushButton("Open note", self)
        for b in (self.b_empty, self.b_float):
            b.setObjectName("primary")
            b.setCursor(Qt.CursorShape.PointingHandCursor)

        self.search.textChanged.connect(self.water.set_query)
        self.search.returnPressed.connect(self._pick)
        self.water.typed.connect(self._type)
        self.water.touched.connect(self._tried)
        self.water.centered.connect(lambda _k: self._describe())
        self.water.open_note.connect(self.open_note)
        self.shore.followed.connect(self.water.go_to)
        self.shore.write.connect(self._open_middle)
        self.shore.link_all.connect(self.link_all)
        self.b_float.clicked.connect(lambda _=False: self._open_middle())
        self.b_empty.clicked.connect(lambda _=False: self.choose_folder.emit())
        self.hide()

    # ---- content ----
    def set_theme(self, t: Theme):
        self.theme = self.water.theme = self.shore.theme = t
        self._describe()
        self.update()

    def set_graph(self, g: Graph | None, home: str, arrive: bool = False):
        """`home` is the open note. The Nexus keeps the note you wandered to,
        unless it has gone or you have just come in."""
        self.graph, self.home = g, home
        if g and g.notes:
            keep = self.water.center
            busiest = max(g.notes, key=lambda k: (g.notes[k].path is not None, g.degree(k)))
            center = keep if keep in g.notes and not arrive else home if home in g.notes else busiest
            if arrive:
                self.water.trail.clear()
            self.water.center = center
            self._describe()  # first, so the water knows how much room it has
            self.layout().activate()
            self.water.show_graph(g, center, arrive)
        self._describe()

    def wait(self, text: str, button: bool = False):
        """Nothing to show yet: say why, and what to do about it."""
        self.graph = None
        self.water.graph = None
        self.empty.setText(text)
        self.b_empty.setVisible(button)
        self._describe()
        self.water.update()

    def _describe(self):
        g, key = self.graph, self.water.center
        has = bool(g and key in g.notes)
        wide = self.width() >= 820
        self.shore.setVisible(has and wide)
        self.b_float.setVisible(has and not wide)
        for w in (self.search, self.b_folder, self.b_help):
            w.setVisible(has)
        self.empty.setVisible(not has)
        self.b_back.setVisible(has and bool(self.water.trail))
        if has:
            self.b_empty.hide()
            self.shore.show_note(g, key, key == self.home)
            self.b_float.setText(open_label(g, key, key == self.home))
            n = len(g.written())
            self.b_folder.setText(f"{g.root.name or g.root}, {n:,}{'+' if g.clipped else ''} note{'' if n == 1 else 's'}")
            if self.water.trail:
                self.b_back.setText(f"\u2039  {shorten(g.notes[self.water.trail[-1]].name, 26)}")
        self.hint.setVisible(has and bool(self.hints))
        self.hint.setText(next((text for k, text in self.HINTS if k in self.hints), ""))
        self._place()

    def _tried(self, what: str):
        """Each hint leaves once you have done what it says, for good."""
        if what in self.hints:
            self.hints.remove(what)
            self._describe()
            if not self.hints:
                self.hint_done.emit()

    def _back(self):
        self.water.go_back()
        self.water.setFocus()

    def _open_middle(self):
        self.open_note.emit(self.water.center)

    def _pick(self):
        hits = self.water.matches()
        if hits:
            self.search.clear()
            if hits[0] == self.water.center:
                self.open_note.emit(hits[0])
            else:
                self.water.go_to(hits[0])
                self.water.setFocus()

    def _type(self, ch: str):
        self.search.setFocus()
        self.search.setText(self.search.text() + ch)

    def escape(self) -> bool:
        """Esc clears a search first. True once there is nothing left to undo."""
        if self.search.text():
            self.search.clear()
            self.water.setFocus()
            return False
        return True

    # ---- geometry ----
    def _place(self):
        w = self.width() - (self.shore.width() if not self.shore.isHidden() else 0)
        self.search.setGeometry(18, 14, min(210, max(120, w // 3)), 36)
        for b in (self.b_back, self.b_help, self.b_folder, self.b_float, self.hint):
            b.adjustSize()
        self.b_back.move(self.search.geometry().right() + 8, 15)
        self.b_help.move(w - self.b_help.width() - 14, 15)
        self.b_folder.move(8, self.height() - self.b_folder.height() - 7)
        self.hint.move((w - self.hint.width()) // 2, self.height() - self.hint.height() - 14 - (44 if not self.b_float.isHidden() else 0))
        if self.hint.x() < self.b_folder.geometry().right() + 10 and self.b_float.isHidden():
            self.hint.hide()
        self.b_float.move((w - self.b_float.width()) // 2, self.height() - self.b_float.height() - 12)
        ew = min(420, self.width() - 60)
        eh = self.empty.heightForWidth(ew)
        over = (self.search, self.b_back, self.b_help, self.b_folder, self.b_float, self.hint)
        self.water.keep_clear = [QRectF(x.geometry()).adjusted(-4, -2, 4, 2) for x in over if not x.isHidden()]
        self.water.foot = 30.0 if self.b_float.isHidden() else 58.0
        self.empty.setGeometry((self.width() - ew) // 2, self.height() // 2 - eh - 6, ew, eh)
        self.b_empty.adjustSize()
        self.b_empty.move((self.width() - self.b_empty.width()) // 2, self.height() // 2 + 18)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._describe()

    def paintEvent(self, _e):
        p = QPainter(self)
        if self.radius:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillPath(rounded_path(QRectF(self.rect()), self.radius, top=False), self.theme.bg)
        else:
            p.fillRect(self.rect(), self.theme.bg)
