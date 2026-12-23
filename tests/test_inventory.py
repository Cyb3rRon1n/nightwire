import json

import pytest

from tools.inventory import Row, expected_side, load, save


def test_front_and_back_flip_the_image_side():
    assert expected_side("right", "front") == "image-left"
    assert expected_side("left", "front") == "image-right"
    assert expected_side("right", "tqf") == "image-left"
    assert expected_side("right", "back") == "image-right"
    assert expected_side("left", "tqb") == "image-left"


def test_profiles_say_visible_or_hidden_from_the_way_the_face_points():
    assert expected_side("right", "side", facing="image-right") == "visible"
    assert expected_side("right", "side", facing="image-left") == "hidden"
    assert expected_side("left", "side", facing="image-left") == "visible"
    assert expected_side("both", "side", facing="image-left") == "visible"
    assert expected_side("right", "side") is None


def test_centre_and_both_need_no_side():
    assert expected_side("centre", "front") is None
    assert expected_side("both", "back") == "both"


def test_save_and_load_round_trip(tmp_path):
    rows = [Row("streak", "hair", "pink section in the fringe", "right", "#e0328c", "main reference")]
    save("rin", "signature", rows, root=tmp_path)
    assert load("rin", "signature", root=tmp_path) == rows


def test_load_rejects_an_unknown_side_naming_the_row(tmp_path):
    f = tmp_path / "rin" / "inventory" / "signature.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"rows": [{"id": "streak", "part": "hair", "item": "x", "side": "up", "colour": None, "source": "x"}]}))
    with pytest.raises(ValueError, match="streak"):
        load("rin", "signature", root=tmp_path)


def test_absent_rows_default_to_false_and_round_trip(tmp_path):
    rows = [Row("kneepads", "bottom", "knee pads (work outfit only)", "both", None, "owner 2026-12-22", absent=True),
            Row("shoes", "feet", "white sneakers", "both", "#f2f4f3", "main reference")]
    save("rin", "signature", rows, root=tmp_path)
    assert load("rin", "signature", root=tmp_path) == rows and rows[1].absent is False


def test_lint_flags_loose_words_a_reviewer_would_guess_from():
    from tools.inventory import lint
    rows = [Row("skin", "face", "very old, extremely pale skin", "centre", None, "lead"),
            Row("crest", "top", "two round crests", "both", "#c9a227", "main reference"),
            Row("lens", "accessory", "small round glasses", "centre", None, "lead: checked against the main picture"),
            Row("hakama", "bottom", "dark grey pleated hakama reaching the ankles", "centre", None, "fresh front"),
            Row("tattoo", "face", "tattoo", "centre", None, "lead", absent=True)]
    out = lint(rows)
    assert [w.split(":")[0] for w in out] == ["skin", "crest"]
    assert "extremely" in out[0] and "very" in out[0] and "round" in out[1]
