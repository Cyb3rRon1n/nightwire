from tools.review.board import build_board
from tools.review.registry import Item


def it(id, kind, project, choices=("keep", "fix", "reject")):
    return Item(id, kind, "pre-production", project, id, [], choices=choices)


def test_short_items_group_into_one_row():
    b = build_board([it("plan--s1--a", "plan", "s1"), it("kf-s1-1", "keyframe", "s1"), it("t-s1-1", "take", "s1")])
    rows = [r for r in b["rows"] if r["project"] == "s1"]
    assert len(rows) == 1 and rows[0]["track"] == "short"
    assert [c["id"] for c in rows[0]["cells"]["stage"]] == ["plan--s1--a", "kf-s1-1"]
    assert rows[0]["cells"]["animate"][0]["id"] == "t-s1-1"


def test_every_item_in_exactly_one_row():
    items = [it("a", "bible", "rin"), it("b", "render", "world"), it("c", "render", "world"), it("d", "test", "x")]
    ids = [c["id"] for r in build_board(items)["rows"] for cell in r["cells"].values() for c in cell]
    assert sorted(ids) == ["a", "b", "c", "d"]


def test_unknown_kind_goes_to_other():
    row = build_board([it("z", "mystery", "p")])["rows"][0]
    assert row["title"] == "Other" and row["cells"]["render"][0]["id"] == "z"


def test_choices_kept_for_for_you_rule():
    row = build_board([it("k", "keyframe", "s", choices=())])["rows"][0]
    assert row["cells"]["stage"][0]["choices"] == []


def test_tracks_and_stages_listed():
    b = build_board([])
    assert b["stages"] == ["story", "design", "stage", "render", "animate", "deliver"]
    assert b["tracks"]["still"] == ["story", "design", "stage", "render", "deliver"]


def test_music_takes_are_a_design_asset_not_a_render():
    """Site review 2026-12-03: music fell through to (still, render) and showed as "Other · scene still" at Render."""
    from tools.review.board import build_board
    from tools.review.registry import Item
    b = build_board([Item("music--menu-s14--x", "music", "pre-production", "music", "Music: menu", ["/m.mp3"])])
    (row,) = b["rows"]
    assert (row["track"], row["title"], list(row["cells"])) == ("asset", "music", ["design"])
