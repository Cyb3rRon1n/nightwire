import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "photo_first"))
import lora_data  # noqa: E402


def test_hit_overlap_and_miss():
    boxes = [(100, 100, 200, 200, "chest too big")]
    assert lora_data.hit(boxes, (150, 150, 400, 400)) == "chest too big"
    assert lora_data.hit(boxes, (200, 0, 300, 100)) is None  # touching edges is not an overlap
    assert lora_data.hit([], (0, 0, 10, 10)) is None


def test_strip_offsets():
    # headangles.png = the five 1024-wide singles side by side, in HEAD_ANGLES order (design_studio join_strip)
    slots = lora_data.strip_slots([1024] * 5, 1024)
    box = [(1100, 300, 1500, 600, "smile too wide")]
    assert [lora_data.hit(box, s) for s in slots] == [None, "smile too wide", None, None, None]
    assert lora_data.strip_slots([832, 832], 1216) == [(0, 0, 832, 1216), (832, 0, 1664, 1216)]


def test_my_exclusions_match_a_panel_or_everything_under_it():
    mine = {"work/turnaround/front": "pale skin", "signature/portrait": "wrong coat", "still/rin-alley": "old look"}
    assert lora_data.left_out("work/turnaround/front", mine) == "pale skin"
    assert lora_data.left_out("work/turnaround/side", mine) is None
    assert lora_data.left_out("signature/portrait/head0", mine) == "wrong coat"  # its head crops go too
    assert lora_data.left_out("signature/portraits", mine) is None and lora_data.left_out("x", {}) is None


def test_touching_turnaround_figures_go_in_whole_under_an_honest_caption():
    three = [(0, 0, 10, 50), (20, 0, 30, 50), (40, 0, 50, 50)]
    assert [n for n, *_ in lora_data.turnaround_cuts(three, (60, 50))] == ["front", "side", "back"]
    ((name, view, box),) = lora_data.turnaround_cuts(three[:2], (60, 50))
    assert name == "sheet" and "multiple views" in view and box == (0, 0, 60, 50)


def test_stills_skip_places_establishing_shots_unkept_and_repeats():
    keep, places, seen = {"ed-mama-sato-81", "wall-mama-satos-izakaya-alternate", "ed-mama-sato-establishing"}, ["mama-satos-izakaya"], set()
    assert lora_data.still_ok("ed-mama-sato-81", keep, places, seen)
    assert not lora_data.still_ok("ed-mama-sato-81", keep, places, seen)  # the second library folder holds it too
    assert not lora_data.still_ok("wall-mama-satos-izakaya-alternate", keep, places, seen)
    assert not lora_data.still_ok("ed-mama-sato-establishing", keep, places, seen)
    assert not lora_data.still_ok("ed-mama-sato-99", keep, places, seen)
