"""The engine behind the Nexus: which notes connect, and how."""
import pytest

from rainingmd.links import NoteIndex, find_mentions, from_u16, link_edits, parse, plain, safe_name, to_u16


@pytest.fixture
def folder(tmp_path):
    def write(**files):
        for name, text in files.items():
            p = tmp_path / (name.replace("__", "/").replace("_", " ") + ".md")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return tmp_path

    return write


def test_wiki_and_markdown_links_connect_both_ways(folder):
    root = folder(Rain="See [[Tea|the tea]] and [garden](Garden.md#paths).", Tea="Warm.", Garden="Wet.")
    g = NoteIndex().build(root)
    assert set(g.links["rain"]) == {"tea", "garden"}
    assert g.back["tea"] == {"rain": "See [[Tea|the tea]] and [garden](Garden.md#paths)."}


def test_code_front_matter_embeds_and_web_links_are_not_connections(folder):
    root = folder(A="---\ntags: [[B]]\n---\n`[[B]]` ![[B]] [x](https://a.com/B.md) [[#Here]]\n\n```\n[[B]]\n```\n", B="b")
    g = NoteIndex().build(root)
    assert g.links == {} and len(g.notes) == 2


def test_unwritten_notes_are_hollow_and_shared(folder):
    root = folder(A="[[Someday]]", B="[[someday]] [gone](missing.md)")
    g = NoteIndex().build(root)
    ghost = g.notes["?someday"]
    assert ghost.path is None and ghost.name == "Someday"
    assert set(g.back["?someday"]) == {"a", "b"}
    assert g.resolve("SOMEDAY") == "?someday"
    assert len(g.notes) == 3  # a broken file link does not invent a note


def test_same_name_prefers_the_neighbour_then_the_top(folder):
    root = folder(Plan="top", work__Plan="work", work__Day="[[Plan]]", home__Day="[[Plan]] [[work/Plan]]")
    g = NoteIndex().build(root)
    assert set(g.links["work/day"]) == {"work/plan"}
    assert set(g.links["home/day"]) == {"plan", "work/plan"}
    assert g.link_text("work/plan") == "work/Plan" and g.link_text("work/day") == "work/Day"


def test_a_note_answers_to_its_heading(folder):
    root = folder(k1="# Kickoff meeting\n", B="[[Kickoff meeting]]")
    assert set(NoteIndex().build(root).links["b"]) == {"k1"}


def test_mentions_are_found_once_and_yield_to_links(folder):
    root = folder(Rain="", Rain_garden="", A="The rain garden is full.\n\nRain again.", B="[[Rain]] and more rain.", C="notes, `Rain`")
    g = NoteIndex().build(root)
    assert g.mentions["a"] == {"rain garden": "The rain garden is full.", "rain": "Rain again."}
    assert "b" not in g.mentions and "c" not in g.mentions


def test_rings_measure_distance_and_leave_the_rest_falling(folder):
    root = folder(A="[[B]]", B="[[C]]", C="", Z="alone")
    rings, parent, loose = NoteIndex().build(root).rings("a")
    assert rings == [["a"], ["b"], ["c"]] and parent == {"b": "a", "c": "b"} and loose == ["z"]


def test_index_sees_edits_deletes_and_the_unsaved_page(folder):
    root = folder(A="[[B]]", B="")
    idx = NoteIndex()
    assert "b" in idx.build(root).links["a"]
    g = idx.build(root, live=(root / "A.md", "[[C]]"))
    assert set(g.links["a"]) == {"?c"}
    (root / "B.md").unlink()
    (root / "A.md").write_text("now nothing at all")
    g = idx.build(root)
    assert g.links == {} and set(g.notes) == {"a"}


def test_hidden_and_dependency_folders_are_skipped(folder):
    root = folder(A="")
    for sub in (".trash", "node_modules"):
        (root / sub).mkdir()
        (root / sub / "Old.md").write_text("[[A]]")
    assert set(NoteIndex().build(root).notes) == {"a"}


def test_link_edits_apply_cleanly_and_only_once(folder):
    root = folder(Peppermint="", Rain_garden="", A="")
    g = NoteIndex().build(root)
    text = "\U0001f327 peppermint by the Rain  garden, more peppermint. `peppermint`"
    out = text
    for a, b, new in link_edits(text, g, "a"):
        out = out[:a] + new + out[b:]
    assert out == "\U0001f327 [[peppermint]] by the [[Rain garden|Rain  garden]], more peppermint. `peppermint`"
    assert link_edits(out, g, "a") == []


def test_emoji_offsets_round_trip():
    t = "a\U0001f327b\U0001f408c"
    for i in range(len(t) + 1):
        assert from_u16(t, to_u16(t, i)) == i
    assert to_u16(t, 5) == 7


@pytest.mark.parametrize("raw,want", [
    ("../../etc/passwd", "etc/passwd"), ("a:b?", "ab"), ("CON", "CON_"), ("..", "Untitled"), ("Trip/Day 1", "Trip/Day 1"), ("end. ", "end"),
])
def test_safe_names_stay_in_the_folder(raw, want):
    assert safe_name(raw) == want


def test_plain_reads_like_a_sentence():
    assert plain("- [x] **Call** [[Ana|her]] about ==the== [plan](p.md) _now_") == "Call her about the plan now"
    assert parse("# Title\n\n> A *quiet* line\n").excerpt == "A quiet line"
    assert find_mentions("anything", {}) == []
