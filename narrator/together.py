"""The player and the person they are with, in one picture. Asked for both at once, the picture tool draws one of them
(tests 2026-12-28), so: the player first, then the other person into the empty side, from a rough sketch, with that
character's own model. Seen from behind: both stay recognisable by hair and coat, and no face can come out wrong."""

import io
import re

from engine.session import Session
from narrator import moments
from narrator.designs import WardrobeState, load_designs, slugify
from narrator.image_prompt import QUALITY

POSES = {"looking out", "looking up", "talking"}
STRENGTH = 0.62  # at 0.8 the sketched person vanished
MODEL_STRENGTH = 0.55
_POSED = "standing, (from behind:1.3), looking at the view, cowboy shot"
_NOT_FROM_BEHIND = re.compile(r"\b(eyes|smile|smirk|grin|face|lips|breasts|waist|legs|abs|idol|seductive|midriff|fang|toned|tsurime|expression|"
                              r"stern|goatee|mustache|stubble|tooth|scowl|cigarette)", re.I)
_COLOURS = {"black": (50, 54, 70), "white": (196, 200, 206), "platinum": (206, 196, 170), "grey": (112, 118, 126), "silver": (150, 156, 166),
            "blonde": (190, 156, 96), "light blue": (84, 134, 156), "blue": (40, 66, 104), "teal": (30, 92, 98), "green": (52, 76, 62),
            "pink": (176, 92, 130), "purple": (92, 66, 116), "red": (124, 36, 36), "orange": (130, 66, 34), "brown": (84, 60, 44), "yellow": (170, 140, 60)}
_COAT = re.compile(r"\b(coat|jacket|suit|haori|uniform|kimono|apron|scrubs|dress|hoodie|cardigan|vest|robe)\b")


def company(session: Session, pose: str, place_words: str) -> WardrobeState | None:
    """Who stands beside the player, or None when the picture should be of the player alone."""
    if pose not in POSES or "counter" in place_words:
        return None
    designs = load_designs()
    found = (designs.get(slugify(name)) for name in session.present)
    return next((d for d in found if d and d.presentation and d.status == "approved"), None)


def _colour(tags: list[str], what: re.Pattern, default: str) -> tuple:
    for tag in tags:
        if what.search(tag):
            for name, rgb in _COLOURS.items():
                if re.search(rf"\b{name}\b", tag):
                    return rgb
    return _COLOURS[default]


def _tags(design: WardrobeState) -> list[str]:
    return [t.strip() for t in design.tags.split(",") if t.strip()]


def prompt(design: WardrobeState, place_words: str) -> str:
    person = {"feminine": "1girl", "masculine": "1boy"}.get(design.presentation, "1other")
    tags = [t for t in _tags(design) if not _NOT_FROM_BEHIND.search(t) and t not in ("1girl", "1boy", "1other")]
    tags = [t.replace("pencil skirt", "(long pencil skirt:1.2)") for t in tags]
    return ", ".join([QUALITY, person, "solo", "adult", *tags, _POSED, moments.STYLE, place_words])


def player_prompt(person: list[str], place_words: str) -> str:
    return ", ".join([QUALITY, *person, _POSED, moments.STYLE, place_words])


def _sketch(png: bytes, size: tuple[int, int], tags: list[str], x: float, height: float) -> tuple[bytes, bytes]:
    """(the picture with a rough figure at x, a mask of where it stands)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps  # only here: the picture tools must import without it

    w, h = size
    im = ImageOps.fit(Image.open(io.BytesIO(png)).convert("RGB"), size)
    d = ImageDraw.Draw(im)
    hair, coat = _colour(tags, re.compile(r"hair\b"), "black"), _colour(tags, _COAT, "black")
    r, cx = h * 0.058 * height, w * x
    top = h - r * 11.1
    d.polygon([(cx - r * 1.7, top + r * 2.7), (cx + r * 1.7, top + r * 2.7), (cx + r * 1.5, h), (cx - r * 1.5, h)], fill=coat)
    for s in (-1, 1):
        d.rounded_rectangle([cx + s * r * 1.75 - r * .4, top + r * 2.9, cx + s * r * 1.75 + r * .4, top + r * 8.4], r * .4, fill=coat)
    d.rectangle([cx - r * .4, top + r * 1.8, cx + r * .4, top + r * 2.8], fill=(140, 116, 108))
    bald = any("bald" in t for t in tags)
    d.ellipse([cx - r * 1.1, top, cx + r * 1.1, top + r * 2.4], fill=(140, 116, 108) if bald else hair)
    if any(t.strip("()").startswith("long hair") for t in tags):
        d.rounded_rectangle([cx - r * 1.3, top + r * .9, cx + r * 1.3, top + r * 4.6], r * .8, fill=hair)
    # A lit edge: dark clothes in a dark alley were painted over (Daichi in Ikebe Low, 2026-12-28).
    d.line([(cx - r * .6, top + r * 2.75), (cx - r * 1.75, top + r * 3), (cx - r * 2.15, top + r * 8.2)], fill=(150, 190, 200), width=max(2, h // 200))
    d.arc([cx - r * 1.1, top, cx + r * 1.1, top + r * 2.4], 150, 280, fill=(150, 190, 200), width=max(2, h // 200))
    im = im.filter(ImageFilter.GaussianBlur(.8))
    mask = Image.new("RGB", size)
    ImageDraw.Draw(mask).rounded_rectangle([cx - r * 2.6, top - r, cx + r * 2.6, h], r, fill=(255, 255, 255))
    out = io.BytesIO(), io.BytesIO()
    im.save(out[0], "PNG")
    mask.filter(ImageFilter.GaussianBlur(8)).save(out[1], "PNG")
    return out[0].getvalue(), out[1].getvalue()


def start(art: bytes, size: tuple[int, int], person: list[str]) -> bytes:
    """The place's art with the player roughed in on the left, so the right stays free."""
    return _sketch(art, size, person, .40, 1.0)[0]


def add(picture: bytes, size: tuple[int, int], design: WardrobeState) -> tuple[bytes, bytes]:
    return _sketch(picture, size, _tags(design), .645, min(1.1, max(.92, (design.height_cm or 170) / 170)))
