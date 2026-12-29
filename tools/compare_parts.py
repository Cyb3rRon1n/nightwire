"""Side-by-side part comparer: the same part cut from two (or more) views, each with a grid labelled in the view's own
pixel coordinates, scaled to one height. Read positions off the labels, never off the display (two Ide fixes were
placed wrong by reading a scaled crop, 2026-12-26).

  python -m tools.compare_parts OUT.png front.png:1880,1230,1980,1340 tqf.png:1850,1220,1970,1340 [--grid 20]"""
from __future__ import annotations

import argparse

import cv2
import numpy as np

HEIGHT = 720


def panel(path: str, box: tuple[int, int, int, int], grid: int, height: int = HEIGHT) -> np.ndarray:
    x0, y0, x1, y1 = box
    im = cv2.imread(path)
    if im is None:
        raise SystemExit(f"cannot read {path}")
    crop = im[y0:y1, x0:x1]
    k = height / crop.shape[0]
    out = cv2.resize(crop, (round(crop.shape[1] * k), height), interpolation=cv2.INTER_NEAREST if k > 2 else cv2.INTER_AREA)
    for v in range(-(-x0 // grid) * grid, x1, grid):  # first multiple of grid inside the box
        x = round((v - x0) * k)
        cv2.line(out, (x, 0), (x, height), (0, 255, 255), 1)
        cv2.putText(out, str(v), (x + 2, 12), cv2.FONT_HERSHEY_PLAIN, 0.9, (0, 255, 255), 1)
    for v in range(-(-y0 // grid) * grid, y1, grid):
        y = round((v - y0) * k)
        cv2.line(out, (0, y), (out.shape[1], y), (255, 0, 255), 1)
        cv2.putText(out, str(v), (2, y - 2), cv2.FONT_HERSHEY_PLAIN, 0.9, (255, 0, 255), 1)
    cv2.putText(out, path.rsplit("/", 1)[-1], (4, height - 6), cv2.FONT_HERSHEY_PLAIN, 1.2, (255, 255, 255), 2)
    return out


def parse(spec: str) -> tuple[str, tuple[int, int, int, int]]:
    path, _, box = spec.rpartition(":")
    x0, y0, x1, y1 = map(int, box.split(","))
    if x1 <= x0 or y1 <= y0:
        raise SystemExit(f"box must be x0,y0,x1,y1 with x1>x0 and y1>y0: {spec}")
    return path, (x0, y0, x1, y1)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("views", nargs="+", help="PATH:x0,y0,x1,y1")
    ap.add_argument("--grid", type=int, default=20, help="grid step in source pixels")
    a = ap.parse_args(argv)
    gap = np.full((HEIGHT, 8, 3), 40, np.uint8)
    parts = [panel(*parse(s), a.grid) for s in a.views]
    cv2.imwrite(a.out, np.concatenate([x for p in parts for x in (p, gap)][:-1], 1))


if __name__ == "__main__":
    main()
