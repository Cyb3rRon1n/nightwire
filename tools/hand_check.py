"""Every hand in a picture, large and next to the face, to look at before a picture gets a review card.

    python -m tools.hand_check PICTURE [PICTURE ...] --out SHEET.jpg

Two kinds of hand mistakes reached the owner in one day (2026-12-17): two right hands on one man, and a corrected hand in
another light than the rest of him. A detector trained on anime finds the hands (deepghs/anime_hand_detection, on the CPU);
it can NOT tell left from right, so the sheet only makes sure each hand is looked at. Ask of every crop: which arm is it
on, where is the thumb, how many fingers, does it touch what it holds, and is its skin the colour of the face?
"""

import argparse
import io
from pathlib import Path

from PIL import Image, ImageDraw

MIN_SCORE = 0.4
CELL = 420


def merge(found: list[tuple[tuple[int, int, int, int], float]]) -> list[tuple[int, int, int, int]]:
    """One box per hand: the overlapping tiles see the same hand several times, sometimes cut by a tile's edge."""
    kept = []
    for box, _ in sorted(found, key=lambda f: -f[1]):
        area = (box[2] - box[0]) * (box[3] - box[1])
        for k in kept:
            w, h = min(box[2], k[2]) - max(box[0], k[0]), min(box[3], k[3]) - max(box[1], k[1])
            if w > 0 and h > 0 and w * h > 0.5 * min(area, (k[2] - k[0]) * (k[3] - k[1])):
                break
        else:
            kept.append(box)
    return kept


def hands(im: Image.Image) -> list[tuple[int, int, int, int]]:
    from imgutils.detect import detect_hands
    w, h = im.size
    found = [(b, s) for b, _, s in detect_hands(im, conf_threshold=MIN_SCORE)]
    for x in (0, w // 4, w // 2):  # at full size a hand is often too small or too dark to be found
        for y in (0, h // 4, h // 2):
            for b, _, s in detect_hands(im.crop((x, y, x + w // 2, y + h // 2)), conf_threshold=MIN_SCORE):
                found.append(((b[0] + x, b[1] + y, b[2] + x, b[3] + y), s))
    return merge(found)


def around(box: tuple[int, int, int, int], grow: float, size: tuple[int, int]) -> tuple[int, int, int, int]:
    half = int(max(box[2] - box[0], box[3] - box[1]) * grow / 2)
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    return max(0, cx - half), max(0, cy - half), min(size[0], cx + half), min(size[1], cy + half)


def row(path: Path) -> Image.Image:
    from tools.scene_images import face_box
    im = Image.open(path).convert("RGB")
    boxes = hands(im)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    face = face_box(buf.getvalue())
    whole = im.copy()
    pen, cells = ImageDraw.Draw(whole), []
    for n, b in enumerate(boxes, 1):
        pen.rectangle(b, outline="yellow", width=max(3, im.width // 400))
        cells.append((f"hand {n}", im.crop(around(b, 1.9, im.size))))
    if face:
        cells.insert(0, ("face", im.crop(face)))
    whole.thumbnail((CELL * 2, CELL))
    out = Image.new("RGB", (whole.width + (CELL + 6) * len(cells) + 6, CELL + 18))
    out.paste(whole, (0, 0))
    ink = ImageDraw.Draw(out)
    ink.text((2, CELL + 3), f"{path.parent.name}/{path.name}: {len(boxes)} hands found", fill="yellow")
    for i, (name, c) in enumerate(cells):
        c.thumbnail((CELL, CELL))
        x = whole.width + 6 + i * (CELL + 6)
        out.paste(c, (x, 0))
        ink.text((x, CELL + 3), name, fill="yellow")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pictures", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows = [row(p) for p in a.pictures]
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet.save(a.out, quality=90)
    print(a.out, sheet.size)


if __name__ == "__main__":
    main()
