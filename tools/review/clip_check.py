"""Automatic checks on a video card before the owner sees it (owner 2026-12-09: "yes yes continue to build").

python -m tools.review.clip_check FOLDER --still STILL
FOLDER is an experiments card (manifest.json); STILL is the approved still the clips start from. A matte beside it
(<still>.matte.png, tools.loop_still) says where she is. Writes checks.json {video file: {"notes", "numbers"}}, which the card
shows as plain lines. A note means "look here", not "failed".

Calibrated on the 2026-12-08/09 Rin alley loops:
- outfit colour: her yellow stripe vanished in two clips (dropped to 16-21% of the still's yellow for about 1 s) and held
  in the rest (43% or more, never under 30%). Flagged when a colour stays under 30% for a quarter second or longer.
  DINOv2 patch similarity was tried and rejected: a turn or a lifted leg scores as low as a lost stripe.
- movement: the near-static Wan clip moved 11 a second on her, the calm clips 25 or more. Under 15 is "barely moves".
  Whether movement looks natural is not measured here; nothing simple told the "mannequin" clip from the liked one.
- brightness: Wan 2.2 Q4 clips end 5-6% brighter than they start, so they pop at every wrap; the others stay within 2.5%.
  Flagged over 3.5%.
- seam: the last frame against the first, against the clip's own frame-to-frame change (floor 1, codec noise is ~1.6).
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

BINS = 12  # 30 degrees of hue each
HUE = ["red", "yellow", "yellow-green", "green", "green", "teal", "cyan", "blue", "blue", "purple", "magenta", "pink"]
KEY_SHARE = 0.002  # a colour counts as part of her outfit above this share of her box
FADE, FADE_SECONDS = 0.30, 0.25
STILL_PER_SECOND = 15.0
SEAM_TIMES, SEAM_FLOOR = 3.0, 1.0
POP = 3.5  # percent; Wan 2.2 Q4 ends 5-6% brighter than it starts (a pop at every wrap), the others 2.5% or less


def cover(img: np.ndarray, w: int, h: int) -> np.ndarray:
    """Scale to fill w x h and centre-crop, as ComfyUI's ImageScale(crop="center") does to the start frame."""
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    r = cv2.resize(img, (round(iw * s), round(ih * s)), interpolation=cv2.INTER_AREA)
    y, x = (r.shape[0] - h) // 2, (r.shape[1] - w) // 2
    return r[y:y + h, x:x + w]


def read_video(path: Path) -> tuple[np.ndarray, float]:
    """BGR frames (N, H, W, 3) and fps."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip().split(",")
    w, h = int(p[0]), int(p[1])
    num, _, den = p[2].partition("/")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3), float(num) / float(den or 1)


def _hues(bgr: np.ndarray, area: int) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    vivid = (hsv[..., 1] > 110) & (hsv[..., 2] > 90)
    return np.bincount(hsv[..., 0][vivid].astype(int) * BINS // 180, minlength=BINS) / area


def _longest_run(flags: np.ndarray) -> tuple[int, int]:
    """Length and start of the longest run of True."""
    best = start = run = 0
    for i, f in enumerate(flags):
        run = run + 1 if f else 0
        if run > best:
            best, start = run, i - run + 1
    return best, start


def measure(frames: np.ndarray, still: np.ndarray, matte: np.ndarray, fps: float) -> dict:
    """Numbers for one clip. `still` and `matte` are any size; they are fitted to the frames like the start frame was."""
    n, h, w = frames.shape[:3]
    ref = cover(still, w, h)
    m = cover(matte.astype(np.uint8) * 255, w, h) > 127
    ys, xs = np.nonzero(m)
    pad = int(0.15 * (ys.max() - ys.min() + 1))
    y0, y1, x0, x1 = max(0, ys.min() - pad), min(h, ys.max() + pad + 1), max(0, xs.min() - pad), min(w, xs.max() + pad + 1)
    area = (y1 - y0) * (x1 - x0)
    mine = _hues(np.where(m[..., None], ref, 0)[y0:y1, x0:x1], area)  # her colours only, the street left out
    colours = []
    for b in (b for b in range(BINS) if mine[b] > KEY_SHARE):
        kept = np.array([_hues(f[y0:y1, x0:x1], area)[b] for f in frames]) / mine[b]
        run, start = _longest_run(kept < FADE)
        colours.append({"colour": HUE[b], "lowest": round(float(kept.min()), 2), "low_seconds": round(run / fps, 2),
                        "at": round((start + run / 2) / fps, 1)})
    body = cv2.dilate(m.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    f32 = frames.astype(np.float32)
    steps = np.abs(np.diff(f32, axis=0))[:, body].mean(axis=(1, 2)) if n > 1 else np.zeros(1)
    seam = float(np.abs(f32[-1] - f32[0]).mean())
    light = f32.reshape(n, -1).mean(axis=1)
    return {"colours": colours, "movement": round(float(steps.mean() * fps), 1),
            "brightness_change": round(float(100 * (light[-1] - light[0]) / max(light[0], 1.0)), 1),
            "seam": round(seam / max(float(np.abs(np.diff(f32, axis=0)).mean()) if n > 1 else 0, SEAM_FLOOR), 2)}


def notes(m: dict) -> list[str]:
    """Plain lines for the card; empty when nothing needs a look."""
    out = [f"her {c['colour']} outfit detail fades (to {round(c['lowest'] * 100)}% for {c['low_seconds']:.1f} s, around {c['at']} s)"
           for c in m["colours"] if c["low_seconds"] >= FADE_SECONDS]
    if m["movement"] < STILL_PER_SECOND:
        out.append("she barely moves")
    if abs(m.get("brightness_change", 0)) > POP:
        out.append(f"brightness pops where the loop wraps ({m['brightness_change']:+.1f}% from start to end)")
    if m["seam"] > SEAM_TIMES:
        out.append("visible jump where the loop wraps")
    return out


def load_matte(still: Path) -> np.ndarray:
    from tools.loop_still.matte import matte_path
    a = cv2.imread(str(matte_path(still)), cv2.IMREAD_GRAYSCALE)
    if a is None:
        raise FileNotFoundError(f"no matte beside {still} (make one with python -m tools.loop_still)")
    return a > 127


def check_folder(folder: Path, still: Path) -> dict:
    folder, still = Path(folder), Path(still)
    d = json.loads((folder / "manifest.json").read_text())
    img, matte = cv2.imread(str(still)), load_matte(still)
    out = {}
    for f in d["files"]:
        if Path(f).suffix.lower() in (".mp4", ".webm", ".mov", ".mkv"):
            frames, fps = read_video(folder / f)
            m = measure(frames, img, matte, fps)
            out[Path(f).name] = {"notes": notes(m), "numbers": m}
    (folder / "checks.json").write_text(json.dumps(out, indent=1))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.review.clip_check")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--still", type=Path, required=True)
    a = ap.parse_args(argv)
    for name, r in check_folder(a.folder, a.still).items():
        print(f"{name}: " + ("; ".join(r["notes"]) or "nothing to flag"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
