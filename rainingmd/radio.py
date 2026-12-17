"""Rain radio: music to write to, one press away in the dock.

Two stations. Lofi picks a long lofi mix from a YouTube search; VGM picks a
random video from the sloppyboy radio channel. Picking runs on a background
thread with yt-dlp, the sound plays inside the app through QtMultimedia, and
neither is imported until the first press, so start-up never pays for music.

Whenever in-app playback isn't possible (no yt-dlp, no audio backend, or
YouTube refuses the stream), the track that was picked opens on YouTube
instead, so a press always ends in music.

This is the only part of Raining Md that goes online, and only after a press.
"""
from __future__ import annotations

import json
import math
import os
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from ._qt import *  # noqa: F401,F403  (shared Qt names)
from .theme import *  # noqa: F401,F403
from . import motion
from .chrome import DockBar, IconButton, RoundMenu


@dataclass(frozen=True)
class Station:
    key: str
    name: str            # short, for toasts: "Lofi"
    title: str           # for menus and the player card: "Lofi radio"
    blurb: str
    sources: tuple       # yt-dlp URLs or searches; one is picked per track
    min_seconds: int     # skip anything shorter (lofi: long mixes only)
    page: str            # where to go when nothing can be picked here


STATIONS = {
    "lofi": Station(
        "lofi", "Lofi", "Lofi radio", "Long lofi mixes from YouTube",
        tuple(f"ytsearch40:{q}" for q in ("lofi hip hop mix", "lofi beats to study mix", "rainy day lofi mix", "lofi jazz hop mix", "chill lofi beats mix")),
        20 * 60, "https://www.youtube.com/results?search_query=lofi+hip+hop+mix",
    ),
    "vgm": Station(
        "vgm", "VGM", "Video game music", "Mixes from sloppyboy radio",
        ("https://www.youtube.com/@sloppyboyradio/videos",),
        0, "https://www.youtube.com/@sloppyboyradio/videos",
    ),
}


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    channel: str = ""
    duration: int = 0

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"


# --------------------------------------------------------------------------- #
# Picking (plain functions, so they are easy to test without a network)
# --------------------------------------------------------------------------- #
def candidates(info: dict) -> list[dict]:
    """Playable videos from a flat yt-dlp listing (a search or a channel tab)."""
    owner = info.get("channel") or info.get("uploader") or ""
    out = []
    for e in info.get("entries") or ():
        vid = (e or {}).get("id") or ""
        if len(vid) != 11 or e.get("live_status") in ("is_live", "is_upcoming", "post_live"):
            continue  # not a single video, or a live stream (no audio-only stream to play)
        out.append({
            "id": vid, "title": e.get("title") or "Untitled",
            "channel": e.get("channel") or e.get("uploader") or owner, "duration": int(e.get("duration") or 0),
        })
    return out


def pick(entries: list[dict], recent, min_seconds: int = 0, rng=random) -> Track | None:
    """A random track, long enough for the station and not one of the last few played.
    An unknown length (usually a live stream) doesn't count as long enough."""
    long_enough = [e for e in entries if e["duration"] >= min_seconds]
    pool = [e for e in long_enough if e["id"] not in recent] or long_enough or entries
    return Track(**rng.choice(pool)) if pool else None


# Opus first: every FFmpeg build decodes it, including the Flatpak runtime's.
AUDIO_FORMAT = "bestaudio[acodec=opus]/bestaudio[ext=m4a]/bestaudio/best"


class _Quiet:
    def debug(self, *_):
        pass

    warning = info = error = debug


class Finder:
    """Lists stations and looks up streams with yt-dlp, on worker threads.
    Listings are kept on disk for six hours, so a press after the first one
    picks instantly and an offline press can still pick from the last list."""

    TTL = 6 * 3600

    def __init__(self, cache_file: Path):
        self.cache_file = cache_file
        self._lock = threading.Lock()
        try:
            self._lists = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._lists = {}

    @staticmethod
    def _ydl(**extra):
        import yt_dlp  # ImportError means: no in-app picking, let YouTube pick

        params = {
            "quiet": True, "no_warnings": True, "noprogress": True, "skip_download": True,
            "socket_timeout": 15, "logger": _Quiet(),
            # YouTube's stream signatures need a JavaScript runtime; use any that is installed
            "js_runtimes": {name: {} for name in ("deno", "node", "bun", "quickjs")},
        }
        params.update(extra)
        return yt_dlp.YoutubeDL(params)

    def listing(self, source: str) -> list[dict]:
        with self._lock:
            hit = self._lists.get(source)
        if hit and time.time() - hit["at"] < self.TTL:
            return hit["entries"]
        try:
            with self._ydl(extract_flat="in_playlist", playlistend=80) as ydl:
                entries = candidates(ydl.extract_info(source, download=False) or {})
        except ImportError:
            raise
        except Exception:
            entries = []
        if not entries:
            return hit["entries"] if hit else []  # offline: the last list is better than nothing
        with self._lock:
            self._lists[source] = {"at": time.time(), "entries": entries}
            self._save()
        return entries

    def stream(self, track: Track) -> str:
        """A direct audio URL for the track, or "" if YouTube won't give one."""
        try:
            with self._ydl(format=AUDIO_FORMAT) as ydl:
                info = ydl.extract_info(track.url, download=False) or {}
        except Exception:
            return ""
        return info.get("url") or ""

    def _save(self):
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._lists), encoding="utf-8")
            os.replace(tmp, self.cache_file)
        except OSError:
            pass


def _linear(v: float) -> float:
    """Sliders feel even when they follow the ear, not the amplitude."""
    try:
        from PySide6.QtMultimedia import QtAudio

        return QtAudio.convertVolume(v, QtAudio.VolumeScale.LogarithmicVolumeScale, QtAudio.VolumeScale.LinearVolumeScale)
    except ImportError:
        return v


# --------------------------------------------------------------------------- #
# The radio: one station at a time, one track at a time
# --------------------------------------------------------------------------- #
class Radio(QObject):
    """States: off, loading, playing, paused. `changed` fires on every change
    of state, station or track; `notice` carries one short line for a toast."""

    changed = Signal()
    notice = Signal(str)
    _found = Signal(int, object, str)  # request number, a Track or an error word, stream URL

    RECENT = 12

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.state = "off"
        self.station: Station | None = None
        self.track: Track | None = None
        self._seq = 0
        self._recent: list[str] = []
        self._finder: Finder | None = None
        self._player = None  # made on the first press; False when QtMultimedia is missing
        self._audio = None
        self._found.connect(self._on_found)

    # ---- what the dock and the menu call ----
    @property
    def volume(self) -> float:
        return min(1.0, max(0.0, self.session.number("radio/volume", 0.6)))

    def set_volume(self, v: float):
        self.session.put("radio/volume", round(v, 2))
        if self._audio is not None:
            self._audio.setVolume(_linear(v))

    def play(self, key: str):
        """Start a station, or pick a new track on the one that is playing."""
        st = STATIONS[key]
        self._seq += 1
        self._halt_audio()
        self.station, self.track, self.state = st, None, "loading"
        self.session.put("radio/station", key)
        self.changed.emit()
        if self._finder is None:
            self._finder = Finder(self.session.dir / "radio.json")
        args = (self._seq, st, tuple(self._recent), self._ensure_player())
        threading.Thread(target=self._find, args=args, daemon=True, name="radio").start()

    def next(self):
        if self.station is not None:
            self.play(self.station.key)

    def toggle(self):
        if self.state == "playing":
            self._player.pause()
        elif self.state == "paused":
            self._player.play()
        elif self.state == "off":
            key = self.session.text("radio/station", "lofi")
            self.play(key if key in STATIONS else "lofi")
        else:
            self.stop()

    def stop(self):
        self._seq += 1  # a pick still on its way is dropped
        self._halt_audio()
        self.track, self.state = None, "off"
        self.changed.emit()

    def open_on_youtube(self):
        """Hand the current track (or the station) to the browser, pausing it here."""
        if self.state == "playing":
            self._player.pause()
        url = self.track.url if self.track else (self.station or STATIONS["lofi"]).page
        QDesktopServices.openUrl(QUrl(url))

    def shutdown(self):
        self._seq += 1
        self._halt_audio()

    # ---- background work ----
    def _find(self, seq: int, st: Station, recent: tuple, in_app: bool):
        """Worker thread: pick a track and, if it can play here, find its stream."""
        try:
            track = pick(self._finder.listing(random.choice(st.sources)), recent, st.min_seconds)
            result = track if track is not None else "offline"
        except ImportError:
            result = "missing"
        except Exception:
            result = "offline"
        url = self._finder.stream(result) if in_app and isinstance(result, Track) else ""
        try:
            self._found.emit(seq, result, url)
        except RuntimeError:  # the app closed meanwhile
            pass

    def _on_found(self, seq: int, result, url: str):
        if seq != self._seq:
            return  # the writer pressed something else meanwhile
        st = self.station
        if result == "missing":  # no yt-dlp: let YouTube pick
            self.state = "off"
            QDesktopServices.openUrl(QUrl(st.page))
            self.notice.emit(f"{st.title} opened on YouTube")
        elif result == "offline":
            self.state = "off"
            self.notice.emit("Couldn\u2019t reach YouTube. Check your connection")
        else:
            self.track = result
            self._recent = ([result.id] + [r for r in self._recent if r != result.id])[: self.RECENT]
            if url and self._player:
                self._player.setSource(QUrl(url))
                self._player.play()
                self.notice.emit(f"{st.name}  \u00b7  {result.title}")
            else:
                self._hand_over(f"Playing on YouTube: {result.title}")
        self.changed.emit()

    def _hand_over(self, message: str):
        """This track can't play here: play it on YouTube and step aside."""
        self.state = "off"
        if self.track is not None:
            QDesktopServices.openUrl(QUrl(self.track.url))
        self.notice.emit(message)

    # ---- the player ----
    def _ensure_player(self) -> bool:
        if self._player is None:
            try:
                from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            except ImportError:
                self._player = False
                return False
            self._audio = QAudioOutput(self)
            self._audio.setVolume(_linear(self.volume))
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio)
            self._player.mediaStatusChanged.connect(self._on_status)
            self._player.playbackStateChanged.connect(self._on_playback)
            self._player.errorOccurred.connect(self._on_error)
        return bool(self._player)

    def _halt_audio(self):
        if self._player:
            self._player.stop()
            self._player.setSource(QUrl())

    # The enums are read from the values themselves, so QtMultimedia stays
    # unimported until the first press.
    def _on_status(self, status):
        S = type(status)
        if status in (S.BufferingMedia, S.BufferedMedia) and self.state == "loading":
            self.state = "playing"  # sound is flowing
            self.changed.emit()
        elif status == S.EndOfMedia and self.state in ("playing", "paused"):
            self.next()  # one mix ends, the next begins

    def _on_playback(self, state):
        S = type(state)
        if self.state in ("playing", "paused") and state in (S.PlayingState, S.PausedState):
            self.state = "playing" if state == S.PlayingState else "paused"
            self.changed.emit()

    def _on_error(self, *_):
        if self.state in ("loading", "playing") and self.track is not None:
            self._halt_audio()
            self._hand_over("Couldn\u2019t stream it here, so it opened on YouTube")
            self.changed.emit()


# --------------------------------------------------------------------------- #
# In the dock: one button per station, and a small player card
# --------------------------------------------------------------------------- #
class StationButton(IconButton):
    """Press to play the station. While it plays the button stays lit with a
    small level meter, and a press opens the player card instead."""

    def __init__(self, radio: Radio, station: Station):
        super().__init__(station.key, "", (36, 34), icon_px=17, radius=None)
        self.radio, self.station = radio, station
        self._phase = 0.0
        self._ticker = QTimer(self, interval=90)
        self._ticker.timeout.connect(self._tick)
        radio.changed.connect(self.refresh)
        self.clicked.connect(lambda _=False: self._press())
        self.refresh()

    def mine(self) -> bool:
        return self.radio.station is self.station and self.radio.state != "off"

    def is_on(self) -> bool:
        return self.mine()

    def refresh(self):
        r, st = self.radio, self.station
        moving = self.mine() and r.state in ("loading", "playing") and not motion.REDUCED["on"]
        self._ticker.start() if moving else self._ticker.stop()
        if not self.mine():
            tip = f"{st.title}: {st.blurb}. Click to play"
        elif r.state == "loading":
            tip = f"{st.title}: finding something to play\u2026"
        else:
            tip = f"{st.title}: {r.track.title if r.track else ''}\nClick for controls"
        self.setToolTip(tip)
        self.update()

    def _press(self):
        if self.mine():
            show_player(self.radio, self)
        else:
            self.radio.play(self.station.key)

    def _tick(self):
        dock = self.parentWidget()
        if isinstance(dock, DockBar) and dock.presence < 1:
            return  # the dock is resting while the writer types: keep still
        self._phase += 0.09
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.mine():
            return
        t = active()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        x0, base = self.width() - 11.5, self.height() - 7.0
        for i in range(3):
            c = QColor(t.fg)
            if self.radio.state == "loading":  # three dots taking turns
                c.setAlphaF(0.35 + 0.65 * max(0.0, math.sin((self._phase - i * 0.33) * math.tau)))
                p.setBrush(c)
                p.drawEllipse(QPointF(x0 + 0.9 + i * 3.2, base - 1), 1.1, 1.1)
            else:  # a quiet level meter, still when paused
                h = 2.0 if self.radio.state == "paused" else 2.0 + 3.5 * (0.5 + 0.5 * math.sin(self._phase * (2.1 + i * 0.7) + i * 1.9))
                p.setBrush(c)
                p.drawRoundedRect(QRectF(x0 + i * 3.0, base - h, 1.8, h), 0.9, 0.9)


class PlayerCard(QWidget):
    """Now playing: the track, transport, volume and a way out to YouTube.
    Fixed size, so nothing jumps while a track is being found."""

    WIDTH = 296

    def __init__(self, radio: Radio, menu: QMenu):
        super().__init__()
        self.radio = radio
        self.setFixedWidth(self.WIDTH)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(4)
        self.eyebrow = QLabel()
        self.eyebrow.setObjectName("eyebrow")
        f = make_font(UI_FONTS, 8.5, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        self.eyebrow.setFont(f)
        self.title = QLabel()
        self.title.setObjectName("track")
        self.title.setWordWrap(True)
        self.title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.title.setFixedHeight(round(QFontMetricsF(make_font(UI_FONTS, 10.5, QFont.Weight.DemiBold)).lineSpacing() * 2) + 4)
        self.channel = QLabel()
        self.channel.setObjectName("stat")
        for w in (self.eyebrow, self.title, self.channel):
            lay.addWidget(w)
        lay.addSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(2)
        self.b_play = IconButton("pause", "", (36, 34), icon_px=17, radius=None)
        b_next = IconButton("next", "Another one", (36, 34), icon_px=17, radius=None)
        b_stop = IconButton("stop", "Stop", (36, 34), icon_px=15, radius=None)
        self.b_play.clicked.connect(lambda _=False: radio.toggle())
        b_next.clicked.connect(lambda _=False: radio.next())
        b_stop.clicked.connect(lambda _=False: (radio.stop(), menu.close()))
        for b in (self.b_play, b_next, b_stop):
            row.addWidget(b)
        row.addStretch()
        self.b_volume = IconButton("volume", "", (30, 30), icon_px=16, radius=None)
        self.b_volume.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.b_volume)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setFixedWidth(104)
        self.slider.setToolTip("Volume")
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setValue(round(radio.volume * 100))
        self.slider.valueChanged.connect(self._volume)
        row.addWidget(self.slider)
        lay.addLayout(row)

        b_yt = QPushButton("Open on YouTube")
        b_yt.setObjectName("ghost")
        b_yt.setCursor(Qt.CursorShape.PointingHandCursor)
        b_yt.clicked.connect(lambda _=False: (radio.open_on_youtube(), menu.close()))
        lay.addSpacing(4)
        lay.addWidget(b_yt)
        self.refresh()

    def _volume(self, v: int):
        self.radio.set_volume(v / 100)
        self.b_volume.kind = "mute" if v == 0 else "volume"
        self.b_volume.update()

    def refresh(self):
        r = self.radio
        if r.station is None:
            return
        state = {"loading": "Finding a track", "paused": "Paused", "playing": "Now playing"}.get(r.state, "Stopped")
        self.eyebrow.setText(f"{r.station.title}  \u00b7  {state}".upper())
        title = r.track.title if r.track else "Finding something to play\u2026"
        fm = QFontMetricsF(make_font(UI_FONTS, 10.5, QFont.Weight.DemiBold))
        self.title.setText(fm.elidedText(title, Qt.TextElideMode.ElideRight, (self.WIDTH - 24) * 1.8))
        self.channel.setText(r.track.channel if r.track and r.track.channel else r.station.blurb)
        playing = r.state == "playing"
        self.b_play.kind = "pause" if playing else "play"
        self.b_play.setToolTip(native_keys(("Pause" if playing else "Play") + "  (Ctrl+Shift+M)"))
        self.b_play.setEnabled(r.state in ("playing", "paused"))
        self.b_play.update()


def show_player(radio: Radio, anchor: QWidget):
    """The player card, as a popup above the station button (blocks until closed)."""
    m = RoundMenu(anchor.window())
    card = PlayerCard(radio, m)
    act = QWidgetAction(m)
    act.setDefaultWidget(card)
    m.addAction(act)
    radio.changed.connect(card.refresh)
    m.popup_above(anchor)
    radio.changed.disconnect(card.refresh)
    m.deleteLater()
