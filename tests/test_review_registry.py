import json

import pytest
from PIL import Image

from tools.review.registry import Item, build_items, valid_id, web_copy, write_items


def test_valid_id():
    assert valid_id("plate--mama-satos-izakaya--toward-door")
    assert not valid_id("Plate--x") and not valid_id("") and not valid_id("a" * 101) and not valid_id("a_b")


def test_item_rejects_bad_id_and_stage():
    with pytest.raises(ValueError):
        Item("Bad Id", "plate", "pre-production", "p", "t", ["/x.jpg"])
    with pytest.raises(ValueError):
        Item("ok-id", "plate", "later", "p", "t", ["/x.jpg"])


def test_build_items_collects_and_keeps_going_on_error():
    def good(ctx):
        return [Item("a", "plate", "pre-production", "p", "A", ["/a.jpg"])]

    def broken(ctx):
        raise RuntimeError("boom")

    items, errors = build_items([good, broken], {})
    assert [i.id for i in items] == ["a"] and errors == ["broken: boom"]


def test_duplicate_ids_are_an_error():
    def twice(ctx):
        return [Item("a", "plate", "designs", "p", "A", ["/a.jpg"])] * 2

    items, errors = build_items([twice], {})
    assert len(items) == 1 and any("duplicate id a" in e for e in errors)


def test_web_copy_and_write(tmp_path):
    src = tmp_path / "big.png"
    Image.new("RGB", (4000, 1000), "red").save(src)
    url = web_copy(src, tmp_path / "site", "plates/x.jpg")
    assert url == "/review/media/plates/x.jpg"
    assert max(Image.open(tmp_path / "site" / "media" / "plates" / "x.jpg").size) == 2048
    path = write_items([Item("a", "plate", "designs", "p", "A", [url])], tmp_path / "site")
    data = json.loads(path.read_text())
    assert data["items"][0]["id"] == "a" and data["items"][0]["choices"] == ["keep", "fix", "reject"]


def test_retired_ids_are_left_out_without_a_duplicate_warning():
    def two(ctx):
        return [Item("old-1", "render", "production", "w", "t", []), Item("new-1", "render", "production", "w", "t", [])]
    items, errors = build_items([two], {"retired": {"old-1"}})
    assert [i.id for i in items] == ["new-1"] and errors == []


def test_web_copy_passes_videos_through(tmp_path):
    from tools.review.registry import web_copy
    src = tmp_path / "clip.mp4"; src.write_bytes(b"not really a video")
    url = web_copy(src, tmp_path / "site", "experiments/x/clip.jpg")
    assert url == "/review/media/experiments/x/clip.mp4"
    assert (tmp_path / "site/media/experiments/x/clip.mp4").read_bytes() == b"not really a video"


def test_an_opinion_attaches_by_exact_id_before_the_longest_prefix():
    from tools.review.registry import Item, attach_opinions
    a = Item("character--mei-lan--abc", "character", "designs", "mei-lan", "t", [])
    b = Item("character--mitsu--abc", "character", "designs", "mitsu", "t", [])
    c = Item("test--other", "test", "designs", "x", "t", [])
    attach_opinions([a, b, c], {"character--": {"lean": "fix", "why": "all"}, "character--mei-lan": {"lean": "reject", "why": "p"},
                                "character--mei-lan--abc": {"lean": "keep", "why": "exact"}})
    assert a.extra["opinion"]["why"] == "exact" and b.extra["opinion"]["why"] == "all" and "opinion" not in c.extra


def test_a_pick_opinion_stars_that_take():
    from tools.review.registry import Item, attach_opinions
    a = Item("pick--ryo--r1", "pick", "designs", "ryo", "t", ["a", "b"])
    attach_opinions([a], {"pick--ryo--r1": {"lean": "pick", "pick": 2, "why": "w"}})
    assert a.extra["pick"] == 1


def test_web_copy_keeps_an_audio_file_as_it_is(tmp_path):
    from tools.review.registry import web_copy
    src = tmp_path / "menu.ogg"
    src.write_bytes(b"OggS fake")
    assert web_copy(src, tmp_path / "site", "music/menu.jpg") == "/review/media/music/menu.ogg"
    assert (tmp_path / "site" / "media" / "music" / "menu.ogg").read_bytes() == b"OggS fake"
