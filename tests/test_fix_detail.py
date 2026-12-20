from PIL import Image

from tools.fix_detail import erase, paint_cuff, parse_box, redraw_shape, sleeve_shape


def test_box_and_shapes():
    box, flare = parse_box("100,200,140,260:10")
    assert box == (100, 200, 140, 260) and flare == 10
    assert sleeve_shape(box, flare) == [(100, 200), (140, 200), (150, 260), (90, 260)]
    xs = [x for x, _ in redraw_shape(box, flare)]
    assert min(xs) < 90 and max(xs) > 150  # the redraw mask covers the whole painted flare
    assert parse_box("1,2,3,4")[1] == 0


def test_paint_cuff_draws_the_edge_line():
    im = paint_cuff(Image.new("RGB", (300, 300), (0, 0, 0)), (100, 100, 160, 200), 10)
    assert im.getpixel((130, 194)) == (255, 50, 210)  # the bright edge at the cuff
    assert im.getpixel((150, 150)) == (14, 16, 24)    # the dark sleeve


def test_erase_only_darkens_pink_inside_the_box():
    im = Image.new("RGB", (100, 50), (255, 40, 200))
    out = erase(im, [(0, 0, 40, 50)])
    r, g, b = out.getpixel((10, 25))
    assert max(r, g, b) < 100                         # pink inside the box went dark
    assert out.getpixel((90, 25)) == (255, 40, 200)   # outside it is untouched
