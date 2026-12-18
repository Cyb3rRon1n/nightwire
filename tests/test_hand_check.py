from tools.hand_check import around, merge


def test_one_box_per_hand():
    whole, cut, other = (100, 100, 200, 200), (150, 100, 200, 200), (400, 100, 460, 160)
    assert merge([(cut, 0.5), (whole, 0.8), (other, 0.6)]) == [whole, other]


def test_two_hands_that_touch_stay_two():
    assert len(merge([((0, 0, 100, 100), 0.8), ((90, 0, 190, 100), 0.7)])) == 2


def test_crop_stays_inside_the_picture():
    assert around((0, 0, 40, 20), 2, (50, 50)) == (0, 0, 50, 50)
