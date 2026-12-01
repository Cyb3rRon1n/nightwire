"""Training set for one character's LoRA, built from the approved sheets and kept library stills (owner 2026-11-30: stills
must stay true to the character and the house style; a LoRA carries both into the anime step and the face pass).
Per outfit state: portrait, the 6 expression panels, the 3 turnaround views; plus every kept library still
of the character and close-up head crops of the portraits and stills (not the close-up shots: unreviewed and off-model; not the hero stills: their faces are the drift). Captions = trigger word + the design's own tags, so the LoRA answers to the prompts the pipeline already writes.
    .venv/bin/python tools/photo_first/lora_data.py WHO [WHO ...]   -> tools/photo_first/out/lora-data/<who>/"""
import json, sys, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, ".")
from narrator.designs import load_designs

DESIGN = Path("design-data")
OUT = Path(__file__).parent / "out" / "lora-data"
LIBRARY = [DESIGN / "lab-archive/2026-11-06/world-page", DESIGN / "lab-archive/workdir/world-page"]
STYLE = "anime screenshot coloring, cel shading, thick outlines"
VIEWS = ("front view", "side view, from side", "from behind, back view")
EXPR = ("expressionless, closed mouth", "smile, closed mouth", "angry, clenched teeth", "surprised, open mouth", "sad", "smirk")


def trigger(who: str) -> str:
    return "nw_" + who.split("-")[0]


def figures(im: Image.Image) -> list[Image.Image]:
    """The turnaround's figures, left to right, split where a column is plain background."""
    a = np.asarray(im.convert("RGB")).astype(int)
    bg = np.median(a[:20, :20].reshape(-1, 3), axis=0)
    busy = (np.abs(a - bg).sum(axis=2) > 40)
    cols = busy.sum(axis=0) > 5
    runs, start = [], None
    for x, c in enumerate(list(cols) + [False]):
        if c and start is None:
            start = x
        elif not c and start is not None:
            if x - start > 80:
                runs.append((start, x))
            start = None
    out = []
    for x0, x1 in runs:
        rows = np.where(busy[:, x0:x1].any(axis=1))[0]
        y0, y1 = rows[0], rows[-1]
        pad = 40
        out.append(im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad))))
    return out


def heads(im: Image.Image, smallest: int = 384) -> list[Image.Image]:
    """Close-up head crops big enough to teach the small marks (glasses, stubble, grey temples) at full resolution."""
    from imgutils.detect import detect_heads
    out = []
    for (x0, y0, x1, y1), *_ in detect_heads(im):
        pad = (x1 - x0) // 3
        box = (max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad))
        if min(box[2] - box[0], box[3] - box[1]) >= smallest:
            out.append(im.crop(box))
    return out


def kept_ids() -> set:
    v = json.load(urllib.request.urlopen("http://192.168.10.41:8080/designs/api/images", timeout=10))
    return {k for k, r in v.items() if r.get("verdict") == "keep"}


def build(who: str, keep: set):
    d = load_designs()[who]
    out = OUT / who
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    t, n = trigger(who), 0

    def save(im: Image.Image, *tags: str):
        nonlocal n
        im = im.convert("RGB")
        s = 1024 / max(im.size) if max(im.size) > 1024 else 1
        im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(out / f"{n:03d}.png")
        (out / f"{n:03d}.txt").write_text(", ".join(x for x in (t, *tags) if x))
        n += 1

    for state, w in d.wardrobe.items():
        base = DESIGN / who / "wardrobe" / state
        if not (base / "portrait.png").exists():
            continue
        save(Image.open(base / "portrait.png"), d.appearance, w.tags, "portrait, upper body, looking at viewer", STYLE)
        for h in heads(Image.open(base / "portrait.png")):
            save(h, d.appearance, "close-up, face, portrait, looking at viewer", STYLE)
        ex = Image.open(base / "expressions.png")
        pw, ph = ex.width // 3, ex.height // 2
        for i, e in enumerate(EXPR):
            x, y = (i % 3) * pw, (i // 3) * ph
            save(ex.crop((x, y + ph // 14, x + pw, y + ph)), d.appearance, e, "close-up, face, grey background", STYLE)
        from narrator.design_sheets import BODY_VIEWS, HEAD_ANGLES
        for sub, angles, frame in (("headangles", HEAD_ANGLES, "portrait, head and shoulders, grey background"),
                                   ("views", BODY_VIEWS, "full body, standing, grey background")):
            for label, angle in angles:
                if (f := base / sub / f"{label.lower().replace(' ', '-')}.png").exists():
                    save(Image.open(f), d.appearance, w.tags if sub == "views" else "", frame, angle, STYLE)
        for view, fig in zip(VIEWS, figures(Image.open(base / "turnaround.png"))):
            save(fig, d.appearance, w.tags, "full body, standing", view, "grey background, simple background", STYLE)
    for lib in LIBRARY:
        for f in sorted(lib.glob(f"*{who}*-full.jpg")):
            if f.name.replace("-full.jpg", "") in keep and "establishing" not in f.name:
                save(Image.open(f), d.appearance, "night, cyberpunk, scenery", STYLE)
                for h in heads(Image.open(f), 256):
                    save(h, d.appearance, "close-up, face, night, cyberpunk", STYLE)
    print(who, n, "images ->", out)


if __name__ == "__main__":
    k = kept_ids()
    for w in sys.argv[1:]:
        build(w, k)
