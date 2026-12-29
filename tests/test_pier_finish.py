import numpy as np

from tools.pier_finish import finish


def test_rim_lights_the_figure_edge_and_leaves_the_background():
    a = np.zeros((120, 120, 3), np.uint8)
    a[:] = (120, 110, 30)            # teal background (BGR), touches the border
    a[20:100, 40:100] = (60, 60, 60)  # grey figure
    out = finish(a, thin=0, rim=0.6)
    assert (out[60, 44].astype(int) - a[60, 44]).sum() > 30   # just inside the left edge: lit
    assert (out[60, 90] == a[60, 90]).all()                    # deep inside: untouched
    assert (out[5, 5] == a[5, 5]).all()                        # background: untouched


def test_dark_teal_cloth_touching_the_edge_is_not_background():
    # Ide's navy jacket (hue 102-105, sat 64-79) passed the background test and got rim speckles inside (2026-12-27)
    a = np.zeros((120, 120, 3), np.uint8)
    a[:] = (88, 82, 46)               # the sheet's teal background (BGR, sat ~122)
    a[20:100, 40:70] = (68, 60, 48)   # navy jacket, touching the background on the left
    a[20:100, 70:100] = (60, 60, 60)  # grey sweater beside it
    out = finish(a, thin=0, rim=0.6)
    assert (out[60, 74] == a[60, 74]).all()                    # sweater next to the jacket: not a silhouette edge
    assert (out[60, 44].astype(int) - a[60, 44]).sum() > 30   # the jacket's real outer edge: lit
