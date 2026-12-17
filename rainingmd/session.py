"""What the app remembers between runs: recent files, where you were in them,
and a crash-safe copy of unsaved writing."""
from __future__ import annotations

import json
import os
from pathlib import Path

from ._qt import *  # noqa: F401,F403

MAX_RECENT = 8


class Session:
    def __init__(self, settings: QSettings):
        self.settings = settings
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        self.dir = Path(base) if base else Path.home() / ".raining-md"
        self.draft_file = self.dir / "draft.json"

    # ---- preferences (QSettings stores booleans as "true"/"false" on some systems) ----
    def flag(self, key: str, default: bool = True) -> bool:
        return self.settings.value(key, default) not in (False, "false")

    def number(self, key: str, default: float) -> float:
        try:
            return float(self.settings.value(key, default))
        except (TypeError, ValueError):
            return default

    def text(self, key: str, default: str = "") -> str:
        v = self.settings.value(key, default)
        return v if isinstance(v, str) else default

    def put(self, key: str, value):
        self.settings.setValue(key, value)

    # ---- recent files ----
    def recent(self) -> list[Path]:
        raw = self.settings.value("recent", []) or []
        if isinstance(raw, str):
            raw = [raw]
        return [Path(p) for p in raw if p and Path(p).is_file()]

    def add_recent(self, p: Path):
        items = [str(p)] + [str(x) for x in self.recent() if x != p]
        self.settings.setValue("recent", items[:MAX_RECENT])

    def clear_recent(self):
        self.settings.setValue("recent", [])

    # ---- reading position per file ----
    def remember_position(self, p: Path, pos: int):
        marks = self._positions()
        marks[str(p)] = pos
        if len(marks) > 40:  # keep the newest 40
            marks = dict(list(marks.items())[-40:])
        self.settings.setValue("positions", json.dumps(marks))

    def position(self, p: Path) -> int:
        return int(self._positions().get(str(p), 0))

    def _positions(self) -> dict:
        try:
            return json.loads(self.settings.value("positions", "{}") or "{}")
        except (TypeError, ValueError):
            return {}

    # ---- drafts: unsaved text survives a crash or power cut ----
    def save_draft(self, text: str, path: Path | None):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.draft_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"text": text, "path": str(path) if path else ""}), encoding="utf-8")
            os.replace(tmp, self.draft_file)  # atomic: never a half-written draft
        except OSError:
            pass

    def load_draft(self) -> tuple[str, Path | None] | None:
        try:
            data = json.loads(self.draft_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        text = data.get("text", "")
        if not text.strip():
            return None
        path = Path(data["path"]) if data.get("path") else None
        return text, path

    def clear_draft(self):
        try:
            self.draft_file.unlink()
        except OSError:
            pass
