from pathlib import Path

from narrator.designs import load_designs
from tools.sheet_check import judge, view_of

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
