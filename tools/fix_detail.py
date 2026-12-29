"""Make one small locked detail (a sleeve end, a badge) the same in every sheet view, and check it.

Words alone flip small details between extremes (Hachi's wrists: bell sleeves one round, strap cuffs the next), so
the sheet step fixes them by hand on the views the owner liked (docs/character-pipeline.md, step 5).

    python -m tools.fix_detail cuff IMAGE --out OUT.png --box X0,Y0,X1,Y1[:FLARE] [--box ...]
        [--edge R,G,B] [--prompt "..."] [--denoise 0.7]
        Paint a rough sleeve end (dark, flaring by FLARE px, one bright edge line), then redraw each box with
        tools.fix_area so it takes on the picture's shine and line. 0.5 stays flat and pasted, 0.8 loses the shape.
    python -m tools.fix_detail erase IMAGE --out OUT.png --box X0,Y0,X1,Y1 [--box ...] [--hue pink]
        Darken one colour inside the boxes (a badge or patch the design forbids). No GPU.
    python -m tools.fix_detail strip OUT.jpg --band Y0,Y1 IMAGE...
        The same horizontal band of every view, one under another, to compare a detail at a glance.

Boxes are in the image's own pixels: read them off a grid (`strip` output or any crop with coordinates).
"""

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation

CUFF_PROMPT = ("shiny black leather jacket sleeve end, glossy highlights, slightly flared cuff, "
               "(thin glowing magenta piping along the cuff edge:1.2), anime screenshot, soft cel shading, dark night")
CUFF_NEGATIVE = "bracelet, strap, buckle, ribbon, white cuff, matte, flat"
HUES = {"pink": ((175, 255), (0, 10)), "gold": ((20, 45),)}  # PIL HSV hue (0-255) ranges; pink/magenta wraps around red; gold also hits skin, keep boxes off it


def parse_box(text: str) -> tuple[tuple[int, int, int, int], int]:
    box, _, flare = text.partition(":")
    x0, y0, x1, y1 = (int(v) for v in box.split(","))
    return (x0, y0, x1, y1), int(flare or 0)


def sleeve_shape(box: tuple[int, int, int, int], flare: int) -> list[tuple[int, int]]:
    """Trapezoid: the sleeve's width at the top, FLARE px wider each side at the cuff edge."""
    x0, y0, x1, y1 = box
    return [(x0, y0), (x1, y0), (x1 + flare, y1), (x0 - flare, y1)]


def redraw_shape(box: tuple[int, int, int, int], flare: int, margin: int = 40) -> list[tuple[int, int]]:
    """The fix_area mask: the painted sleeve plus a margin, so the redraw can blend into the arm and air around it."""
    x0, y0, x1, y1 = box
    return [(x0 - flare - margin, y0 - 30), (x1 + flare + margin, y0 - 30),
            (x1 + flare + margin + 5, y1 + 30), (x0 - flare - margin - 5, y1 + 30)]


def paint_cuff(im: Image.Image, box, flare: int, edge=(255, 50, 210)) -> Image.Image:
    im = im.convert("RGB").copy()
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = box
    d.polygon(sleeve_shape(box, flare), fill=(14, 16, 24))
    d.line([(x0 + (x1 - x0) * .25, y0 + 8), (x0 + (x1 - x0) * .3, y1 - 20)], fill=(40, 90, 110), width=10)  # a gloss streak
    d.line([(x0 - flare, y1 - 6), (x1 + flare, y1 - 6)], fill=edge, width=9)
    return im


def hue_mask(im: Image.Image, hue: str, boxes) -> np.ndarray:
    hsv = np.asarray(im.convert("HSV")).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    on = np.zeros(h.shape, bool)
    for lo, hi in HUES[hue]:
        on |= (h >= lo) & (h <= hi)
    on &= (s > 50) & (v > 35)
    zone = np.zeros(h.shape, bool)
    for x0, y0, x1, y1 in boxes:
        zone[y0:y1, x0:x1] = True
    return binary_dilation(on & zone, iterations=6)  # takes the glow rim with it


def erase(im: Image.Image, boxes, hue: str = "pink") -> Image.Image:
    m = hue_mask(im, hue, boxes)
    hsv = np.asarray(im.convert("HSV")).astype(float)
    hsv[..., 1] = np.where(m, hsv[..., 1] * .15, hsv[..., 1])
    hsv[..., 2] = np.where(m, np.minimum(hsv[..., 2], hsv[..., 2] * .3 + 8), hsv[..., 2])
    dark = Image.fromarray(hsv.astype("uint8"), "HSV").convert("RGB")
    return Image.composite(dark, im.convert("RGB"), Image.fromarray((m * 255).astype("uint8")))  # every other pixel stays exact


def strip(paths, band, out: Path, width: int = 900) -> None:
    rows = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        c = im.crop((0, band[0], im.width, band[1]))
        rows.append(c.resize((width, round(width * c.height / c.width))))
    sheet = Image.new("RGB", (width, sum(r.height + 6 for r in rows)))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 6
    sheet.save(out, quality=88)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cuff")
    c.add_argument("image", type=Path); c.add_argument("--out", type=Path, required=True)
    c.add_argument("--box", action="append", required=True)
    c.add_argument("--edge", default="255,50,210"); c.add_argument("--prompt", default=CUFF_PROMPT)
    c.add_argument("--negative", default=CUFF_NEGATIVE); c.add_argument("--denoise", type=float, default=0.7)
    e = sub.add_parser("erase")
    e.add_argument("image", type=Path); e.add_argument("--out", type=Path, required=True)
    e.add_argument("--box", action="append", required=True); e.add_argument("--hue", default="pink", choices=HUES)
    s = sub.add_parser("strip")
    s.add_argument("out", type=Path); s.add_argument("--band", required=True); s.add_argument("images", nargs="+", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "strip":
        strip(a.images, tuple(int(v) for v in a.band.split(",")), a.out)
    elif a.cmd == "erase":
        erase(Image.open(a.image), [parse_box(b)[0] for b in a.box], a.hue).save(a.out)
    else:
        boxes = [parse_box(b) for b in a.box]
        edge = tuple(int(v) for v in a.edge.split(","))
        im = Image.open(a.image)
        for box, flare in boxes:
            im = paint_cuff(im, box, flare, edge)
        cur = a.out.with_name(a.out.stem + "-paint.png")
        im.save(cur)
        for i, (box, flare) in enumerate(boxes, 1):
            nxt = a.out if i == len(boxes) else a.out.with_name(f"{a.out.stem}-{i}.png")
            shape = [f"{x},{y}" for x, y in redraw_shape(box, flare)]
            subprocess.run([sys.executable, "-m", "tools.fix_area", str(cur), "--shape", *shape, "--prompt", a.prompt,
                            "--negative", a.negative, "--denoise", str(a.denoise), "--out", str(nxt)], check=True)
            cur = nxt
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
