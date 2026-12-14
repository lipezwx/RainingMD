"""Print the release notes for a tag: the CHANGELOG sections since the last
published version, so people skipping a release still see what they missed.

    python tools/release_notes.py v1.3.0 [released tags...]
"""
import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def notes(tag: str, released: set[str]) -> str:
    want = tag.lstrip("v")
    sections = re.split(r"(?m)^## ", CHANGELOG.read_text(encoding="utf-8"))[1:]
    out, started = [], False
    for sec in sections:
        version = sec.split("\n", 1)[0].strip()
        if version == want:
            started = True
        elif started and version in released:
            break  # everything from here down was already in a release
        if started:
            out.append("## " + sec.strip())
    return "\n\n".join(out) + "\n" if out else ""


if __name__ == "__main__":
    tag = sys.argv[1]
    released = {t.lstrip("v") for t in sys.argv[2:] if t.lstrip("v") != tag.lstrip("v")}
    sys.stdout.write(notes(tag, released))
