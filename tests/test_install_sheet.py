from PIL import Image

from tools.install_sheet import NAMES, PANEL, fit, install


def test_fit_centre_crops_to_size():
    im = Image.new("RGB", (2688, 4032))
    assert fit(im, PANEL).size == PANEL


def test_install_backs_up_and_writes_the_set(tmp_path):
    F = tmp_path / "hachi" / "wardrobe" / "signature"
    F.mkdir(parents=True)
    (F / "turnaround.png").write_bytes(b"old")
    for s in ("portrait", "expressions", "props"):
        Image.new("RGB", (8, 8)).save(F / f"{s}.png")
    views = {}
    for i, k in enumerate(NAMES):
        views[k] = tmp_path / f"{k}.png"
        Image.new("RGB", (2688, 4032), (i * 40, 0, 0)).save(views[k])
    install("hachi", "signature", views, "2026-12-20", tmp_path)
    assert (F / "before/2026-12-20/turnaround.png").read_bytes() == b"old"
    assert Image.open(F / "turnaround.png").size == (PANEL[0] * 3, PANEL[1])
    assert Image.open(F / "turnaround.png").getpixel((PANEL[0] + 5, 5)) == (80, 0, 0)  # middle panel = side
    assert (F / "sheet/tqb.png").exists() and (F / "angles/back.png").exists() and (F / "views.png").exists()
    assert (F / "checked").read_text().startswith("sheet--hachi--signature--")
