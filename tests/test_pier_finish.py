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
