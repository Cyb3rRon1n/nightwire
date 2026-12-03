from PIL import Image, ImageDraw

from tools import reference_library as lib


def _turnaround(n):
    im = Image.new("RGB", (900, 400), (128, 128, 128))
    d = ImageDraw.Draw(im)
    for i in range(n):
        d.rectangle((50 + i * 300, 20, 150 + i * 300, 380), fill=(20, 20, 20))
    d.rectangle((870, 100, 875, 110), fill=(250, 0, 0))  # stray mark, not a person
    return im


def test_split_figures_finds_people_and_ignores_stray_marks():
    figures = lib.split_figures(_turnaround(3))
    assert [f.size for f in figures] == [(101, 361)] * 3


def test_views_are_only_labelled_from_a_clean_three_view_split(tmp_path):
    for slug, n, want in (("three", 3, ["front", "side", "back"]), ("two", 2, ["figure-0", "figure-1"])):
        (tmp_path / "d" / slug).mkdir(parents=True)
        _turnaround(n).save(tmp_path / "d" / slug / "turnaround.png")
        assert [e["view"] for e in lib.build_character(slug, tmp_path / "d", tmp_path / "lib")] == want


def test_scene_images_need_owner_approval_and_survive_a_rebuild(tmp_path):
    (tmp_path / "d" / "a").mkdir(parents=True)
    _turnaround(3).save(tmp_path / "d" / "a" / "turnaround.png")
    lib.build_character("a", tmp_path / "d", tmp_path / "lib")
    src = tmp_path / "x.png"
    _turnaround(1).save(src)
    assert lib.add_scene("a", src, tmp_path / "lib", lighting="neon", place="bar", note="")["owner_ok"] is False
    lib.build_character("a", tmp_path / "d", tmp_path / "lib")
    assert [e["kind"] for e in lib._load(tmp_path / "lib" / "a" / "manifest.json")] == ["view", "view", "view", "scene"]


def test_every_pose_has_all_body_points(tmp_path):
    for name in lib.POSES:
        assert set(lib.pose_points(name)) == set(lib._ORDER), name


def test_kept_turnaround_prefers_the_checked_signature_set(tmp_path):
    from tools.review.producers import SET_ORDER, kept_turnaround, sheet_set_id
    original = tmp_path / "a" / "turnaround.png"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"old")
    assert kept_turnaround(tmp_path, "a") == original
    for state in ("offduty", "signature", "work"):
        folder = tmp_path / "a" / "wardrobe" / state
        folder.mkdir(parents=True)
        for s in SET_ORDER:
            (folder / f"{s}.png").write_bytes(f"{state}-{s}".encode())
    assert kept_turnaround(tmp_path, "a") == original  # nothing checked yet
    work = tmp_path / "a" / "wardrobe" / "work"
    (work / "checked").write_text(sheet_set_id("a", "work", work))
    assert kept_turnaround(tmp_path, "a") == work / "turnaround.png"
    sig = tmp_path / "a" / "wardrobe" / "signature"
    (sig / "checked").write_text(sheet_set_id("a", "signature", sig))
    assert kept_turnaround(tmp_path, "a") == sig / "turnaround.png"
    (sig / "turnaround.png").write_bytes(b"changed since the check")
    assert kept_turnaround(tmp_path, "a") == work / "turnaround.png"


def test_kept_sheet_serves_every_sheet_from_the_checked_outfit(tmp_path):
    from tools.review.producers import SET_ORDER, kept_sheet, sheet_set_id
    assert kept_sheet(tmp_path, "a", "expressions") == tmp_path / "a" / "expressions.png"  # no outfits: the original
    work = tmp_path / "a" / "wardrobe" / "work"
    work.mkdir(parents=True)
    for s in SET_ORDER:
        (work / f"{s}.png").write_bytes(f"work-{s}".encode())
    (work / "checked").write_text(sheet_set_id("a", "work", work))
    assert kept_sheet(tmp_path, "a", "expressions") == work / "expressions.png"
    assert kept_sheet(tmp_path, "a", "portrait") == work / "portrait.png"
