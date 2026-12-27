"""Finish measure: numbers, no AI (owner 2026-12-25: Tadamori's head set "lines so strong, feel like different art
styles" had passed Style 3/3). Two checks on the pictures of one set:
- fine-line crispness of each head, at one head size, against the character's kept sheet; judged on the set's median,
  so a set that drifted together is held as a whole;
- background level of each picture against the set's median.
Writes a "finish" list per picture into checks.json beside the pictures; review_panel refuses briefs while one is listed.
Run: python -m tools.finish_check VIEWS_DIR WHO"""
import argparse
import sys
from pathlib import Path

import numpy as np

HEAD_PX = 130     # heads measured at the size they have on a body sheet, so close-ups and sheets compare
CRISP_MAX = 1.55  # set median / kept median. 2026-12-25: Tadamori heads the owner redid 2.3; kept sets (Hachi x2, Tadamori body) 1.1-1.2;
                  # gate 82 close-ups passed Style up to 1.53, edit-model-only sets at 1.55+ read heavy
SOFT_MIN = 0.8    # one head / the set's median. Gates 78 and 82: Style held views at 0.75 of their siblings as "soft, smeared"
BG_MAX = 8        # Lab L from the set median. 2026-12-25: the three-quarter Style held was 15 over its siblings


def _lightness(im) -> np.ndarray:
    import cv2
    return cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2LAB)[..., 0].astype(float)


def _heads(im) -> list:
    from imgutils.detect import detect_heads
    return [im.crop(box) for box, _, score in detect_heads(im) if score > 0.4]


def crispness(head) -> float:
    """Laplacian spread over lightness spread: how much of the head's contrast sits in hard, thin lines (high) rather
    than in painted tone (low). Exposure-free: a dark scene head no longer scores high for being dark."""
    import cv2
    from PIL import Image
    head = head.resize((max(1, round(head.width * HEAD_PX / head.height)), HEAD_PX), Image.LANCZOS)
    head = head.resize((round(head.width * 256 / HEAD_PX), 256), Image.LANCZOS)
    L = _lightness(head)
    return float(cv2.Laplacian(L, cv2.CV_64F).std() / max(L.std(), 1))


def background(im) -> float:
    L = _lightness(im)
    k = max(1, L.shape[0] // 16)
    return float(np.median(np.concatenate([L[:k, :k].ravel(), L[:k, -k:].ravel()])))


def check(files: dict[str, Path], kept: Path | None) -> dict[str, list[str]]:
    from PIL import Image
    ims = {v: Image.open(p) for v, p in files.items()}
    out: dict[str, list[str]] = {}
    if kept:
        ref = [crispness(h) for h in _heads(Image.open(kept))]
        per = {v: [crispness(h) for h in _heads(im)] for v, im in ims.items()}
        mine = [c for cs in per.values() for c in cs]
        if ref and mine and (r := np.median(mine) / np.median(ref)) > CRISP_MAX:
            for v in ims:
                out.setdefault(v, []).append(f"whole set: lines {r:.1f}x crisper than the kept sheet (limit {CRISP_MAX})")
        if mine:
            mid = np.median(mine)
            for v, cs in per.items():
                if cs and max(cs) < SOFT_MIN * mid:
                    out.setdefault(v, []).append(f"softer than its siblings: lines {max(cs) / mid:.2f} of the set (limit {SOFT_MIN})")
    for v, im in ims.items():  # an edit on an edit loses the line and the face (Ide head gates 4-5, 2026-12-26)
        if (n := int(im.info.get("nw_edits", 0) or 0)) > 1:
            out.setdefault(v, []).append(f"edited {n} times on top of each other (limit 1): edit the clean picture instead")
    bg = {v: background(im) for v, im in ims.items()}
    mid = np.median(list(bg.values()))
    for v, b in bg.items():
        if abs(b - mid) > BG_MAX:
            out.setdefault(v, []).append(f"background {'lighter' if b > mid else 'darker'} than its siblings ({b:.0f} vs {mid:.0f})")
    return out


def main(argv=None) -> int:
    from tools.review_panel import _view_files, kept_look
    from tools.sheet_check import merge_card_checks
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("views", type=Path)
    ap.add_argument("who")
    ap.add_argument("--state", default="signature", help="the outfit whose kept turnaround the set is measured against")
    a = ap.parse_args(argv)
    files = _view_files(a.views)
    found = check(files, kept_look(a.who, a.state))
    merge_card_checks(a.views / "checks.json", {f.name: {"finish": found.get(v) or None} for v, f in files.items()})
    for v, notes in found.items():
        print(f"{v}: " + "; ".join(notes))
    print(f"{len(found)} of {len(files)} pictures held on finish" if found else "finish ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
