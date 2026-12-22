from tools.parts import bands, facing


def test_bands_run_top_to_bottom_inside_the_image():
    b = bands((400, 100, 800, 1900), (520, 100, 680, 300), (1200, 2000))
    assert list(b) == ["head", "top", "bottom", "feet"]
    assert b["head"][1] < b["top"][1] < b["bottom"][1] < b["feet"][1]
    for x0, y0, x1, y1 in b.values():
        assert 0 <= x0 < x1 <= 1200 and 0 <= y0 < y1 <= 2000


def test_head_band_holds_the_head_box():
    head = (520, 100, 680, 300)
    x0, y0, x1, y1 = bands((400, 100, 800, 1900), head, (1200, 2000))["head"]
    assert x0 <= head[0] and y0 <= head[1] and x1 >= head[2] and y1 >= head[3]


def test_no_head_box_falls_back_to_the_top_of_the_person():
    b = bands((400, 100, 800, 1900), None, (1200, 2000))
    assert b["head"][1] == 100 and b["head"][3] < b["top"][3]


def test_facing_reads_the_head_offset():
    person = (400, 100, 800, 1900)
    assert facing((470, 100, 610, 300), person) == "image-left"
    assert facing((590, 100, 730, 300), person) == "image-right"
    assert facing((530, 100, 670, 300), person) == "front"
