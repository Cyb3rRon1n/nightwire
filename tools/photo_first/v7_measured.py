"""Test v7: v5 guides sized from a measured thing in the plate instead of a guessed camera height, then the v6 anime step.
The owner (2026-11-28) saw characters too small for where they sit; measuring showed Saeko at half size on the bar stool
and Rin at about 75% at her keyboard. Each shot names a ruler: two points on a thing of known size at the figure's
distance (fractions of the frame) and its real length in metres.
Run from the repo root: .venv/bin/python tools/photo_first/v7_measured.py guides | photo SHOT | anime SHOT PHOTO_SEED [SEED ...]"""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v5_guided as v5
import v6_posed_anime as v6

v5.OUT = v6.V5 = v6.OUT = Path(__file__).parent / "out" / "v7"
RULERS = {
    "saeko-bar": ((0.550, 0.80), (0.711, 0.80), 0.36),   # the stool she sits on: seat about 36 cm across
    "rin-desk": ((0.306, 0.745), (0.765, 0.685), 0.44),  # full-size keyboard with number pad: about 44 cm
}
# feet re-placed for the true size: Saeko's seat on that foreground stool (seat top y 0.78), Rin over the shoulder with
# her head top just under the monitors' lower edge
FEET = {"saeko-bar": (0.63, 1.17), "rin-desk": (0.66, 2.30)}
SHOTS = {k: dict(v5.SHOTS[k], ruler=r, feet=FEET[k]) for k, r in RULERS.items()}
v5.SHOTS.update(SHOTS)
v6.SHOTS = v5.SHOTS

if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "guides":
        for n in (args or SHOTS):
            v5.guides(n)
    elif cmd == "photo":
        for n in (args or SHOTS):
            asyncio.run(v5.photos(n, [11, 22, 33]))
    else:
        try:
            asyncio.run(v6.main(args[0], int(args[1]), [int(x) for x in args[2:]] or [5, 6, 7, 8]))
        finally:
            v6.v1.comfy_free()
