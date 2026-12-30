"""How notes connect. No Qt in here: a folder of Markdown goes in, a Graph comes out.

    [[Note]]            a link to Note.md, wherever it sits in the notes folder
    [[Note|words]]      the same link, shown as "words"
    [[Note#Heading]]    a link to one heading of it
    [words](note.md)    ordinary Markdown links between notes count too

Two more kinds of connection need no syntax at all:

    unwritten           a linked name with no file yet. It waits to be written.
    mentioned           a note that says another note's name without linking it
"""
from __future__ import annotations

import os
import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

NOTE_EXT = (".md", ".markdown", ".mdown")
MAX_NOTES = 3000          # a folder this large is a disk, not a notebook
MAX_DIRS = 5000
MAX_BYTES = 1_000_000     # longer files are listed, but only their start is read
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build", "target", "site-packages"}

RE_WIKI = re.compile(r"(?<!!)\[\[([^\[\]|#\n]*)(?:#([^\[\]|\n]+))?(?:\|([^\[\]\n]+))?\]\]")
RE_MDLINK = re.compile(r"(?<!!)\[([^\]\n]*)\]\(<?([^)>\n#]+?\.(?:md|markdown|mdown))(?:#[^)>\n]*)?>?(?:\s+\"[^\"\n]*\")?\)", re.IGNORECASE)
RE_FENCE = re.compile(r"^[ \t]*(```|~~~).*?(?:^[ \t]*\1[^\n]*$|\Z)", re.DOTALL | re.MULTILINE)
RE_CODE = re.compile(r"`[^`\n]+`")
RE_FRONT = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.DOTALL)
RE_H1 = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)
RE_WORD = re.compile(r"\w+")
RE_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
RE_ASTRAL = re.compile("[\U00010000-\U0010FFFF]")

# Names too common to mean the note when they turn up in a sentence.
COMMON = {"note", "notes", "todo", "readme", "index", "untitled", "idea", "ideas", "draft", "drafts", "inbox", "list", "journal", "changelog"}


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def to_u16(text: str, i: int) -> int:
    """Python index -> Qt cursor position (they differ after an emoji)."""
    return i + len(RE_ASTRAL.findall(text, 0, i))


def from_u16(text: str, pos: int) -> int:
    """Qt cursor position -> Python index."""
    if text.isascii():
        return pos
    return len(text.encode("utf-16-le")[: pos * 2].decode("utf-16-le", "ignore"))


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def without_code(text: str) -> str:
    """Code and front matter become spaces, so every offset still lines up."""
    if text.startswith("---"):
        text = RE_FRONT.sub(_blank, text, count=1)
    if "```" in text or "~~~" in text:
        text = RE_FENCE.sub(_blank, text)
    return RE_CODE.sub(_blank, text) if "`" in text else text


def plain(line: str) -> str:
    """One line of Markdown as a reader would say it, for excerpts."""
    line = RE_WIKI.sub(lambda m: m.group(3) or m.group(1) or m.group(2) or "", line)
    line = re.sub(r"!?\[([^\]\n]*)\]\([^)\n]*\)", r"\1", line)
    line = re.sub(r"^\s*(?:#{1,6}\s+|>\s?|[-*+]\s+|\d+[.)]\s+)*(?:\[[ xX]\]\s+)?", "", line)
    line = re.sub(r"(\*\*|__|~~|==|`)", "", line)
    return re.sub(r"(?<!\w)[*_]|[*_](?!\w)", "", line).strip()


def shorten(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip(" ,.;:") + "\u2026"


def safe_name(name: str) -> str:
    """A linked name as a file name every system accepts, kept inside the folder."""
    parts = []
    for part in re.split(r"[\\/]", name):
        part = re.sub(r'[<>:"|?*\x00-\x1f]', "", part).strip().strip(".").strip()
        if not part:
            continue
        if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", part):
            part += "_"
        parts.append(part[:120])
    return "/".join(parts) or "Untitled"


# --------------------------------------------------------------------------- #
# What one file says
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class Parsed:
    title: str                      # its first # heading, "" if it has none
    excerpt: str                    # its first line of prose
    links: list[tuple[str, bool, str]]  # (target, is a file path, the line it is on)
    prose: str                      # text with code and links blanked, for mentions


def parse(text: str) -> Parsed:
    body = without_code(text)
    found: list[tuple[int, str, bool, str]] = []

    def line_at(i: int) -> str:
        end = body.find("\n", i)
        return text[body.rfind("\n", 0, i) + 1: end if end >= 0 else len(body)]

    if "[[" in body:
        for m in RE_WIKI.finditer(body):
            if m.group(1).strip():  # [[#Heading]] stays inside this note
                found.append((m.start(), m.group(1).strip(), False, line_at(m.start())))
    if "](" in body:
        for m in RE_MDLINK.finditer(body):
            if not RE_SCHEME.match(m.group(2)):
                found.append((m.start(), unquote(m.group(2)).strip(), True, line_at(m.start())))
    found.sort(key=lambda f: f[0])
    h1 = RE_H1.search(body)
    excerpt = ""
    for line in body.split("\n"):
        s = line.strip()
        if s and not s.startswith(("#", "|", "![", "---", "***", "<")) and (excerpt := plain(s)):
            break
    prose = RE_MDLINK.sub(_blank, RE_WIKI.sub(_blank, body)) if found else body
    return Parsed(plain(h1.group(1)) if h1 else "", shorten(excerpt, 180), [f[1:] for f in found], prose)


# --------------------------------------------------------------------------- #
# The whole folder
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class Note:
    key: str
    name: str
    path: Path | None = None        # None: linked to, but not written yet
    title: str = ""                 # its first heading; for an unwritten note, the name as it was linked
    excerpt: str = ""


@dataclass(slots=True)
class Graph:
    """A finished picture of the folder. Never changed after it is built, so the
    window can read it while the next one is being made on another thread."""

    root: Path
    notes: dict[str, Note] = field(default_factory=dict)
    links: dict[str, dict[str, str]] = field(default_factory=dict)      # from -> to -> the line that links
    back: dict[str, dict[str, str]] = field(default_factory=dict)       # to -> from -> the line that links
    mentions: dict[str, dict[str, str]] = field(default_factory=dict)   # from -> to -> the line that mentions
    mentioned: dict[str, dict[str, str]] = field(default_factory=dict)  # to -> from -> the line that mentions
    by_name: dict[str, list[str]] = field(default_factory=dict)
    by_title: dict[str, str] = field(default_factory=dict)
    clipped: bool = False           # the folder had more than MAX_NOTES

    # ---- looking things up ----
    def key_of(self, path: Path | None) -> str | None:
        if path is None:
            return None
        key = note_key(self.root, path)
        return key if key in self.notes else None

    def written(self) -> list[Note]:
        return [n for n in self.notes.values() if n.path is not None]

    def resolve(self, target: str, source: str = "", is_path: bool = False) -> str | None:
        """The note a link means: beside the linking note first, then the one
        closest to the top of the folder, then a note with that heading."""
        t = target.strip().replace("\\", "/")
        if t.lower().endswith(NOTE_EXT):
            t = t.rsplit(".", 1)[0]
        here = source.rsplit("/", 1)[0] + "/" if "/" in source else ""
        if is_path or "/" in t:
            for base in (here, ""):
                key = os.path.normpath(base + t).replace("\\", "/").casefold()
                if key in self.notes:
                    return key
            if is_path:
                return None
            t = t.rsplit("/", 1)[-1] if t.startswith(("./", "../")) else t
        same = self.by_name.get(t.casefold())
        if same:
            return next((k for k in same if k.rsplit("/", 1)[0] + "/" == here or ("/" not in k and not here)), same[0])
        return self.by_title.get(t.casefold())

    def link_text(self, key: str) -> str:
        """What to write between [[ ]] so it finds exactly this note."""
        n = self.notes[key]
        if n.path is None or len(self.by_name.get(n.name.casefold(), ())) < 2:
            return n.name
        return n.path.relative_to(self.root).with_suffix("").as_posix()

    # ---- connections ----
    def degree(self, key: str) -> int:
        return len(self.links.get(key, ())) + len(self.back.get(key, ()))

    def touching(self, key: str) -> list[str]:
        """Every note one step away, whichever side the link is on."""
        out: dict[str, None] = {}
        for side in (self.links, self.back, self.mentions, self.mentioned):
            out.update(dict.fromkeys(side.get(key, ())))
        return sorted(out, key=lambda k: self.notes[k].name.casefold())

    def rings(self, center: str) -> tuple[list[list[str]], dict[str, str], list[str]]:
        """Notes grouped by how many links away they are, the note each one was
        reached through, and the notes no link reaches."""
        rings, parent, seen, queue = [[center]], {}, {center}, deque([(center, 0)])
        while queue:
            key, d = queue.popleft()
            for k in self.touching(key):
                if k in seen:
                    continue
                seen.add(k)
                parent[k] = key
                while len(rings) <= d + 1:
                    rings.append([])
                rings[d + 1].append(k)
                queue.append((k, d + 1))
        return rings, parent, sorted((k for k in self.notes if k not in seen), key=lambda k: self.notes[k].name.casefold())


def note_key(root: Path, path: Path) -> str:
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = Path(path.name)
    return rel.with_suffix("").as_posix().casefold()


def is_broad(folder: Path) -> bool:
    """Folders that hold everything, not notes: look at them, not through them."""
    home = Path.home()
    return folder == home or folder in home.parents or folder.name.casefold() in ("desktop", "downloads")


def list_notes(root: Path, deep: bool = True) -> tuple[list[Path], bool]:
    """Every Markdown file in the folder, and whether there were too many."""
    out, dirs = [], 0
    for base, sub, files in os.walk(root):
        dirs += 1
        sub[:] = sorted(d for d in sub if not d.startswith(".") and d.casefold() not in SKIP_DIRS) if deep else []
        for f in sorted(files):
            if f.lower().endswith(NOTE_EXT) and not f.startswith("."):
                out.append(Path(base) / f)
                if len(out) >= MAX_NOTES:
                    return out, True
        if dirs >= MAX_DIRS:
            return out, True
    return out, False


class NoteIndex:
    """Reads a folder into a Graph and remembers each file by size and time, so
    the second look only opens what changed."""

    def __init__(self):
        self._files: dict[Path, tuple[tuple, Parsed]] = {}
        self._said: dict[Path, tuple[tuple, int, dict[str, str]]] = {}

    def _read(self, p: Path, live: str | None) -> tuple[tuple, Parsed] | None:
        try:
            if live is not None:
                stamp = ("live", hash(live), len(live))
            else:
                st = p.stat()
                stamp = (st.st_mtime_ns, st.st_size)
            old = self._files.get(p)
            if old and old[0] == stamp:
                return old
            if live is None:
                with open(p, "rb") as f:
                    live = f.read(MAX_BYTES).decode("utf-8", "replace").replace("\r\n", "\n")
        except OSError:  # deleted or locked since the folder was listed
            return None
        return stamp, parse(live)

    def build(self, root: Path, live: tuple[Path, str] | None = None) -> Graph:
        """`live` is the open note as it is on screen, saved or not."""
        paths, clipped = list_notes(root, deep=not is_broad(root))
        if live and live[0] not in paths:
            paths.append(live[0])
        files = {}
        for p in paths:
            got = self._read(p, live[1] if live and p == live[0] else None)
            if got is not None:
                files[p] = got
        self._files = files
        return self._connect(root, files, clipped)

    def of_texts(self, texts: dict[str, str]) -> Graph:
        """The same picture from names and texts alone, with no folder behind it."""
        root = Path("notes")
        return self._connect(root, {root / f"{name}.md": ((name, text), parse(text)) for name, text in texts.items()}, False)

    def _connect(self, root: Path, files: dict[Path, tuple[tuple, Parsed]], clipped: bool) -> Graph:
        g = Graph(root, clipped=clipped)
        for p, got in files.items():
            key = note_key(root, p)
            if key in g.notes:  # a.md beside a.markdown
                continue
            g.notes[key] = Note(key, p.stem, p, got[1].title, got[1].excerpt)
            g.by_name.setdefault(p.stem.casefold(), []).append(key)
        for keys in g.by_name.values():
            keys.sort(key=lambda k: (k.count("/"), k))
        for key, n in g.notes.items():
            if n.title and n.title.casefold() not in g.by_name:
                g.by_title.setdefault(n.title.casefold(), key)

        for key, n in list(g.notes.items()):
            for target, is_path, line in files[n.path][1].links:
                to = g.resolve(target, key, is_path)
                if to is None:
                    if is_path:  # a broken file link is not an idea for a note
                        continue
                    name = target.replace("\\", "/").strip("/")
                    to = "?" + name.casefold()
                    g.notes.setdefault(to, Note(to, name.rsplit("/", 1)[-1], title=name))
                    g.by_name.setdefault(name.casefold(), [to])
                if to != key:
                    g.links.setdefault(key, {}).setdefault(to, line)
                    g.back.setdefault(to, {}).setdefault(key, line)

        names = _name_table(g)
        table_id = hash(tuple(sorted((w, k) for w, rows in names.items() for _, k in rows)))
        said = {}
        for key, n in g.notes.items():
            if n.path is None:
                continue
            stamp, parsed = files[n.path]
            old = self._said.get(n.path)
            if old and old[0] == stamp and old[1] == table_id:
                hits = old[2]
            else:
                hits = {}
                for start, _end, to in find_mentions(parsed.prose, names):
                    if to not in hits:
                        a, b = parsed.prose.rfind("\n", 0, start) + 1, parsed.prose.find("\n", start)
                        hits[to] = parsed.prose[a: b if b >= 0 else None]
            said[n.path] = (stamp, table_id, hits)
            linked = g.links.get(key, {}).keys() | g.back.get(key, {}).keys()
            for to, line in hits.items():
                if to != key and to not in linked:
                    g.mentions.setdefault(key, {})[to] = line
                    g.mentioned.setdefault(to, {})[key] = line
        self._said = said
        return g


# --------------------------------------------------------------------------- #
# Mentions: a note's name, said in a sentence
# --------------------------------------------------------------------------- #
def _name_table(g: Graph) -> dict[str, list[tuple[tuple[str, ...], str]]]:
    """First word -> [(all words, note)], longest names first, so "Rain garden"
    wins over "Rain". One pass over a text then finds every name in it."""
    out: dict[str, list[tuple[tuple[str, ...], str]]] = {}
    for key, n in g.notes.items():
        words = tuple(w.casefold() for w in RE_WORD.findall(n.name))
        said = " ".join(words)
        if len(said) < 4 or said in COMMON or (len(words) == 1 and said.isdigit()):
            continue
        if g.by_name.get(n.name.casefold(), [key])[0] == key:
            out.setdefault(words[0], []).append((words, key))
    for rows in out.values():
        rows.sort(key=lambda r: -len(r[0]))
    return out


def find_mentions(prose: str, names: dict) -> list[tuple[int, int, str]]:
    """(start, end, note) for every name said in the text."""
    if names.keys().isdisjoint(w.casefold() for w in set(RE_WORD.findall(prose))):
        return []  # most notes name no other note; this is the quick way to know
    words = [(m.group().casefold(), m.start(), m.end()) for m in RE_WORD.finditer(prose)]
    out, i = [], 0
    while i < len(words):
        for want, key in names.get(words[i][0], ()):
            run = words[i: i + len(want)]
            if tuple(w[0] for w in run) == want and "\n" not in prose[run[0][1]: run[-1][2]]:
                out.append((run[0][1], run[-1][2], key))
                i += len(want) - 1
                break
        i += 1
    return out


def link_edits(text: str, g: Graph, source: str) -> list[tuple[int, int, str]]:
    """The edits that turn the names this note only mentions into links: the
    first time each one is said, last edit first so earlier offsets hold."""
    parsed = parse(text)
    done = {source} | {g.resolve(t, source, p) for t, p, _ in parsed.links}
    out = []
    for start, end, key in find_mentions(parsed.prose, _name_table(g)):
        if key in done:
            continue
        done.add(key)
        said, link = text[start:end], g.link_text(key)
        out.append((start, end, f"[[{said}]]" if said.casefold() == link.casefold() else f"[[{link}|{said}]]"))
    return out[::-1]
