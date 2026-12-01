from tools.outfit_check import colour_swaps, forbidden


def test_a_garment_in_another_colour_than_the_turnaround_is_flagged():
    sheet = {"black jacket": 0.8, "black pants": 0.7, "gold chain": 0.9}
    assert colour_swaps(sheet, {"brown jacket": 0.68, "black pants": 0.6}) == ["brown jacket (0.68), sheet has black jacket"]


def test_the_right_colour_also_present_or_a_faint_tag_is_not_a_swap():
    sheet = {"black jacket": 0.8}
    assert colour_swaps(sheet, {"brown jacket": 0.5, "black jacket": 0.6}) == []
    assert colour_swaps(sheet, {"brown jacket": 0.2}) == []
    assert colour_swaps({"black jacket": 0.4}, {"brown jacket": 0.9}) == []  # the sheet itself isn't sure


def test_coloured_garments_the_negative_forbids_are_flagged_and_weights_are_read():
    assert forbidden("(white apron:1.2), glasses, respirator", {"white apron": 0.77, "glasses": 0.9}) == \
        ["white apron (0.77) is in the negative"]


def test_two_word_colours_split_before_one_word_ones():
    assert colour_swaps({"dark blue jacket": 0.9}, {"blue jacket": 0.8}) == ["blue jacket (0.80), sheet has dark blue jacket"]
