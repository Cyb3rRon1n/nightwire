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
    for verdict in ("fix", "reject"):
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
