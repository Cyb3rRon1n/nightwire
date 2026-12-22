from pathlib import Path

from narrator.designs import load_designs
import json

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
    assert res["bad-back.png"]["held"] and not res["back.png"]["held"]
    assert "face_away" in res["bad-back.png"]["flags"]
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    assert not sheet_check.check_takes(list(names.values()), JUN, "signature", None, measure=fake)["bad-back.png"]["held"]


def test_strip_line_exact_and_flags_only_suffix(monkeypatch):
    d = {"checked": ["a", "b"], "missing": [], "unchecked": []}
    res = {"front.png": {"view": "front", "flags": [], "details": d}, "tqb.png": {"view": "tqb", "flags": ["looking_back"], "details": d}}
    monkeypatch.setattr(sheet_check, "holds", lambda: {"face_away": ["back"]})
    assert sheet_check.strip_line(res) == "Model ok, colour ok, details 2/2; flagged: tqb looks back"
    monkeypatch.setattr(sheet_check, "holds", lambda: {})
    assert sheet_check.strip_line(res).endswith("; all checks are flags only")


def test_strip_line_counts_unchecked_and_colour(monkeypatch):
    monkeypatch.setattr(sheet_check, "holds", lambda: {"x": ["y"]})
    res = {"f.png": {"view": "front", "flags": ["colour", "ears", "gender"], "details": {"checked": ["a"], "missing": ["a"], "unchecked": ["b", "c"]}}}
    assert sheet_check.strip_line(res) == ("Model 2 flags, colour 1 flag, details 0/1 (2 unchecked); "
                                           "flagged: front colour off, front has animal ears, front drawn as the wrong gender")


def test_merge_card_checks_keeps_other_keys_and_skips_duplicates(tmp_path):
    (tmp_path / "checks.json").write_text(json.dumps({"front.jpg": {"notes": ["a"], "clip": 1}, "side.jpg": {"clip": 2}}))
    sheet_check.merge_card_checks(tmp_path, {"front.jpg": ["a", "b"], "back.jpg": ["c"]})
    got = json.loads((tmp_path / "checks.json").read_text())
    assert got["front.jpg"] == {"notes": ["a", "b"], "clip": 1} and got["side.jpg"] == {"clip": 2} and got["back.jpg"] == {"notes": ["c"]}
