"""python -m tools.loop_still STILL [options]: one approved still in, a seamless loop out, in
design-data/loops/<still>/<preset>/ (master.mkv, loop.mp4, preview3x.mp4, poster.jpg, meta.json).
Exits 1 when a check fails, after writing everything. Masks: python -m tools.loop_still.regions."""

import argparse
import json
import sys
from pathlib import Path

from tools.loop_still.layers import RAIN
from tools.loop_still.render import Options, render

# --preset portrait (owner kept 2026-12-19, card test--live2d-rin-breathing): a straight-on character on plain grey
# that breathes, sways and blinks; no street, rain or lights. Flags given on the command line still win.
PORTRAIT = dict(seconds=12, rain="none", near_rain=False, lights=False, car=False, grain=False, bloom=False,
                lit_rain=False, ripples=False, wet=False, edge_tint=False, splashes=0, idle=True, blink=True,
                motion="hair,breath", plate="telea")


def parse(argv=None) -> Options:
    ap = argparse.ArgumentParser(prog="python -m tools.loop_still")
    ap.add_argument("still", type=Path)
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--size", default="1920x1338")
    ap.add_argument("--rain", choices=list(RAIN), default="heavy")
    ap.add_argument("--no-near-rain", dest="near_rain", action="store_false", help="no rain in front of her")
    ap.add_argument("--lights", action=argparse.BooleanOptionalAction, default=True,
                    help="neon and windows breathe (tools/lights.py)")
    ap.add_argument("--strength", type=float, default=0.3, help="lights strength")
    ap.add_argument("--train"); ap.add_argument("--floor"); ap.add_argument("--passes", default="")
    ap.add_argument("--sweeps", default="")
    ap.add_argument("--sign-blink", help="polygon of a sign that blinks after each sweep (tools/lights.py --blink)")
    ap.add_argument("--fog", action="store_true")
    ap.add_argument("--ground", type=float, default=0.8, help="where the street starts, as a fraction of height")
    ap.add_argument("--splashes", type=int, default=40)
    ap.add_argument("--motion", default="hair,coat,breath", help="regions that move: hair, coat, breath")
    ap.add_argument("--still-character", action="store_true", help="she doesn't move at all")
    ap.add_argument("--blink", dest="blink", action="store_true", default=None)
    ap.add_argument("--no-blink", dest="blink", action="store_false")
    ap.add_argument("--edge-tint", action=argparse.BooleanOptionalAction, default=True,
                    help="the neon's light faintly on her edge")
    for name, on, what in (("ripples", True, "raindrops ripple the wet street"),
                           ("mirror", False, "a faint reflection on a dry-looking street"),
                           ("bloom", True, "neon glows in the wet air"), ("lit-rain", True, "rain glints near lights"),
                           ("car", True, "one car's headlights sweep past mid-loop"), ("grain", True, "light film grain"),
                           ("idle", False, "she breathes, shifts her weight and sways her head; her face moves only "
                                          "as a whole"),
                           ("drift", False, "a slow camera drift from a depth map (Depth Anything V2 Small)"),
                           ("wet", True, "the lights wash over her, her highlights glint, drops fall from tips")):
        ap.add_argument(f"--{name}", action=argparse.BooleanOptionalAction, default=on, help=what)
    ap.add_argument("--plate", choices=["lama", "telea"], default="lama")
    ap.add_argument("--matte-model", type=Path)
    ap.add_argument("--redo-matte", action="store_true")
    ap.add_argument("--depth-model", type=Path, help="Depth Anything V2 Small folder (default ~/models/loop_still/...)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--preset")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--frames-only", type=int, default=0, help="write this many PNG frames for a quick look")
    known, _ = ap.parse_known_args(argv)
    if known.preset == "portrait":
        import cv2
        h, w = cv2.imread(str(known.still)).shape[:2]
        ap.set_defaults(**PORTRAIT, size=f"{w}x{h}")  # the still's own size: a portrait isn't cropped to a scene
    return Options(**vars(ap.parse_args(argv)))


def main(argv=None) -> int:
    o = parse(argv)
    out = render(o)
    if o.frames_only:
        print(out)
        return 0
    checks = json.loads((out / "meta.json").read_text())["checks"]
    print(out)
    print(json.dumps(checks))
    return 0 if checks["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
