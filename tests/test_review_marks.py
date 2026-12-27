import json

from PIL import Image

from tools.review import marks
from tools.review.registry import SOURCES, web_copy, write_sources


def _png(path, size=(1000, 500)):
    Image.new("RGB", size, "grey").save(path)
    return path


def test_web_copy_records_its_source(tmp_path):
    src = _png(tmp_path / "expressions.png")
    url = web_copy(src, tmp_path / "site", "cast/a/expressions.jpg")
    assert SOURCES[url] == str(src)
    assert json.loads(write_sources(tmp_path / "site").read_text())[url] == str(src)


def _store(part, url="/review/media/a.jpg", card="character--a"):
    return {card: {"verdict": "fix", "note": "1 of 1 pictures need a fix", "parts": {url: part}}}


def test_fix_marks_scale_boxes_to_source_pixels(tmp_path):
    src = _png(tmp_path / "a.png")
    store = _store({"verdict": "fix", "note": "", "marks": [{"x": .1, "y": .2, "w": .3, "h": .4, "note": "chest too big"}]})
    [m] = marks.fix_marks(store, {"/review/media/a.jpg": str(src)})
    assert (m.card, m.source, m.box, m.box_note) == ("character--a", src, (100, 100, 400, 300), "chest too big")


def test_a_fix_without_boxes_marks_the_whole_picture(tmp_path):
    src = _png(tmp_path / "a.png")
    for verdict in ("fix", "redo", "reject"):
        [m] = marks.fix_marks(_store({"verdict": verdict, "note": "redo", "marks": []}), {"/review/media/a.jpg": str(src)})
        assert m.box == (0, 0, 1000, 500) and m.verdict == verdict and m.note == "redo"


def test_keep_parts_and_plain_verdicts_are_ignored(tmp_path):
    src = _png(tmp_path / "a.png")
    store = {**_store({"verdict": "keep", "note": "", "marks": []}), "old-card": {"verdict": "fix", "note": "hand"},
             "draft": {"verdict": None, "note": "", "parts": {"/review/media/a.jpg": {"verdict": "keep", "note": "", "marks": []}}}}
    assert marks.fix_marks(store, {"/review/media/a.jpg": str(src)}) == []


def test_unknown_url_gives_source_none_and_no_crash():
    [m] = marks.fix_marks(_store({"verdict": "fix", "note": "", "marks": [{"x": .1, "y": .2, "w": .3, "h": .4, "note": "n"}]}), {})
    assert m.source is None and m.box is None and m.box_note == "n"


def test_boxes_by_source_groups_boxes(tmp_path):
    src = _png(tmp_path / "a.png")
    store = _store({"verdict": "fix", "note": "", "marks": [{"x": 0, "y": 0, "w": .5, "h": .5, "note": "a"},
                                                            {"x": .5, "y": .5, "w": .5, "h": .5, "note": "b"}]})
    got = marks.boxes_by_source(marks.fix_marks(store, {"/review/media/a.jpg": str(src)}))
    assert got == {src: [(0, 0, 500, 250, "a"), (500, 250, 1000, 500, "b")]}


def test_a_rejected_video_or_music_take_does_not_crash(tmp_path):
    vid = tmp_path / "loop.mp4"
    vid.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    [m] = marks.fix_marks(_store({"verdict": "reject", "note": "", "marks": []}, url="/review/media/loop.mp4"),
                          {"/review/media/loop.mp4": str(vid)})
    assert m.source == vid and m.box is None and marks.boxes_by_source([m]) == {}


def test_a_box_on_a_sheet_redrawn_since_is_dropped(tmp_path):
    import os
    src = _png(tmp_path / "a.png")
    store = _store({"verdict": "fix", "note": "", "marks": [{"x": .1, "y": .2, "w": .3, "h": .4, "note": "n"}]})
    store["character--a"]["at"] = "2026-12-03T10:00:00+00:00"
    later = 1796292000 + 7200  # 2026-12-03 12:00 UTC: redrawn two hours after the answer
    os.utime(src, (later, later))
    assert marks.fix_marks(store, {"/review/media/a.jpg": str(src)}) == []
    earlier = 1796270400 - 86400  # 2026-12-02: drawn before the answer
    os.utime(src, (earlier, earlier))
    assert len(marks.fix_marks(store, {"/review/media/a.jpg": str(src)})) == 1


def test_fix_list_for_the_home_tracker(tmp_path):
    """Spec 2026-12-03-review-redo-loop, goal 4: every per-picture fix on a saved card, newest first, with what the
    page needs to tell waiting / redrawn / done apart (the answer's time and the file's time)."""
    import os
    a, b = _png(tmp_path / "a.png"), _png(tmp_path / "b.png")
    os.utime(b, (2e9, 2e9))
    url_a, url_b = "/review/media/cast/ryo-hanazawa/offduty/turnaround.jpg", "/review/media/cast/ryo-hanazawa/work/views.jpg"
    store = {"character--ryo-hanazawa--x--1": {"verdict": "fix", "at": "2026-12-03T22:51:21+00:00", "parts": {
                 url_a: {"verdict": "fix", "note": "too big", "marks": []},
                 url_b: {"verdict": "reject", "note": "", "marks": [{"x": 0, "y": 0, "w": .5, "h": .5, "note": "arms"}]},
                 "/review/media/cast/ryo-hanazawa/offduty/portrait.jpg": {"verdict": "keep", "note": "", "marks": []}}},
             "character--draft--y--2": {"verdict": None, "parts": {url_a: {"verdict": "fix", "note": "x", "marks": []}}}}
    out = marks.fix_list(store, {url_a: str(a), url_b: str(b)}, {"character--ryo-hanazawa--x--1": "Ryo Hanazawa: bible and sheets"})
    assert [f["url"] for f in out] == [url_a, url_b]  # drafts and keeps left out
    assert out[0] == {"card": "character--ryo-hanazawa--x--1", "title": "Ryo Hanazawa: bible and sheets", "url": url_a,
                      "label": "Offduty: Turnaround", "verdict": "fix", "note": "too big",
                      "at": "2026-12-03T22:51:21+00:00", "changed": out[0]["changed"], "project": None, "superseded": None}
    assert out[1]["note"] == "arms" and out[1]["label"] == "Work: Views" and out[1]["changed"].startswith("2033-")
    assert marks.fix_list(store, {}, {})[0]["title"] == "Ryo Hanazawa" and marks.fix_list(store, {}, {})[0]["changed"] is None


def test_a_redo_counts_as_a_fix_in_the_tracker(tmp_path):
    src = _png(tmp_path / "a.png")
    [f] = marks.fix_list(_store({"verdict": "redo", "note": "", "marks": []}), {"/review/media/a.jpg": str(src)}, {})
    assert f["verdict"] == "redo"


def test_fix_list_carries_the_card_project(tmp_path):
    a = _png(tmp_path / "a.png")
    url = "/review/media/cast/kaede-mori/work/views.jpg"
    rec = {"verdict": "fix", "at": "x", "parts": {url: {"verdict": "fix", "note": "", "marks": []}}}
    store = {"still-check--ed-kaede-mori-82--abc": rec, "character--gone--x--1": rec}
    out = marks.fix_list(store, {url: str(a)}, {}, {"still-check--ed-kaede-mori-82--abc": "kaede-mori"})
    assert {f["card"]: f["project"] for f in out} == {"still-check--ed-kaede-mori-82--abc": "kaede-mori", "character--gone--x--1": None}


def test_a_fix_is_superseded_once_the_same_picture_is_kept_on_a_later_card(tmp_path):
    """Owner 2026-12-07: five redraws showed as "check it" with no card to open; each picture had already been kept on a
    later card (cards are rebuilt with new ids). A later keep of the same source file closes the ticket; a fix marked on
    the "before" copy counts the outfit's current file."""
    src = {"/review/media/cast/ryo/work/before-turnaround.jpg": "design-data/ryo/wardrobe/work/before/turnaround.png",
           "/review/media/cast/ryo/work/turnaround.jpg": "design-data/ryo/wardrobe/work/turnaround.png",
           "/review/media/cast/ryo/work/views.jpg": "design-data/ryo/wardrobe/work/views.png"}
    fix = {"verdict": "fix", "note": "", "marks": []}
    store = {"character--ryo--old--1": {"verdict": "fix", "at": "2026-12-04T14:27:47+00:00", "parts": {
                 "/review/media/cast/ryo/work/before-turnaround.jpg": fix, "/review/media/cast/ryo/work/views.jpg": fix}},
             "character--ryo--new--2": {"verdict": "keep", "at": "2026-12-06T13:56:37+00:00", "parts": {
                 "/review/media/cast/ryo/work/turnaround.jpg": {"verdict": "keep", "note": "", "marks": []}}},
             "character--ryo--older--3": {"verdict": "keep", "at": "2026-12-01T00:00:00+00:00", "parts": {
                 "/review/media/cast/ryo/work/views.jpg": {"verdict": "keep", "note": "", "marks": []}}}}
    out = {f["url"].rsplit("/", 1)[1]: f["superseded"] for f in marks.fix_list(store, src, {})}
    assert out == {"before-turnaround.jpg": "2026-12-06T13:56:37+00:00",  # kept later, on its current file
                   "views.jpg": None}                                    # only kept before the fix was asked


def test_a_settled_fix_closes_only_while_the_later_card_holds_a_keep():
    """Owner 2026-12-14, "clean up old tickets": a corrected still is a new file on a new card, so the same-file rule
    never closed the old ticket. settled.json names that card; its saved answer still decides."""
    url = "/review/media/experiments/daichi/fixed-still.jpg"
    old = {"verdict": "fix", "at": "2026-12-09T18:44:00+00:00", "parts": {url: {"verdict": "fix", "note": "", "marks": []}}}
    new = {"verdict": "keep", "at": "2026-12-13T19:11:31+00:00", "parts": {}}
    closed = lambda end, m={"old": "new"}: marks.fix_list({"old": old, "new": end}, {}, {"old": "Daichi"}, None, m)[0]["superseded"]
    assert closed(new) == new["at"]
    assert closed(new, {}) is None
    assert closed({**new, "verdict": "redo"}) is None                    # the owner changed their mind: open again
    assert closed({**new, "verdict": None}) is None                      # a draft answer
    assert closed({**new, "at": "2026-12-01T00:00:00+00:00"}) is None    # kept before the fix was asked
    assert marks.fix_list({"old": old}, {}, {"old": "Daichi"}, None, {"old": "gone"})[0]["superseded"] is None


def test_fixes_before_the_fresh_start_are_archived():
    new, old = {"at": "2026-12-26T01:00:00+00:00"}, {"at": "2026-12-10T01:00:00+00:00"}
    assert marks.split_fresh([new, old, {"at": None}]) == ([new], [old, {"at": None}])
