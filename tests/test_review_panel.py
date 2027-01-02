from pathlib import Path

import pytest

from tools import review_panel
from tools.review_panel import brief, card_notes, held_views, parse_answer, save


@pytest.fixture(autouse=True)
def _briefs_in_tmp(tmp_path, monkeypatch):
    """brief copies pictures into a cache folder: keep the tests out of the real one"""
    monkeypatch.setattr(review_panel, "BRIEFS", tmp_path / "briefs", raising=False)
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(tmp_path / "design"))  # the brief's where.json never hits the real one


def test_brief_is_blind(tmp_path):
    b = brief("model", "jun-arakawa", "signature", {"front": tmp_path / "front.png"}, {"front": ["full body 0.91"]})
    for leak in ("lean", "I lean", "opinions.json", "pier recipe", "INIT"):
        assert leak not in b
    assert str(tmp_path / "front.png") in b and "full body 0.91" in b


def test_continuity_brief_names_one_sided_details():
    b = brief("continuity", "captain-ide", "work", {"side": Path("/x/side.png")}, {})
    assert "armband" in b and "left" in b


def test_acting_brief_carries_the_characters_own_set():
    assert "a smile that stops at the mouth" in brief("acting", "hachi", "signature", {"Neutral": Path("/x/n.png")}, {})


def test_acting_brief_carries_who_they_are_inside_and_others_do_not():
    views = {"Neutral": Path("/x/n.png")}
    assert "Who they are inside" in brief("acting", "hachi", "signature", views, {})
    assert "Who they are inside" not in brief("colour", "hachi", "signature", views, {})


def test_parse_answer_rejects_bad_json_and_unknown_views():
    with pytest.raises(ValueError, match="JSON"):
        parse_answer("looks fine to me", ["front"])
    with pytest.raises(ValueError, match="back"):
        parse_answer('{"front": {"ok": true, "issues": []}, "back": {"ok": true, "issues": []}}', ["front"])
    with pytest.raises(ValueError, match="severity"):
        parse_answer('{"front": {"ok": false, "issues": [{"what": "x", "where": "y", "severity": "big"}]}}', ["front"])


def test_parse_answer_accepts_fenced_block():
    got = parse_answer('Here:\n```json\n{"front": {"ok": true, "issues": []}}\n```', ["front"])
    assert got == {"front": {"ok": True, "issues": []}}


def test_only_identity_and_learned_become_notes_and_holds(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    save("c1", "model", {"front": {"ok": False, "issues": [{"what": "long bangs", "where": "hair", "severity": "identity"}]},
                         "side": {"ok": False, "issues": [{"what": "earring glow", "where": "ear", "severity": "cosmetic"}]}})
    assert card_notes("c1") == {"front": ["Model: long bangs (hair)"]} and held_views("c1") == {"front"}


def test_parse_answer_requires_every_view():
    with pytest.raises(ValueError, match="missing views: back"):
        parse_answer('{"front": {"ok": true, "issues": []}}', ["front", "back"])
    with pytest.raises(ValueError, match="missing"):
        parse_answer("{}", ["front"])


def _panels(tmp_path):
    for n in ("Neutral", "Polite"):
        (tmp_path / f"{n}.png").write_bytes(b"x")
    return tmp_path


def test_cli_save_needs_views_and_rejects_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _panels(tmp_path)
    ans = tmp_path / "a.json"
    ans.write_text('{"Neutral": {"ok": true, "issues": []}}')
    with pytest.raises(SystemExit, match="Polite"):
        review_panel.main(["save", "c", "acting", str(ans), "--views", str(d)])
    with pytest.raises(SystemExit):
        review_panel.main(["save", "c", "acting", str(ans)])
    assert not (tmp_path / "panel").exists()


def test_notes_reach_expression_panel_files(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _panels(tmp_path)
    save("c", "acting", {"Neutral": {"ok": True, "issues": []}, "Polite": {"ok": False, "issues": [
        {"what": "grin", "where": "mouth", "severity": "identity"}]}})
    review_panel.main(["notes", "c", "--card", str(d)])
    import json
    assert json.loads((d / "checks.json").read_text()) == {"Polite.png": {"panel": ["Acting: grin (mouth)"]}}


def test_figure_brief_carries_owner_body_words_and_reference_others_do_not():
    views = {"front": Path("/x/f.png")}
    b = brief("figure", "hachi", "offduty", views, {})
    assert "narrow waist that shows in every outfit" in b and "ed-hachi-92-full.jpg" in b
    assert "Figure words" not in brief("style", "hachi", "offduty", views, {})


def test_figure_brief_falls_back_to_art_direction_words():
    from narrator.designs import load_designs
    who = next(k for k, d in load_designs().items() if d.kind == "character" and not d.figure and d.presentation == "masculine")
    assert "tall, lean idol-model figure" in brief("figure", who, "signature", {"front": Path("/x/f.png")}, {})


def test_brief_cli_reads_checks_json_and_facts_override(tmp_path, capsys):
    d = _panels(tmp_path)
    (d / "checks.json").write_text('{"x/Neutral.png": {"notes": ["no face"], "numbers": {"full body": 0.91}, "held": false}}')
    review_panel.main(["brief", "acting", "hachi:signature", "--views", str(d)])
    out = capsys.readouterr().out
    assert "full body 0.91" in out and "no face" in out
    f = tmp_path / "f.json"
    f.write_text('{"Polite": ["custom fact"]}')
    review_panel.main(["brief", "acting", "hachi:signature", "--views", str(d), "--facts", str(f)])
    out = capsys.readouterr().out
    assert "custom fact" in out and "full body 0.91" not in out


# --- final review fixes (2026-12-21 studio checks) ---
import json


def _two_outfit_card(d):
    d.mkdir(parents=True, exist_ok=True)
    for n in ("signature-front.jpg", "offduty-front.jpg", "sheet-all.jpg", "main-reference.jpg", "pier.jpg"):
        (d / n).write_bytes(b"x")
    (d / "manifest.json").write_text(json.dumps({"files": ["signature-front.jpg", "offduty-front.jpg", "sheet-all.jpg"],
                                                 "compare": [{"label": "ref", "file": "main-reference.jpg"}]}))
    return d


def test_brief_cli_never_shows_panel_notes_or_a_path_inside_the_card(tmp_path, monkeypatch, capsys):  # C1
    monkeypatch.setattr(review_panel, "BRIEFS", tmp_path / "briefs")
    d = _two_outfit_card(tmp_path / "card")
    (d / "checks.json").write_text(json.dumps({"signature-front.jpg": {"notes": ["cropped, not full body"],
                                                                       "panel": ["Acting: grin (mouth)"]}}))
    (d / "judge").write_text("lead says keep")
    review_panel.main(["brief", "model", "jun-arakawa:signature", "--views", str(d)])
    out = capsys.readouterr().out
    assert "cropped, not full body" in out and "grin" not in out
    assert str(d) not in out
    [copies] = list((tmp_path / "briefs").iterdir())
    assert sorted(p.name for p in copies.iterdir()) == ["offduty-front.jpg", "signature-front.jpg"]


def test_nuc_answers_never_become_card_notes_or_holds(tmp_path, monkeypatch):  # I1
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    save("c1", "nuc-model", {"front": {"ok": False, "issues": [{"what": "x", "where": "y", "severity": "identity"}]}})
    assert card_notes("c1") == {} and held_views("c1") == set()


def test_pictures_are_keyed_by_stem_from_the_manifest_files(tmp_path, capsys):  # I2
    d = _two_outfit_card(tmp_path / "card")
    assert set(review_panel._view_files(d)) == {"signature-front", "offduty-front"}
    b = brief("model", "jun-arakawa", "signature", review_panel._view_files(d), {})
    assert "signature-front (front view)" in b and "offduty-front (front view)" in b
    assert "sheet-all" not in b and "- pier" not in b and "- main-reference" not in b
    plain = tmp_path / "plain"
    plain.mkdir()
    for n in ("front.png", "front.jpg"):
        (plain / n).write_bytes(b"x")
    with pytest.raises(ValueError, match="front"):
        review_panel._view_files(plain)


def test_two_outfit_answers_and_notes_stay_apart(tmp_path, monkeypatch):  # I2
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _two_outfit_card(tmp_path / "card")
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps({"signature-front": {"ok": True, "issues": []}, "offduty-front": {"ok": False, "issues": [
        {"what": "no glasses", "where": "face", "severity": "identity"}]}}))
    review_panel.main(["save", "c", "model", str(ans), "--views", str(d)])
    review_panel.main(["notes", "c", "--card", str(d)])
    assert json.loads((d / "checks.json").read_text()) == {"offduty-front.jpg": {"panel": ["Model: no glasses (face)"]}}


def test_notes_replace_only_the_panel_key_so_stale_complaints_leave(tmp_path, monkeypatch):  # I3
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _panels(tmp_path)
    (d / "checks.json").write_text(json.dumps({"Polite.png": {"notes": ["no face"], "numbers": {"face": 0.1}}}))
    save("c", "acting", {"Neutral": {"ok": True, "issues": []}, "Polite": {"ok": False, "issues": [
        {"what": "grin", "where": "mouth", "severity": "identity"}]}})
    review_panel.main(["notes", "c", "--card", str(d)])
    assert json.loads((d / "checks.json").read_text())["Polite.png"]["panel"] == ["Acting: grin (mouth)"]
    save("c", "acting", {"Neutral": {"ok": True, "issues": []}, "Polite": {"ok": True, "issues": []}})  # retake passed
    review_panel.main(["notes", "c", "--card", str(d)])
    assert json.loads((d / "checks.json").read_text()) == {"Polite.png": {"notes": ["no face"], "numbers": {"face": 0.1}}}


def test_save_stamps_each_answer_and_readers_take_the_old_flat_shape(tmp_path, monkeypatch):  # I9
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    save("c1", "model", {"front": {"ok": True, "issues": []}})
    stored = json.loads((tmp_path / "c1.json").read_text())["model"]
    assert set(stored) == {"at", "answer"} and stored["answer"] == {"front": {"ok": True, "issues": []}} and stored["at"] > "2026"
    (tmp_path / "old.json").write_text(json.dumps({"acting": {"Polite": {"ok": False, "issues": [
        {"what": "grin", "where": "mouth", "severity": "learned"}]}}}))
    assert card_notes("old") == {"Polite": ["Acting: grin (mouth)"]}


def test_parse_answer_rejects_ok_true_with_a_holding_issue():  # M1
    with pytest.raises(ValueError, match="ok true but lists an identity/learned issue"):
        parse_answer('{"front": {"ok": true, "issues": [{"what": "x", "where": "y", "severity": "identity"}]}}', ["front"])
    assert parse_answer('{"front": {"ok": true, "issues": [{"what": "x", "where": "y", "severity": "cosmetic"}]}}', ["front"])


def test_part_brief_lists_each_item_per_view_with_code_given_sides():
    from tools.inventory import Row
    from tools.review_panel import part_brief
    rows = [Row("undercut", "hair", "shaved grey-blue undercut", "right", "#6a767b", "m"),
            Row("pants", "bottom", "black cargo pants", "both", None, "m"),
            Row("no-second-streak", "hair", "a second coloured streak", "left", None, "o", absent=True)]
    crops = {"front": {"head": Path("/x/front-head.png")}, "back": {"head": Path("/x/back-head.png")}}
    expect = {"front": {"undercut": "image-left", "pants": "both"}, "back": {"undercut": "image-right", "pants": "both"}}
    b = part_brief("hair", "rin-kageyama", "signature", crops, rows, expect, Path("/x/ref.png"))
    assert b.count("[undercut] should be") == 2 and "on the LEFT of the picture" in b and "on the RIGHT of the picture" in b
    assert "must NOT appear: a second coloured streak" in b and "[pants]" not in b and "- black cargo pants" in b.split("checked by the other checkers")[1]
    assert "character's left" not in b and "character's right" not in b
    assert "/x/front-head.png" in b and "/x/ref.png" in b and '"ok"' in b


def test_far_side_and_back_items_may_be_hidden():
    from tools.review_panel import may_hide
    assert may_hide("tqf", "image-left", "image-left") == "image-left-maybe"
    assert may_hide("tqf", "image-right", "image-left") == "image-right"
    assert may_hide("tqb", "image-left", "image-right") == "image-left-maybe"
    assert may_hide("tqb", "image-right", "image-right") == "image-right"
    assert may_hide("back", "image-right", None) == "image-right-maybe"
    assert may_hide("front", "image-left", None) == "image-left" and may_hide("side", "visible", "image-left") == "visible"


def test_retouch_brief_shows_each_fixed_spot_and_never_the_before(tmp_path):
    from PIL import Image
    from tools.review_panel import retouch_brief
    v = tmp_path / "front.png"
    Image.new("RGB", (400, 600), (20, 30, 40)).save(v)
    text = retouch_brief("Hoshikawa Tadamori", {"front": v}, {"front": [[100, 100, 140, 130]]}, tmp_path / "crops")
    crops = sorted((tmp_path / "crops").iterdir())
    assert [c.name for c in crops] == ["front-1.png"]
    assert Image.open(crops[0]).width >= 384  # small spots are enlarged so the seam can be seen
    assert str(crops[0]) in text and str(v) in text
    assert "before" not in text.lower() and "lean" not in text.lower()


def test_save_cli_accepts_the_retouch_inspector(tmp_path, monkeypatch):
    import json as _json
    import tools.review_panel as rp
    monkeypatch.setattr(rp, "PANEL_DIR", tmp_path / "panel")
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "front.png").write_bytes(b"x")
    (tmp_path / "v" / "back.png").write_bytes(b"x")  # not fixed, so not in the answer
    ans = tmp_path / "a.json"
    ans.write_text(_json.dumps({"front": {"ok": True, "issues": []}}))
    rp.main(["save", "c", "retouch", str(ans), "--views", str(tmp_path / "v")])
    assert "retouch" in _json.loads((tmp_path / "panel" / "c.json").read_text())


def test_briefs_wait_for_a_clean_measured_check(tmp_path, capsys):
    import json
    (tmp_path / "front.png").write_bytes(b"x")
    (tmp_path / "checks.json").write_text(json.dumps({"front.png": {"parts": ["red lining: should not be there"]}}))
    with pytest.raises(SystemExit) as e:
        review_panel.main(["brief", "model", "hoshikawa-tadamori:signature", "--views", str(tmp_path)])
    assert "red lining" in str(e.value)
    assert review_panel.measured_problems(tmp_path) == ["front: red lining: should not be there"]
    (tmp_path / "checks.json").write_text(json.dumps({"front.png": {"parts": []}}))
    assert review_panel.measured_problems(tmp_path) == []


def test_partbrief_refuses_pictures_it_cannot_cut(tmp_path):
    """The part cutter knows only body views; a head or expression picture was dropped without a word, and save then
    rejected all six answers for the views they never saw (Tadamori heads, 2026-12-24)."""
    d = tmp_path / "v"
    d.mkdir()
    for n in ("front", "expr-neutral"):
        (d / f"{n}.png").write_bytes(b"x")
    with pytest.raises(SystemExit, match="expr-neutral"):
        review_panel.main(["partbrief", "hair", "hoshikawa-tadamori:signature", "--views", str(d), "--anyway", "test"])


def test_style_brief_shows_the_kept_sheet_once_the_fresh_set_passed(tmp_path, monkeypatch):
    dd = tmp_path / "dd"
    monkeypatch.setattr(review_panel, "DESIGN", dd)
    assert "the look to match" not in brief("style", "hachi", "signature", {"front": Path("/x/f.png")}, {})
    sig = dd / "hachi" / "wardrobe" / "signature"
    sig.mkdir(parents=True)
    for n in ("turnaround", "portrait", "expressions", "props"):
        (sig / f"{n}.png").write_bytes(n.encode())
    from tools.review.producers import sheet_set_id
    (sig / "checked").write_text(sheet_set_id("hachi", "signature", sig))
    assert "the look to match" not in brief("style", "hachi", "signature", {"front": Path("/x/f.png")}, {})  # no fresh.json yet
    (dd / "hachi" / "fresh.json").write_text("{}")
    b = brief("style", "hachi", "signature", {"front": Path("/x/f.png")}, {})
    assert f"kept sheet (passed and installed for this outfit; the look to match): {sig / 'turnaround.png'}" in b and "whole set" in b
    assert "the look to match" not in brief("model", "hachi", "signature", {"front": Path("/x/f.png")}, {})


def test_another_outfit_matches_its_own_sheet_once_checked_after_the_fresh_start(tmp_path, monkeypatch):
    import os
    dd = tmp_path / "dd"
    monkeypatch.setattr(review_panel, "DESIGN", dd)
    work = dd / "hachi" / "wardrobe" / "work"
    work.mkdir(parents=True)
    for n in ("turnaround", "portrait", "expressions", "props"):
        (work / f"{n}.png").write_bytes(n.encode())
    from tools.review.producers import sheet_set_id
    (work / "checked").write_text(sheet_set_id("hachi", "work", work))
    assert review_panel.kept_look("hachi", "work") == work / "turnaround.png"
    os.utime(work / "checked", (review_panel.FRESH_START - 86400,) * 2)  # checked before the fresh start: retired
    assert review_panel.kept_look("hachi", "work") is None


def test_a_first_head_set_matches_its_outfit_body_sheet_once_the_body_gate_passed(tmp_path, monkeypatch):
    dd = tmp_path / "dd"
    monkeypatch.setattr(review_panel, "DESIGN", dd)
    off = dd / "hachi" / "wardrobe" / "offduty"
    off.mkdir(parents=True)
    (off / "turnaround.png").write_bytes(b"t")  # body sheet installed; heads not drawn yet, so no checked mark
    assert review_panel.kept_look("hachi", "offduty") is None
    (dd / "hachi" / "fresh.json").write_text('{"panel": ["hachi:work"]}')
    assert review_panel.kept_look("hachi", "offduty") is None  # this outfit's body gate has not passed
    (dd / "hachi" / "fresh.json").write_text('{"panel": ["hachi:work", "hachi:offduty"]}')
    assert review_panel.kept_look("hachi", "offduty") == off / "turnaround.png"


def test_a_whole_set_style_hold_needs_two_of_three_sittings(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    drift = {"what": "heavier lines than the kept sheet", "where": "whole set", "severity": "learned"}
    clean = {"front": {"ok": True, "issues": []}}
    save("c1", "style", {"front": {"ok": False, "issues": [drift]}})
    for s in (2, 3):
        save("c1", "style", clean, s)
    assert held_views("c1") == set()
    save("c2", "style", {"front": {"ok": False, "issues": [drift]}})
    save("c2", "style", {"front": {"ok": False, "issues": [drift]}}, 2)
    save("c2", "style", clean, 3)
    assert held_views("c2") == {"front"}


def test_a_finish_problem_blocks_the_brief(tmp_path):
    d = tmp_path / "v"
    d.mkdir()
    (d / "front.png").write_bytes(b"x")
    (d / "checks.json").write_text('{"front.png": {"finish": ["whole set: lines 1.9x crisper than the kept sheet"]}}')
    assert review_panel.measured_problems(d) == ["front: whole set: lines 1.9x crisper than the kept sheet"]
    with pytest.raises(SystemExit, match="measured check"):
        review_panel.main(["brief", "style", "hachi:signature", "--views", str(d)])


def test_locked_details_tagged_with_an_outfit_stay_out_of_other_outfits_briefs():
    from types import SimpleNamespace
    d = SimpleNamespace(identity=["scar over his right eye"],
                        look_logic=["Locked details (work): one armband, on his left upper arm only", "Locked details: glasses always on"])
    assert review_panel._locked(d, "work") == d.look_logic
    assert review_panel._locked(d, "offduty") == ["Locked details: glasses always on"]
    assert review_panel._sides(d, "offduty") == ["scar over his right eye"]
    assert len(review_panel._sides(d, "work")) == 2


def test_accessories_checker_sees_the_whole_body():
    """A hip pouch or cuff trim is an accessory too: the checker must get more than the head crop."""
    from tools.review_panel import PART_REVIEWERS, SHOWN_IN
    keys = {k for p in PART_REVIEWERS["accessories"] for k in SHOWN_IN[p]}
    assert {"head", "top", "bottom", "feet"} <= keys
    assert {k for p in PART_REVIEWERS["hair"] for k in SHOWN_IN[p]} == {"head"}


def test_part_brief_names_the_other_checkers_items(monkeypatch):
    """Items on another checker's list must not come back as 'extra' (Hachi's midriff straps, 2026-12-27)."""
    from types import SimpleNamespace as NS
    from tools import review_panel
    monkeypatch.setattr(review_panel, "load_designs", lambda: {"x": NS(name="X")})
    rows = [NS(id="pouch", part="accessory", item="hip pouch", absent=False, colour=None, side="left"),
            NS(id="harness", part="top", item="thin black side straps", absent=False, colour=None, side="centre"),
            NS(id="no-hat", part="accessory", item="hats", absent=True, colour=None, side="both")]
    text = review_panel.part_brief("accessories", "x", "signature", {}, rows, {}, None)
    assert "- thin black side straps" in text.split("checked by the other checkers")[1]
    assert "[harness]" not in text


def test_whole_view_briefs_get_code_given_sides_per_view():
    """Continuity and Colour asked for Hachi's pouch strip in a tqb where the arm hides the far hip (2026-12-28):
    the part checkers had the 'or hidden' note, the whole-view reviewers had none."""
    from tools.inventory import Row
    from tools.review_panel import view_sides
    rows = [Row("pouch", "accessory", "hip pouch with a magenta strip", "left", None, "m"),
            Row("skirt", "bottom", "black skirt", "both", None, "m"),
            Row("no-pink", "accessory", "pink anywhere else", "both", None, "m", absent=True)]
    w = view_sides(rows, ["front", "tqb", "side"], {"tqb": "image-right", "side": "image-left"})
    assert w["front"] == ["[pouch] hip pouch with a magenta strip: should be on the RIGHT of the picture"]
    assert w["tqb"] == ["[pouch] hip pouch with a magenta strip: should be on the LEFT of the picture, or hidden from this angle"]
    assert w["side"] == ["[pouch] hip pouch with a magenta strip: should be visible in this view"]
    b = brief("continuity", "hachi", "signature", {"tqb": Path("/x/tqb.png")}, {}, where={"tqb": w["tqb"]})
    assert "or hidden from this angle" in b and "worked out by code" in b
    m = brief("model", "hachi", "signature", {"tqb": Path("/x/tqb.png"), "front": Path("/x/front.png")}, {},
              where={"tqb": w["tqb"], "front": w["front"]})
    assert "or hidden from this angle" in m and "can hide" in m  # Model judges "nothing lost": it needs the hiding notes
    assert "on the RIGHT of the picture" not in m  # but not the plain side lines: sides are Continuity's job
