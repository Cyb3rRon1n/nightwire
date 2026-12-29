"""Training set for one character's LoRA, built from the approved sheets and kept library stills (owner 2026-11-30: stills
must stay true to the character and the house style; a LoRA carries both into the anime step and the face pass).
Per outfit state: portrait, the 6 expression panels, the 3 turnaround views; plus every kept library still
of the character and close-up head crops of the portraits and stills (not the close-up shots: unreviewed and off-model; not the hero stills: their faces are the drift). Captions = trigger word + the design's own tags, so the LoRA answers to the prompts the pipeline already writes.
Panels the owner boxed or rejected on a review card (spec 2026-12-03-review-per-picture-marks) are left out, so a bad
panel never teaches the LoRA its mistake; each skip is printed with the owner's note. The same goes for panels I leave
out after looking at the set (lora_exclude.json: {who: {key: why}}, keys as in each set's manifest.json), and for an
outfit whose sheets have not passed the full-size check.
    .venv/bin/python tools/photo_first/lora_data.py WHO [WHO ...]   -> tools/photo_first/out/lora-data/<who>/"""
import json, os, sys, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, ".")
from narrator.designs import load_designs
from tools.review.producers import checked

DESIGN = Path("design-data")
OUT = Path(__file__).parent / "out" / "lora-data"
EXCLUDE = Path(__file__).with_name("lora_exclude.json")
# {who: {key: "tags"}}: things in one picture that are not the character (a cigarette in hand, a stray light),
# named in that caption so the LoRA learns them as promptable extras instead of part of the look (owner 2026-12-21)
EXTRA_TAGS = Path(__file__).with_name("lora_tags.json")
# The old November library stills trained in a different look; fresh start (owner 2026-12-22) leaves them out unless
# OLD_STILLS=1. The main reference and the fresh sheets are the training truth now.
LIBRARY = [DESIGN / "lab-archive/2026-11-06/world-page", DESIGN / "lab-archive/workdir/world-page"] if os.environ.get("OLD_STILLS") == "1" else []
STYLE = "anime screenshot coloring, cel shading, thick outlines"
VIEWS = ("front view", "side view, from side", "from behind, back view")
EXPR = ("expressionless, closed mouth", "smile, closed mouth", "angry, clenched teeth", "surprised, open mouth", "sad", "smirk")


def trigger(who: str) -> str:
    return "nw_" + who.split("-")[0]


def hit(boxes: list[tuple], crop: tuple) -> str | None:
    """The note of the first owner box (x0, y0, x1, y1, note) that overlaps crop (x0, y0, x1, y1), else None."""
    for x0, y0, x1, y1, note in boxes:
        if x0 < crop[2] and crop[0] < x1 and y0 < crop[3] and crop[1] < y1:
            return note or "marked"
    return None


def left_out(key: str, mine: dict) -> str | None:
    """Why this image is out by my own check: its key, or a key above it ("work/portrait" also drops its head crops)."""
    return next((why for k, why in mine.items() if key == k or key.startswith(k + "/")), None)


def turnaround_cuts(boxes: list[tuple], size: tuple) -> list[tuple]:
    """(key name, caption view, box) per training picture. Three separate figures give front, side and back; figures
    that touch can't be cut apart, so the whole sheet goes in once under an honest caption instead of a 'front view'
    that shows two or three people."""
    if len(boxes) == len(VIEWS):
        return [(n, v, b) for n, v, b in zip(("front", "side", "back"), VIEWS, boxes)]
    return [("sheet", "multiple views, turnaround, reference sheet", (0, 0, *size))]


def still_ok(name: str, keep: set, places: list[str], seen: set) -> bool:
    """A kept library still of the character: not a place's picture whose name merely contains the character's
    (mama-satos-izakaya), not an establishing shot, and not the same still again from the second library folder."""
    if name in seen or name not in keep or "establishing" in name or any(p in name for p in places):
        return False
    seen.add(name)
    return True


def strip_slots(widths: list[int], height: int) -> list[tuple]:
    """Where each single sits in its review strip (design_studio join_strip: side by side, in order)."""
    out, x = [], 0
    for w in widths:
        out.append((x, 0, x + w, height))
        x += w
    return out


def figures(im: Image.Image) -> list[Image.Image]:
    return [im.crop(b) for b in figure_boxes(im)]


def figure_boxes(im: Image.Image) -> list[tuple]:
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
        out.append((max(0, x0 - pad), max(0, int(y0) - pad), min(im.width, x1 + pad), min(im.height, int(y1) + pad)))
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


def store() -> dict:
    return json.load(urllib.request.urlopen("http://192.168.10.41:8080/designs/api/images", timeout=10))


def kept_ids(v: dict) -> set:
    return {k for k, r in v.items() if r.get("verdict") == "keep"}


def owner_boxes(v: dict) -> dict:
    """{resolved source path: [(x0, y0, x1, y1, note)]} from the owner's per-picture fixes and rejects."""
    from tools.review.marks import boxes_by_source, fix_marks
    src = DESIGN / "review" / "_site" / "sources.json"
    if not src.exists():
        print("warning: no review sources.json (run python -m tools.review build): boxed panels are not left out")
        return {}
    return {p.resolve(): b for p, b in boxes_by_source(fix_marks(v, json.loads(src.read_text()))).items()}


def build(who: str, keep: set, boxes: dict | None = None):
    d = load_designs()[who]
    out = OUT / who
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    t, n = trigger(who), 0
    boxes = boxes or {}
    mine = (json.loads(EXCLUDE.read_text()) if EXCLUDE.exists() else {}).get(who, {})
    extra = (json.loads(EXTRA_TAGS.read_text()) if EXTRA_TAGS.exists() else {}).get(who, {})
    manifest = {}
    marked = lambda f: boxes.get(Path(f).resolve(), [])  # noqa: E731

    def skip(f, what, note):
        print(f"skipped {f} {what}: {note}")

    def save(key: str, im: Image.Image, *tags: str):
        nonlocal n
        if why := left_out(key, mine):
            return print(f"left out {who} {key}: {why}")
        manifest[f"{n:03d}.png"] = key
        im = im.convert("RGB")
        s = 1024 / max(im.size) if max(im.size) > 1024 else 1
        im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(out / f"{n:03d}.png")
        (out / f"{n:03d}.txt").write_text(", ".join(x for x in (t, *tags, extra.get(key, "")) if x))
        n += 1

    if d.main_reference:  # docs/character-pipeline.md: only the main reference and the sheets drawn from it
        return from_reference(who, d, save, out, manifest)
    for state, w in d.wardrobe.items():
        base = DESIGN / who / "wardrobe" / state
        if not (base / "portrait.png").exists():
            continue
        if not checked(who, state, base):
            print(f"left out {who} {state}: sheets not checked")
            continue
        pim = Image.open(base / "portrait.png")
        if note := hit(marked(base / "portrait.png"), (0, 0, *pim.size)):
            skip(base / "portrait.png", "portrait", note)
        else:
            save(f"{state}/portrait", pim, d.appearance, w.tags, "portrait, upper body, looking at viewer", STYLE)
            for i, h in enumerate(heads(pim)):
                save(f"{state}/portrait/head{i}", h, d.appearance, "close-up, face, portrait, looking at viewer", STYLE)
        ex = Image.open(base / "expressions.png")
        pw, ph = ex.width // 3, ex.height // 2
        for i, e in enumerate(EXPR):
            x, y = (i % 3) * pw, (i // 3) * ph
            crop = (x, y + ph // 14, x + pw, y + ph)
            if note := hit(marked(base / "expressions.png"), crop):
                skip(base / "expressions.png", f"panel {i + 1} ({e})", note)
                continue
            save(f"{state}/expressions/{i + 1}", ex.crop(crop), d.appearance, e, "close-up, face, grey background", STYLE)
        from narrator.design_sheets import BODY_VIEWS, HEAD_ANGLES
        for sub, angles, frame in (("headangles", HEAD_ANGLES, "portrait, head and shoulders, grey background"),
                                   ("views", BODY_VIEWS, "full body, standing, grey background")):
            have = [(label, angle, Image.open(f)) for label, angle in angles
                    if (f := base / sub / f"{label.lower().replace(' ', '-')}.png").exists()]
            slots = strip_slots([im.width for *_, im in have], max((im.height for *_, im in have), default=0))
            for (label, angle, im), slot in zip(have, slots):
                if note := hit(marked(base / f"{sub}.png"), slot):
                    skip(base / f"{sub}.png", label, note)
                    continue
                save(f"{state}/{sub}/{label.lower().replace(' ', '-')}", im, d.appearance, w.tags if sub == "views" else "", frame, angle, STYLE)
        tim = Image.open(base / "turnaround.png")
        for name, view, box in turnaround_cuts(figure_boxes(tim), tim.size):
            if note := hit(marked(base / "turnaround.png"), box):
                skip(base / "turnaround.png", view, note)
                continue
            save(f"{state}/turnaround/{name}", tim.crop(box), d.appearance, w.tags, "full body, standing", view, "grey background, simple background", STYLE)
    places = [s for s, x in load_designs().items() if x.kind != "character"]
    seen = set()
    for lib in LIBRARY:
        for f in sorted(lib.glob(f"*{who}*-full.jpg")):
            if still_ok(f.name.removesuffix("-full.jpg"), keep, places, seen):
                if note := hit(marked(f), (0, 0, 10 ** 6, 10 ** 6)):
                    skip(f, "kept still", note)
                    continue
                key = "still/" + f.name.removesuffix("-full.jpg")
                save(key, Image.open(f), d.appearance, "night, cyberpunk, scenery", STYLE)
                found = heads(Image.open(f), 256)
                for i, h in enumerate(found if len(found) == 1 else []):  # several big heads: a crowd, or not all hers
                    save(f"{key}/head{i}", h, d.appearance, "close-up, face, night, cyberpunk", STYLE)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(who, n, "images ->", out)


PIER_STYLE = "anime screenshot, anime coloring, soft cel shading, thin lineart, low contrast, muted colors"
SHEET_VIEWS = {"front": "front view, looking at viewer", "tqf": "three-quarter view, looking at viewer", "side": "from side, profile",
               "tqb": "from behind, three-quarter view, facing away", "back": "from behind, back view, facing away"}


HEAD_VIEWS = {"front": "looking at viewer", "three-quarter": "three-quarter view", "profile": "from side, profile",
              "from-above": "from above", "from-below": "from below"}
VIEW_FILES = {"front": "front", "tqf": "three-quarter-front", "side": "side", "tqb": "three-quarter-back", "back": "back"}


def fresh_outfits(who: str, states) -> set:
    """Outfits whose fresh set passed (fresh.json, written only by tools.fresh_set): their head angles and expressions
    were drawn from the main reference and kept, so they train too. An older entry without WHO:OUTFIT covers every outfit."""
    f = DESIGN / who / "fresh.json"
    if not f.exists():
        return set()
    panel = json.loads(f.read_text()).get("panel", [])
    return {p.split(":", 1)[1] for p in panel if p.startswith(who + ":")} or (set(states) if panel else set())


def body_view(base: Path, view: str) -> Path | None:
    """One body view of an outfit: the installed five-view sheet first, else the single views of an older install."""
    return next((f for f in (base / "sheet" / f"{view}.png", base / "views" / f"{VIEW_FILES[view]}.png") if f.exists()), None)


def from_reference(who: str, d, save, out: Path, manifest: dict) -> None:
    """The main reference (counted as a still, so SCENE_REPEATS weights it) with its head crop, plus every installed
    five-view sheet (wardrobe/<outfit>/sheet/, tools/install_sheet.py, else views/). For outfits whose fresh set passed
    (2026-12-22 fresh start) also the kept head angles and expressions; the older portraits and stills stay out: they
    disagree with the reference (owner 2026-12-20)."""
    ref = Image.open(d.main_reference)
    key = "still/main-reference"
    save(key, ref, d.appearance, "night, cyberpunk, scenery", PIER_STYLE)
    for i, h in enumerate(heads(ref, 160)[:1]):
        save(f"{key}/head{i}", h, d.appearance, "close-up, face, night, cyberpunk", PIER_STYLE)
    fresh = fresh_outfits(who, d.wardrobe)
    for state, w in d.wardrobe.items():
        base = DESIGN / who / "wardrobe" / state
        for view, caption in SHEET_VIEWS.items():
            if f := body_view(base, view):
                im = Image.open(f)
                save(f"{state}/sheet/{view}", im, d.appearance, w.tags, "full body, standing", caption, "dark background, simple background", PIER_STYLE)
                if view in ("front", "tqf"):
                    for i, h in enumerate(heads(im)[:1]):
                        save(f"{state}/sheet/{view}/head{i}", h, d.appearance, "close-up, face", caption, PIER_STYLE)
        if state not in fresh:
            continue
        for name, caption in HEAD_VIEWS.items():
            if (f := base / "headangles" / f"{name}.png").exists():
                save(f"{state}/headangles/{name}", Image.open(f), d.appearance, w.tags, "portrait, head and shoulders", caption, "simple background", PIER_STYLE)
        for f in sorted((base / "expressions").glob("*.png")):
            save(f"{state}/expressions/{f.stem}", Image.open(f), d.appearance, w.tags, "portrait, head and shoulders, looking at viewer",
                 f.stem.replace("-", " ") + " expression", "simple background", PIER_STYLE)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(who, len(manifest), "images ->", out)


if __name__ == "__main__":
    v = store()
    k, b = kept_ids(v), owner_boxes(v)
    for w in sys.argv[1:]:
        build(w, k, b)
