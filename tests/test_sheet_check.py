from pathlib import Path

from narrator.designs import load_designs
import json

import pytest

from tools import sheet_check
from tools.sheet_check import calibration_rows, design_for, eligible, judge, may_hold, view_of

JUN = load_designs()["jun-arakawa"]
IDE = load_designs()["captain-ide"]


def test_back_view_with_a_face_is_flagged():
    m = {"tags": {"facing away": 0.20, "full body": 0.9}, "faces": [0.79], "person": [100, 50, 400, 1300], "size": [896, 1344]}
    assert "face_away" in judge("back", m, JUN, "signature")["flags"]


def test_tqb_face_is_looking_back_never_face_away():
    m = {"tags": {"looking back": 0.7, "full body": 0.9}, "faces": [0.87], "person": [100, 50, 400, 1300], "size": [896, 1344]}
    assert judge("tqb", m, JUN, "signature")["flags"] == ["looking_back"]


def test_shin_cropped_take_fails_full_body():
    assert "full_body" in judge("tqf", {"tags": {"full body": 0.01}, "faces": [0.9], "person": None, "size": [896, 1344]}, JUN, "signature")["flags"]


def test_blue_shirt_on_white_shirt_design_is_colour_flag():
    m = {"tags": {"full body": 0.9, "white shirt": 0.03, "blue shirt": 0.84}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    r = judge("front", m, JUN, "signature")
    assert "colour" in r["flags"] and any("blue shirt" in n for n in r["notes"])


def test_girl_drawn_for_a_masculine_design_and_squashed_shape():
    start = {"person": [300, 40, 600, 1320]}
    m = {"tags": {"full body": 0.9, "1girl": 0.8}, "faces": [0.9], "person": [380, 40, 520, 1320], "size": [896, 1344]}
    assert {"gender", "shape"} <= set(judge("front", m, IDE, "work", start=start)["flags"])


def test_unknown_detail_word_is_unchecked_not_passed():
    r = judge("front", {"tags": {"full body": 0.9, "chain necklace": 0.6}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}, JUN, "signature")
    assert "detail" not in r["flags"] and r["numbers"]["details_unchecked"] >= 1


def test_back_view_skips_face_and_shirt_front_words():
    m = {"tags": {"full body": 0.9, "facing away": 0.9}, "faces": [], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    assert "detail" not in judge("back", m, JUN, "signature")["flags"]


def test_animal_ears_flagged_unless_designed():
    m = {"tags": {"full body": 0.9, "animal ears": 0.7}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    assert "ears" in judge("front", m, JUN, "signature")["flags"]


def test_view_of_reads_render_folder_and_card_file():
    assert view_of(Path("out/v13-pier/x/sheet-jun-arakawa-signature-tqb/33-w0.3-h0.6.png")) == "tqb"
    assert view_of(Path("design-data/review/experiments/kenji-sheet-pier/side.jpg")) == "side"


def _card(root, name, files):
    (root / name).mkdir()
    (root / name / "manifest.json").write_text(json.dumps({"files": files}))


def test_whole_card_verdict_applies_to_unmarked_views_and_marked_views_are_left_out(tmp_path):
    store = {"test--rin-sheet-pier--1": {"verdict": "keep", "parts": {"/review/media/experiments/rin-sheet-pier/back.jpg": {"verdict": "keep", "marks": [[0, 0, 5, 5]]}}}}
    _card(tmp_path, "rin-sheet-pier", ["front.png", "back.png"])
    rows = calibration_rows(store, tmp_path)
    assert [(r["view"], r["kept"]) for r in rows] == [("front", True)]


def test_may_hold_needs_ten_clean_kept_views():
    rows = [{"view": "back", "pier": True, "kept": True, "flags": []}] * 10
    assert may_hold(rows)["face_away"] == ["back"]
    assert "face_away" not in may_hold(rows[:9])
    assert "face_away" not in may_hold(rows + [{"view": "back", "pier": True, "kept": True, "flags": ["face_away"]}])


def test_colour_calibrates_on_pier_only_and_looking_back_never_holds():
    rows = [{"view": "front", "pier": False, "kept": True, "flags": []}] * 12 + [{"view": "tqb", "pier": True, "kept": True, "flags": []}] * 12
    h = may_hold(rows)
    assert "front" not in h.get("colour", []) and "looking_back" not in h


def test_design_for_prefix_then_picks_then_first_token():
    designs = {"hachi": JUN, "jun-arakawa": JUN, "captain-ide": IDE}
    picks = {"captain-ide:work": {"card": "ide-sheet-pier"}}
    assert design_for("hachi-both-sheets-2", "signature-front", designs, picks) == ("hachi", "signature")
    assert design_for("ide-sheet-pier", "front", designs, picks) == ("captain-ide", "work")
    assert design_for("hachi-pier-sheet", "front", designs, picks) == ("hachi", "signature")
    assert design_for("nobody-sheet", "front", designs, picks) is None


def test_view_of_reads_wardrobe_prefixed_card_files():
    assert view_of(Path("x/hachi-both-sheets-2/signature-tqb.jpg")) == "tqb"
    try:
        view_of(Path("x/card/signature-sheet.jpg"))
    except ValueError:
        return
    raise AssertionError


def test_a_check_never_evaluated_does_not_become_holdable():
    rows = [{"view": "front", "pier": True, "kept": True, "flags": [], "checked": ["full_body"]}] * 12
    h = may_hold(rows)
    assert h == {"full_body": ["front"]}
    assert "shape" not in may_hold([{"view": "front", "pier": True, "kept": True, "flags": []}] * 12)


def test_eligible_counts_follow_the_same_filter_as_may_hold():
    rows = [{"view": "back", "pier": False, "kept": True, "flags": []}, {"view": "front", "pier": True, "kept": True, "flags": []}]
    assert len(eligible(rows, "colour")) == 1 and len(eligible(rows, "face_away")) == 1 and len(eligible(rows, "full_body")) == 2


def _m(tags, faces=(), person=(100, 50, 400, 1300)):
    return {"tags": {"full body": 0.9, **tags}, "faces": list(faces), "person": list(person), "size": [896, 1344]}


def test_synonym_group_is_one_checked_word_not_unchecked():
    r = judge("front", _m({"chain necklace": 0.6}), JUN, "signature")
    assert "thick gold chain necklace" in r["details"]["checked"]
    assert not {"thick gold chain necklace", "chain necklace", "gold chain"} & set(r["details"]["unchecked"] + r["details"]["missing"])


def test_check_takes_holds_only_when_holds_says_so(tmp_path, monkeypatch):
    ms = {"back.png": _m({"facing away": 0.9}), "bad-back.png": _m({"facing away": 0.1}, faces=[0.8])}
    names = {"back.png": tmp_path / "a" / "back.png", "bad-back.png": tmp_path / "b" / "bad-back.png"}
    fake = lambda p: ms[p.name]
    monkeypatch.setattr(sheet_check, "holds", lambda: {"face_away": ["back"]})
    res = sheet_check.check_takes(list(names.values()), JUN, "signature", None, measure=fake)
    assert res[str(names["bad-back.png"])]["held"] and not res[str(names["back.png"])]["held"]
    assert "face_away" in res[str(names["bad-back.png"])]["flags"]
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    assert not sheet_check.check_takes(list(names.values()), JUN, "signature", None, measure=fake)[str(names["bad-back.png"])]["held"]


def _res(view, flags, checked=("a", "b"), missing=(), unchecked=()):
    return {"view": view, "flags": list(flags), "details": {"checked": list(checked), "missing": list(missing), "unchecked": list(unchecked)}}


def test_strip_line_quiet_check_stays_off_the_line(monkeypatch):
    monkeypatch.setattr(sheet_check, "holds", lambda: {"face_away": ["back"]})
    monkeypatch.setattr(sheet_check, "quiet", lambda: ["looking_back"])
    res = {"f": _res("front", []), "t": _res("tqb", ["looking_back"])}
    assert sheet_check.strip_line(res) == "Model ok, colour ok, details 2/2"
    monkeypatch.setattr(sheet_check, "quiet", lambda: [])
    assert sheet_check.strip_line(res) == "Model flagged, colour ok, details 2/2; flagged: three-quarter back looks back"
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    assert sheet_check.strip_line(res).endswith("; all checks are flags only")


def test_strip_line_dedupes_flags_counts_unchecked_and_present_anywhere(monkeypatch):
    monkeypatch.setattr(sheet_check, "holds", lambda: {"x": ["y"]})
    monkeypatch.setattr(sheet_check, "quiet", lambda: [])
    res = {"f": _res("front", ["colour", "ears"], checked=("a", "b"), missing=("a",), unchecked=("c", "d")),
           "s": _res("side", ["colour", "colour"], checked=("a", "c"), unchecked=("d",)),
           "g": _res("front", ["ears"])}
    assert sheet_check.strip_line(res) == ("Model flagged, colour flagged, details 3/3 (1 unchecked); "
                                           "flagged: front colour off, front has animal ears, side colour off")


def test_view_of_accepts_view_prefix_and_explains_a_bad_name():
    assert view_of(Path("x/turn/sheet-fix/tqb-41-pink.png")) == "tqb"
    assert view_of(Path("x/front-41-pink.png")) == "front"
    with pytest.raises(ValueError, match="no view .* in the file name sheet-all.jpg"):
        view_of(Path("x/card/sheet-all.jpg"))


def test_check_takes_keys_by_path_and_uses_median_heights_with_three_views(tmp_path, monkeypatch):
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    boxes = {"front": 1000, "tqf": 1000, "side": 1300}
    paths = [tmp_path / v / "take.png" for v in boxes]
    fake = lambda p: _m({}, person=(0, 0, 300, boxes[p.parent.name]))
    res = sheet_check.check_takes(paths, JUN, "signature", None, measure=fake)
    assert set(res) == {str(p) for p in paths}  # same file name in three folders, no collision
    assert "height" in res[str(paths[2])]["flags"] and "height" not in res[str(paths[0])]["flags"]
    two = sheet_check.check_takes(paths[:2], JUN, "signature", None, measure=fake)
    assert "height" not in two[str(paths[0])]["numbers"]


def test_check_writes_checks_json_beside_takes_and_refuses_repeated_views_for_a_card(tmp_path, monkeypatch):
    import argparse
    monkeypatch.setattr(sheet_check, "measure", lambda p: _m({"facing away": 0.9}))
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    for n in ("front.png", "front-2.png"):
        (tmp_path / n).write_bytes(b"")
    a = argparse.Namespace(takes=[str(tmp_path / "front.png")], design="jun-arakawa:signature", start=None, card=None, out=None, head=False)
    sheet_check.check(a)
    got = json.loads((tmp_path / "checks.json").read_text())
    assert set(got["front.png"]) == {"notes", "numbers", "held"} and got["front.png"]["held"] is False
    a.takes, a.card = [str(tmp_path / "front.png"), str(tmp_path / "front-2.png")], tmp_path
    with pytest.raises(SystemExit, match="one take per view"):
        sheet_check.check(a)


def test_merge_card_checks_replaces_only_the_named_keys(tmp_path):
    p = tmp_path / "checks.json"
    p.write_text(json.dumps({"front.jpg": {"notes": ["old"], "panel": ["Model: x (y)"]}, "side.jpg": {"clip": 2}, "tqb.jpg": {"notes": ["z"]}}))
    sheet_check.merge_card_checks(p, {"front.jpg": {"notes": ["a", "b"]}, "back.jpg": {"notes": ["c"]}, "tqb.jpg": {"notes": None}})
    got = json.loads(p.read_text())
    assert got == {"front.jpg": {"notes": ["a", "b"], "panel": ["Model: x (y)"]}, "side.jpg": {"clip": 2}, "back.jpg": {"notes": ["c"]}}


def _args(takes):
    import argparse
    return argparse.Namespace(takes=[str(t) for t in takes], design="jun-arakawa:signature", start=None, card=None, out=None, head=False)


def test_check_default_out_in_a_card_folder_keeps_panel_notes(tmp_path, monkeypatch):  # I3
    monkeypatch.setattr(sheet_check, "measure", lambda p: _m({"facing away": 0.9}))
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    (tmp_path / "front.png").write_bytes(b"")
    (tmp_path / "checks.json").write_text(json.dumps({"front.png": {"panel": ["Model: no glasses (face)"]}, "pier.jpg": {"clip": 1}}))
    sheet_check.check(_args([tmp_path / "front.png"]))
    got = json.loads((tmp_path / "checks.json").read_text())
    assert got["front.png"]["panel"] == ["Model: no glasses (face)"] and got["pier.jpg"] == {"clip": 1}
    assert set(got["front.png"]) == {"notes", "numbers", "held", "panel"}


def test_card_merge_leaves_quiet_checks_off_the_card_but_the_takes_file_keeps_them(tmp_path, monkeypatch):  # I4
    monkeypatch.setattr(sheet_check, "measure", lambda p: _m({"facing away": 0.1, "full body": 0.01}, faces=[0.8]))
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    monkeypatch.setattr(sheet_check, "quiet", lambda: ["full_body"])
    takes, card = tmp_path / "takes", tmp_path / "card"
    takes.mkdir(), card.mkdir()
    (takes / "back.png").write_bytes(b"")
    (card / "manifest.json").write_text(json.dumps({"files": ["back.jpg"]}))
    a = _args([takes / "back.png"])
    a.card = card
    sheet_check.check(a)
    beside = json.loads((takes / "checks.json").read_text())["back.png"]["notes"]
    on_card = json.loads((card / "checks.json").read_text())["back.jpg"]["notes"]
    assert "cropped, not full body" in beside and "back view is not facing away" in beside
    assert on_card == ["back view is not facing away"]


def test_head_panels_run_face_gender_and_ears_only(tmp_path, monkeypatch, capsys):  # I7
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    monkeypatch.setattr(sheet_check, "quiet", lambda: [])
    ms = {"Neutral": {"tags": {"animal ears": 0.8}, "faces": [], "person": [0, 0, 10, 10], "size": [8, 8]},
          "Polite": {"tags": {"1girl": 0.9}, "faces": [0.9], "person": [0, 0, 10, 50], "size": [8, 8]},
          "Calm": {"tags": {}, "faces": [0.9], "person": [0, 0, 10, 90], "size": [8, 8]}}
    paths = [tmp_path / f"{n}.png" for n in ms]
    res = sheet_check.check_takes(paths, IDE, "work", None, measure=lambda p: ms[p.stem], head=True)
    flags = {Path(k).stem: r["flags"] for k, r in res.items()}
    assert flags == {"Neutral": ["face", "ears"], "Polite": ["gender"], "Calm": []}
    assert all(r["view"] == Path(k).stem and r["details"] == {"checked": [], "missing": [], "unchecked": []} for k, r in res.items())
    assert sheet_check.strip_line(res) == "Model flagged; flagged: Neutral shows no face, Neutral has animal ears, Polite drawn as the wrong gender; all checks are flags only"
    card = tmp_path / "card"
    card.mkdir()
    (card / "manifest.json").write_text(json.dumps({"files": ["Neutral.jpg", "Polite.jpg", "Calm.jpg"]}))
    for p in paths:
        p.write_bytes(b"")
    monkeypatch.setattr(sheet_check, "measure", lambda p: ms[p.stem])
    a = _args(paths)
    a.design, a.card, a.head = "captain-ide:work", card, True
    sheet_check.check(a)
    got = json.loads((card / "checks.json").read_text())
    assert got == {"Neutral.jpg": {"notes": ["no face found", "animal ears drawn, not in the design"]},
                   "Polite.jpg": {"notes": ["reads 1girl, design is masculine"]}}


def test_calibration_counts_only_the_newest_answer_of_a_folder(tmp_path):  # I8
    _card(tmp_path, "rin-sheet-pier", ["front.png"])
    store = {"test--rin-sheet-pier--old": {"verdict": "redo", "at": "2026-12-01T00:00:00"},
             "test--rin-sheet-pier--new": {"verdict": "keep", "at": "2026-12-05T00:00:00"},
             "test--rin-sheet-pier--none": {"verdict": None, "at": "2026-12-09T00:00:00"}}
    assert [(r["view"], r["kept"]) for r in calibration_rows(store, tmp_path)] == [("front", True)]


def test_hidden_from_behind_matches_whole_words_only():  # M6
    from tools.sheet_check import hidden_from_behind
    assert hidden_from_behind("magenta necktie") and hidden_from_behind("gold earrings") and hidden_from_behind("t-shirt")
    assert not hidden_from_behind("hair tie") and not hidden_from_behind("tied hair")
