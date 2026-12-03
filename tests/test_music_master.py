import numpy as np

from tools.music.master import crossfade, seam

SR = 44100


def _sine(seconds: float, hz: float = 441.0) -> np.ndarray:
    return 0.3 * np.sin(2 * np.pi * hz * np.arange(int(seconds * SR)) / SR)


def test_seam_passes_a_clean_sine_loop():
    x = _sine(4.0)  # 441 Hz: exactly 100 samples a cycle, so a 1 s loop joins in phase
    assert seam(x, SR, 2 * SR)["ok"]


def test_seam_flags_a_step_at_the_join_and_crossfade_fixes_it():
    x = _sine(4.0)
    x[SR:] += 0.4  # a DC step right where the loop starts: an audible click
    assert not seam(x, SR, 2 * SR + 37)["ok"]
    y = _sine(4.0, 300.0)  # out of phase at the join, but a smooth signal
    y[: 2 * SR] *= 0.5     # and quieter before it: the fade must pull the tail toward the head
    faded = crossfade(y, SR, 2 * SR + 37)
    before, after = seam(y, SR, 2 * SR + 37), seam(faded, SR, 2 * SR + 37)
    assert before["jump"] > 2 * before["local"] and after["jump"] <= 2 * after["local"] + 1e-4
