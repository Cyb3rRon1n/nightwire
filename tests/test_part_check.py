import numpy as np

from tools.inventory import Row
from tools.part_check import cell, colour_side, delta_e, extras


def _canvas():
    return np.full((100, 200, 3), 30, np.uint8)


def test_colour_side_finds_the_half_holding_the_colour():
    im = _canvas()
    im[20:60, 10:60] = (242, 68, 130)
    assert colour_side(im, "#f24482") == ("image-left", 2000)
    im2 = _canvas()
    im2[20:60, 150:190] = (242, 68, 130)
    assert colour_side(im2, "#f24482")[0] == "image-right"


def test_colour_side_needs_enough_pixels():
    im = _canvas()
    im[0:3, 0:3] = (242, 68, 130)
    assert colour_side(im, "#f24482") == (None, 9)


def test_delta_e():
    assert delta_e((10, 10, 10), (10, 10, 10)) == 0
    assert delta_e((0, 0, 0), (255, 255, 255)) > 90


def test_cell_rules():
    assert cell("image-left", "image-left", "front") == "ok"
    assert cell("image-left", "image-right", "front") == "wrong side"
    assert cell("image-left", None, "front") == "missing"
    assert cell("image-right", None, "back") == "not seen"  # a fringe streak may hide from behind: not a fail
    assert cell("image-right", "image-left", "back") == "wrong side"
    assert cell("visible", "image-left", "side") == "ok"
    assert cell("visible", None, "side") == "missing"
    assert cell("hidden", "image-right", "side") == "wrong side"
    assert cell("hidden", None, "side") == "hidden"
    assert cell("both", "image-right", "front") == "ok"


def test_extras_match_tags_to_absent_rows_only():
    rows = [Row("no-kneepads", "bottom", "knee pads (work outfit only)", "both", None, "o", absent=True),
            Row("pants", "bottom", "black cargo pants", "both", None, "m")]
    assert extras({"knee pads": 0.6, "pants": 0.9, "choker": 0.8}, rows) == {"no-kneepads": "knee pads"}
    assert extras({"knee pads": 0.2}, rows) == {}
