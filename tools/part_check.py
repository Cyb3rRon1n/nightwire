"""Measured part checks for a character sheet card, item by item from the inventory (spec 2026-12-22-studio-departments).

    ~/.cache/nightwire-qa/bin/python -m tools.part_check CARD_DIR --who SLUG --state STATE

For each view: cut the parts (tools.parts), then for each inventory row with a colour chip find that colour in its part's
crop and say which image side it sits on (code decides sides; reviewers never do), compare part colours with the chips,
and tag each crop to catch items that must not appear. Writes CARD_DIR/checklist.json (rows x views, shown on the card)
and adds the problems to checks.json. A cell is a fact to look at, not a verdict: the review gate holds a card on
"wrong side", "missing", "colour off" and "extra".
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.inventory import Row, expected_side, load

GROUND_TOL = 12.0  # pixels this close (CIE76) to the plain ground are background, never part of the figure
DEAD_ZONE = 0.05  # a colour this close to the face's centre (share of the head width) has no measurable side
MIN_PIXELS = 40  # fewer matching pixels than this: the colour is not there
SIDE_TOL = 22.0  # CIE76 distance from the chip for a pixel to count as that colour
NEAR = 40.0  # pixels this close to a chip are "the part" when judging its colour
COLOUR_FLAG = 12.0  # a part's colour this far (CIE76) from the same part in the front view: "colour off" (starting value,
# calibrate on verdicts). Compared with the front, not the chip: the views must agree, and the chip's light may differ.
TAG_MIN = 0.35
FAILS = ("wrong side", "missing", "colour off", "extra")
CROP_OF = {"hair": "headbox", "face": "headbox", "accessory": "head", "top": "top", "hands": "top", "bottom": "bottom", "feet": "feet"}
BACK = ("back", "tqb")
CAMERA_TAGS = {"profile", "facing away", "looking away", "looking back", "back view"}
QUARTER = ("tqf", "tqb")


def _lab(rgb):
    import cv2
    import numpy as np
    return cv2.cvtColor(np.asarray(rgb, np.uint8).reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32) * \
        np.array([100 / 255, 1, 1], np.float32) - np.array([0, 128, 128], np.float32)


def _hex(h: str) -> tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def delta_e(a, b) -> float:
    import numpy as np
    la, lb = _lab([a]), _lab([b])
    return round(float(np.linalg.norm(la - lb)), 2)


def _near(rgb, chip: str, tol: float):
    import numpy as np
    flat = rgb.reshape(-1, 3)
    d = np.linalg.norm(_lab(flat) - _lab([_hex(chip)]), axis=1)
    return (d < tol).reshape(rgb.shape[:2])


def figure_only(rgb, ground, tol: float = GROUND_TOL):
    """The crop with every pixel near the plain ground colour (RGB) blacked out of the count: a teal ground reads as a
    grey-blue shave otherwise (2026-12-22, 30% of every head box)."""
    import numpy as np
    keep = np.linalg.norm(_lab(rgb.reshape(-1, 3)) - _lab([ground]), axis=1).reshape(rgb.shape[:2]) >= tol
    return keep


def colour_side(rgb, hex_colour: str, tol: float = SIDE_TOL, centre: float | None = None, keep=None,
                clean: bool = False) -> tuple[str | None, int]:
    """Image side of the chip colour's centroid against `centre` (default the crop's middle); (None, count) under
    MIN_PIXELS, ("centre", count) within DEAD_ZONE of it: too close to call, left to the Hair checker."""
    import numpy as np
    import cv2
    m = _near(rgb, hex_colour, tol)
    if keep is not None:
        m &= keep
    if clean:  # opening drops hair shine and outline specks; a drawn patch survives (2026-12-22: shine <=34 px, a patch 83+).
        k = max(3, rgb.shape[1] // 50)  # Only for "should be hidden": it would also wipe a profile's thin pink strands.
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((k, k), np.uint8)).astype(bool)
    n = int(m.sum())
    if n < MIN_PIXELS:
        return None, n
    mid = rgb.shape[1] / 2 if centre is None else centre
    off = (float(np.nonzero(m)[1].mean()) - mid) / rgb.shape[1]
    return ("centre" if abs(off) < DEAD_ZONE else "image-left" if off < 0 else "image-right"), n


def cell(expected: str | None, found: str | None, view: str) -> str:
    if expected is None:
        return "unchecked"
    if expected == "hidden":
        return "hidden" if found is None else "wrong side"
    if found is None:
        return "not seen" if view in BACK else "missing"
    if found == "centre" and expected not in ("visible", "both"):
        return "unchecked"
    if expected in ("visible", "both") or expected == found:
        return "ok"
    return "wrong side"


def extras(tags: dict[str, float], rows: list[Row]) -> dict[str, str]:
    """{absent row id: tag} for every tag over TAG_MIN that names an item the outfit must not have. A tag that also names
    a present row's item never counts: "haori" in the red-lining row matched every picture of Tadamori's haori."""
    out = {}
    present = " ".join(re.sub(r"\(.*?\)", "", r.item.lower()) for r in rows if not r.absent)
    for r in rows:
        if not r.absent:
            continue
        words = re.sub(r"\(.*?\)", "", r.item.lower())
        for t, s in tags.items():
            # camera tags name the view, not an item: "from behind" matched the no-face-back row on every back view
            if t.startswith("from ") or t in CAMERA_TAGS or re.search(rf"\b{re.escape(t)}\b", present):
                continue
            if s >= TAG_MIN and len(t) > 3 and re.search(rf"\b{re.escape(t)}\b", words):
                out[r.id] = t
                break
    return out


def dominant(rgb, chip: str, keep=None):
    """The part's own colour: of the pixels near the chip, the darkest half for a dark chip, else the brightest half
    (shading pulls a plain median towards grey)."""
    import numpy as np
    m = _near(rgb, chip, NEAR)
    px = rgb[m & keep if keep is not None else m]
    if len(px) < MIN_PIXELS:
        return None
    light = px.mean(1)
    order = np.argsort(light)
    half = order[:len(order) // 2] if sum(_hex(chip)) < 3 * 100 else order[len(order) // 2:]
    return tuple(int(v) for v in np.median(px[half], 0))


def _face_centre(rgb) -> float | None:
    """x of the face's centre in a head crop: sides are measured from it, since a shaved side widens the head box."""
    from imgutils.detect import detect_faces
    from PIL import Image
    f = detect_faces(Image.fromarray(rgb))
    return (f[0][0][0] + f[0][0][2]) / 2 if f else None


def check_view(path: Path, view: str, rows: list[Row], tag=None, facing: str | None = None) -> tuple[dict[str, str], dict[str, tuple]]:
    """({row id: cell}, {row id: dominant colour}) for one view picture. `facing` overrides the head-box guess (a hood
    behind a profile pulls it to "front"); one-canvas sheets know it from the add-on's figure order."""
    import numpy as np
    from tools.parts import crop, cut
    c = cut(path)
    if facing:
        c["facing"] = facing
    crops = {k: np.asarray(crop(path, b)) for k, b in c["boxes"].items()}
    from PIL import Image
    full = Image.open(path).convert("RGB")
    ground = tuple(int(v) for v in np.median([full.getpixel(p) for p in ((2, 2), (full.width - 3, 2))], 0))
    keeps = {k: figure_only(v, ground) for k, v in crops.items()}
    face = _face_centre(crops["headbox"]) if view not in BACK else None
    out, colours = {}, {}
    for r in rows:
        if r.absent:
            continue
        if view in BACK and r.part == "face":
            out[r.id] = "hidden"
            continue
        if not r.colour:
            out[r.id] = "unchecked"
            continue
        exp = "both" if r.side == "centre" else expected_side(r.side, view, c["facing"])
        if view in QUARTER and CROP_OF[r.part] == "headbox" and exp in ("image-left", "image-right"):
            exp = "both"  # a three-quarter head puts the fringe off the face's centre: presence only, sides by the Hair checker
        rgb = crops[CROP_OF[r.part]]
        keep = keeps[CROP_OF[r.part]]
        found, _ = colour_side(rgb, r.colour, centre=face if CROP_OF[r.part] == "headbox" else None, keep=keep,
                               clean=exp == "hidden")
        if found is None and dominant(rgb, r.colour, keep) is not None and exp not in ("hidden",):
            out[r.id] = "colour off" if view not in BACK else "not seen"  # something close but not the chip: drifted
            continue
        out[r.id] = cell(exp, found, view)
        if out[r.id] == "ok" and r.part not in ("hair", "face"):
            colours[r.id] = dominant(rgb, r.colour, keep)
    if tag is not None:
        for part, im in crops.items():
            for rid, t in extras(tag(im), [r for r in rows if CROP_OF[r.part] == part]).items():
                out[rid] = "extra"
    for r in rows:
        out.setdefault(r.id, "ok" if r.absent else "unchecked")
    return out, colours


def _tagger():
    from imgutils.tagging import get_wd14_tags
    from PIL import Image
    from tools.design_check import TAG_MODEL
    return lambda im: dict(get_wd14_tags(Image.fromarray(im), model_name=TAG_MODEL, general_threshold=TAG_MIN,
                                         character_threshold=1.0, no_underline=True)[1])


def check_sheet(views: dict[str, Path], rows: list[Row], tag=None, facing: dict | None = None) -> dict:
    """{view: {row id: cell}}; part colours are compared with the same part in the front view."""
    res = {v: check_view(p, v, rows, tag, (facing or {}).get(v)) for v, p in views.items()}
    cells = {v: c for v, (c, _) in res.items()}
    base = res.get("front", (None, {}))[1]
    for v, (c, colours) in res.items():
        for rid, col in colours.items():
            if v != "front" and rid in base and col and base[rid] and delta_e(col, base[rid]) > COLOUR_FLAG:
                c[rid] = "colour off"
    return cells


WORDS = {"wrong side": "on the wrong side", "missing": "missing", "colour off": "a different colour", "extra": "should not be there"}


def write_checklist(card_dir: Path, cells: dict[str, dict[str, str]], rows: list[Row], files: dict[str, str]) -> list[str]:
    """checklist.json {"views": [...], "rows": [{"item", "cells"}]} and problem notes into checks.json; returns the notes."""
    views = list(cells)
    (card_dir / "checklist.json").write_text(json.dumps(
        {"views": views, "rows": [{"id": r.id, "item": ("no " if r.absent else "") + r.item, "cells": [cells[v][r.id] for v in views]} for r in rows]},
        indent=1, ensure_ascii=False))
    ck_file = card_dir / "checks.json"
    ck = json.loads(ck_file.read_text()) if ck_file.exists() else {}
    notes = []
    for v in views:
        mine = [f"{r.item}: {WORDS[cells[v][r.id]]}" for r in rows if cells[v][r.id] in FAILS]
        entry = ck.setdefault(files[v], {})
        entry["parts"] = mine
        notes += [f"{v}: {n}" for n in mine]
    ck_file.write_text(json.dumps(ck, indent=1, ensure_ascii=False))
    return notes


def _card_views(card_dir: Path) -> dict[str, str]:
    from tools.sheet_check import VIEWS
    m = json.loads((card_dir / "manifest.json").read_text())
    out = {}
    for f in m["files"]:
        stem = Path(f).stem
        if stem in VIEWS:
            out[stem] = f
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("card", type=Path)
    ap.add_argument("--who", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--no-tags", action="store_true")
    a = ap.parse_args(argv)
    rows = load(a.who, a.state)
    from tools.inventory import lint
    for w in lint(rows):
        print(f"list row {w}: check it against the main picture, then write 'checked' or 'measured' in its source")
    files = _card_views(a.card)
    fj = a.card / "facing.json"  # {view: image-left|image-right}, written by sheet_canvas for its figures
    cells = check_sheet({v: a.card / f for v, f in files.items()}, rows, None if a.no_tags else _tagger(),
                        json.loads(fj.read_text()) if fj.exists() else None)
    for n in write_checklist(a.card, cells, rows, files) or ["all measured items pass"]:
        print(n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
