"""The last layer over a story picture, and the camera before it. The owner, 2026-12-31: "the images need that final layer or overlap to make
everything blend and feel like one piece", and first person should "feel like movie scenes".

What anime studios do in their photography stage and film compositors at the end: the light of the place spills over the edges of people
(light wrap, learn.foundry.com/NUKE LightWrap), glow, black no darker than the air of the place, one falloff of light and one grain over
everything. Pillow only: the game server has no numpy."""

import io
import math
from functools import cache

WIDE = (1344, 768)
DIM = 28  # a place darker than this is lifted a little (0-255): only Hachi's pier, 18; the others are 28 to 57
WARM, COOL = 0.42, 0.18  # how far the light of the place colours people: lanterns warm a face, but as much teal or green looks ill


def _open(png: bytes):
    from PIL import Image  # only here: the picture tools must import without it
    return Image.open(io.BytesIO(png)).convert("RGB")


def _png(im) -> bytes:
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def plate(art: bytes, turn: int = 0, near: bool = False) -> bytes:
    """The place as a camera sees it from where the player stands. The whole painting behind everybody, every time, is a stage set: near
    somebody the camera is closer and the background soft, and each picture looks at another part of the place."""
    from PIL import ImageFilter, ImageOps, ImageStat
    im = _open(art)
    share = 0.66 if near else 0.88
    w, h = im.width * share, im.width * share * WIDE[1] / WIDE[0]
    if h > im.height * share:
        w, h = w * im.height * share / h, im.height * share
    x = (im.width - w) * (0.5, 0.15, 0.85, 0.35, 0.65)[turn % 5]
    y = (im.height - h) * (0.35 if near else 0.7)  # near somebody no floor is seen: where there was floor, there were feet on it
    im = ImageOps.fit(im.crop((round(x), round(y), round(x + w), round(y + h))), WIDE)
    light = ImageStat.Stat(im.convert("L")).mean[0]
    if light < DIM:  # Hachi's pier at night: a person in front of nothing
        g = max(0.72, math.log(DIM / 255) / math.log(max(light, 1) / 255))
        im = im.point(lambda v: round(255 * (v / 255) ** g))
    return _png(im.filter(ImageFilter.GaussianBlur(5)) if near else im)


@cache
def _falloff(size: tuple[int, int]):
    from PIL import Image, ImageFilter
    small = Image.new("L", (64, 36), 150)
    small.paste(255, (12, 6, 52, 30))
    return small.filter(ImageFilter.GaussianBlur(9)).resize(size, Image.Resampling.BICUBIC)


def _light(tiny):
    """The colour of the light in each part of the picture, as something to multiply by: a face drawn in plain daylight colours stands in
    the lantern's orange or the street's teal like everything round it."""
    from PIL import Image, ImageFilter
    spots = tiny.resize((16, 9), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(1.5))
    out = Image.new("RGB", spots.size)
    for x in range(spots.width):
        for y in range(spots.height):
            rgb = spots.getpixel((x, y))
            most = max(*rgb, 1)
            tint = COOL + (WARM - COOL) * max(0, min(1, (rgb[0] - max(rgb[1:])) / most * 3))
            out.putpixel((x, y), tuple(round(255 * (1 - tint + tint * c / most)) for c in rgb))
    return out


def finish(png: bytes) -> bytes:
    from PIL import Image, ImageChops, ImageEnhance, ImageFilter
    im = _open(png)
    k = im.width / 1344
    tiny = im.resize((im.width // 8, im.height // 8))
    im = ImageChops.multiply(im, _light(tiny).resize(im.size, Image.Resampling.BICUBIC))
    # The air of the place, very soft, over everything: a pure black coat takes the colour of the street behind it.
    air = tiny.filter(ImageFilter.GaussianBlur(20 * k)).resize(im.size, Image.Resampling.BICUBIC)
    im = ImageChops.screen(im, air.point(lambda v: round(v * 0.18)))
    # Glow: only what shines, once tight round the lamps and once wide over the edges in front of them.
    shine = tiny.point(lambda v: max(0, v - 105) * 255 // 150)
    for radius, much in ((2.5, 0.30), (13, 0.42)):
        im = ImageChops.screen(im, shine.filter(ImageFilter.GaussianBlur(radius * k)).resize(im.size, Image.Resampling.BICUBIC).point(lambda v, m=much: round(v * m)))
    im = Image.composite(im, im.point(lambda v: round(v * 0.5)), _falloff(im.size))
    im = ImageEnhance.Contrast(im).enhance(1.12)
    grain = Image.effect_noise((round(im.width / 1.6), round(im.height / 1.6)), 5).resize(im.size)
    return _png(ImageChops.overlay(im, Image.merge("RGB", (grain,) * 3)))
