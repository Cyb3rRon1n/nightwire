from PIL import Image

from tools.sets.anime import BOTTOM, TOP, graph, night_sky


def test_night_sky_fills_only_the_transparent_sky():
    im = Image.new("RGBA", (4, 10), (0, 0, 0, 0))
    im.putpixel((1, 5), (200, 100, 50, 255))
    out = night_sky(im)
    assert out.getpixel((1, 5)) == (200, 100, 50)
    assert out.getpixel((0, 0)) == TOP and out.getpixel((0, 9)) == BOTTOM


def test_anime_pass_uses_our_noobai_setup():
    g = graph("view.png", 7)
    assert g["2"]["inputs"]["sampling"] == "v_prediction" and g["4"]["inputs"]["stop_at_clip_layer"] == -2
    assert g["11"]["inputs"]["model"] == ["3", 0] and g["11"]["inputs"]["denoise"] == 0.45
