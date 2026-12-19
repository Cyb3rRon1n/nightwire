import cv2
import numpy as np

from tools.loop_still.__main__ import parse


def test_portrait_preset_turns_the_street_off_and_her_idle_and_blinks_on(tmp_path):
    still = tmp_path / "rin.png"
    cv2.imwrite(str(still), np.zeros((120, 88, 3), np.uint8))
    o = parse([str(still), "--preset", "portrait"])
    assert (o.rain, o.lights, o.car, o.wet, o.splashes) == ("none", False, False, False, 0)
    assert o.idle and o.blink and o.size == "88x120" and o.seconds == 12


def test_a_flag_still_wins_over_the_portrait_preset_and_other_presets_are_untouched(tmp_path):
    still = tmp_path / "rin.png"
    cv2.imwrite(str(still), np.zeros((120, 88, 3), np.uint8))
    assert parse([str(still), "--preset", "portrait", "--seconds", "8"]).seconds == 8
    o = parse([str(still), "--preset", "night"])
    assert o.rain == "heavy" and o.size == "1920x1338"
