"""Cuts a standing sheet view into part crops (head, top, bottom, feet) at native pixels, from the person and head boxes.

Height bands, not a body-part parser: sheet views stand upright, so bands on the person box are enough to give each
part checker its own crop (spec 2026-12-22-studio-departments). A parser (See-through) comes in only if bands miss.
    ~/.cache/nightwire-qa/bin/python -c "from tools.parts import cut; print(cut(Path('front.png')))"
"""
from pathlib import Path

Box = tuple[int, int, int, int]
TOP = (None, 0.52)  # from the head box's bottom to 52% of the person's height
BOTTOM = (0.48, 0.90)
FEET = (0.86, 1.0)
HEAD_PAD = 0.25
SIDE_PAD = 0.08
FACING_SHIFT = 0.04  # head centre off the person centre by more than this share of the width: a profile


def _clip(b: tuple[float, float, float, float], size: tuple[int, int]) -> Box:
    w, h = size
    return max(0, int(b[0])), max(0, int(b[1])), min(w, int(b[2])), min(h, int(b[3]))


def bands(person: Box, head: Box | None, size: tuple[int, int]) -> dict[str, Box]:
    px0, py0, px1, py1 = person
    ph, pw = py1 - py0, px1 - px0
    x0, x1 = px0 - pw * SIDE_PAD, px1 + pw * SIDE_PAD
    if head is None:
        head = (px0, py0, px1, py0 + ph * 0.13)
    hx0, hy0, hx1, hy1 = head
    pad = (hx1 - hx0) * HEAD_PAD
    at = lambda f: py0 + ph * f
    return {"head": _clip((hx0 - pad, max(py0, hy0 - pad), hx1 + pad, hy1 + pad), size),
            "top": _clip((x0, hy1, x1, at(TOP[1])), size),
            "bottom": _clip((x0, at(BOTTOM[0]), x1, at(BOTTOM[1])), size),
            "feet": _clip((x0, at(FEET[0]), x1, at(FEET[1])), size)}


def facing(head: Box, person: Box) -> str:
    shift = ((head[0] + head[2]) - (person[0] + person[2])) / 2 / (person[2] - person[0])
    return "image-left" if shift < -FACING_SHIFT else "image-right" if shift > FACING_SHIFT else "front"


def cut(path: Path) -> dict:
    """{"size", "person", "head", "facing", "boxes": {part: box}}; needs the `qa` extra (imgutils)."""
    from imgutils.detect import detect_heads, detect_person
    from PIL import Image
    im = Image.open(path).convert("RGB")
    people = detect_person(im)
    if not people:
        raise ValueError(f"no person found in {path}")
    person = tuple(int(v) for v in max(people, key=lambda p: p[2])[0])
    heads = [h for h in detect_heads(im) if person[0] <= (h[0][0] + h[0][2]) / 2 <= person[2]]
    head = tuple(int(v) for v in max(heads, key=lambda h: h[2])[0]) if heads else None
    boxes = bands(person, head, im.size)
    boxes["headbox"] = head or boxes["head"]  # the head alone, no padding: hair colours without the hood's shading
    return {"size": im.size, "person": person, "head": head, "facing": facing(head, person) if head else None, "boxes": boxes}


def crop(path: Path, box: Box):
    from PIL import Image
    return Image.open(path).convert("RGB").crop(box)
