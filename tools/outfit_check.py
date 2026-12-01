"""Flags renders whose clothes drift from the character's turnaround (outfit drift: the owner's most common reject
reason, 15 of 68 noted rejects; 2026-12-01 calibration). CPU only, ONNX models; no published anime metric exists.

    ~/.cache/nightwire-qa/bin/python -m tools.outfit_check IMAGE... --character SLUG --state STATE

Against wardrobe/<state>/turnaround.png: WD14 clothing tags whose colour differs from the turnaround's ("brown
jacket" where the sheet has "black jacket"), and colour+garment words the design's negative forbids ("white apron"
on Old Hara). A flag means "look", not "wrong": the owner judges.
Calibrated 2026-12-01: caught Daichi's brown jacket, Old Hara's white/green apron and a Hachi necktie; Mei-lan and
Mitsu came back clean. A torso colour comparison (Lab, box under the head) was tried and dropped: long hair over
the chest made Kaede "drift" 47 while Daichi's brown jacket scored 6.
"""
import argparse
import json
from pathlib import Path

GARMENTS = ("jacket", "coat", "shirt", "apron", "dress", "kimono", "hoodie", "sweater", "cardigan", "vest", "bodysuit",
            "leotard", "gown", "suit", "scrubs", "pants", "skirt", "shorts", "gloves", "boots", "necktie", "scarf",
            "turtleneck", "haori", "cape", "uniform", "bomber jacket", "trench coat", "fur coat")
COLOURS = ("black", "white", "grey", "brown", "red", "orange", "yellow", "green", "blue", "aqua", "purple", "pink",
           "beige", "navy", "khaki", "olive", "gold", "silver", "dark blue", "light blue", "dark green")
TAG_MIN = 0.35  # same floor as design_check's REQUIRED_MIN
SHEET_MIN = 0.5  # the turnaround must say it clearly before a render can disagree with it


def _split(tag: str) -> tuple[str, str] | None:
    """'dark blue jacket' -> ('dark blue', 'jacket'); None when the tag isn't a coloured garment."""
    for colour in sorted(COLOURS, key=len, reverse=True):
        if tag.startswith(colour + " "):
            garment = tag[len(colour) + 1:]
            if garment in GARMENTS:
                return colour, garment
    return None


def colour_swaps(sheet: dict[str, float], render: dict[str, float]) -> list[str]:
    """Garments the turnaround shows in one colour and the render in another."""
    known = {}
    for tag, score in sheet.items():
        if score >= SHEET_MIN and (cg := _split(tag)):
            known.setdefault(cg[1], set()).add(cg[0])
    out = []
    for tag, score in sorted(render.items()):
        if score >= TAG_MIN and (cg := _split(tag)) and cg[1] in known and cg[0] not in known[cg[1]] \
                and max((render.get(f"{c} {cg[1]}", 0) for c in known[cg[1]]), default=0) < TAG_MIN:
            out.append(f"{tag} ({score:.2f}), sheet has {' or '.join(sorted(known[cg[1]]))} {cg[1]}")
    return out


def forbidden(negative: str, render: dict[str, float]) -> list[str]:
    """Coloured garments the design's negative names, found in the render."""
    words = {w.strip().strip("()").split(":")[0] for w in negative.split(",")}
    return [f"{t} ({render[t]:.2f}) is in the negative" for t in sorted(words) if _split(t) and render.get(t, 0) >= TAG_MIN]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--character", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--designs-dir", type=Path, default=Path("narrator/worlds/designs"))
    parser.add_argument("--design-dir", type=Path, default=Path("design-data"))
    parser.add_argument("--json", action="store_true", help="print one JSON object per image")
    args = parser.parse_args(argv)
    from imgutils.tagging import get_wd14_tags
    from PIL import Image
    from narrator.designs import load_design
    from tools.design_check import TAG_MODEL

    def tags_of(im):
        return get_wd14_tags(im, model_name=TAG_MODEL, general_threshold=0.0, character_threshold=1.0,
                             no_underline=True, drop_overlap=False)[1]

    d = load_design(args.designs_dir / f"{args.character}.toml")
    sheet_tags = tags_of(Image.open(args.design_dir / args.character / "wardrobe" / args.state / "turnaround.png").convert("RGB"))
    flagged = 0
    for path in args.images:
        im = Image.open(path).convert("RGB")
        tags = tags_of(im)
        flags = colour_swaps(sheet_tags, tags) + forbidden(d.negative, tags)
        flagged += bool(flags)
        print(json.dumps({"image": str(path), "flags": flags}) if args.json else f"{path}: {'; '.join(flags) or 'ok'}")
    return 1 if flagged else 0


if __name__ == "__main__":
    raise SystemExit(main())
