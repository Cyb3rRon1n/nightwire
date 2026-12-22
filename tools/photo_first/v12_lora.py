"""v12: the anime step (and later the face pass) with the character's own LoRA, so identity and the house look come from
the approved sheets instead of tags alone (owner 2026-11-30: faces drift, Rin's face reads as another art style).
Run from the repo root:
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v12_lora.py SHOT PHOTO_SEED LORA WEIGHT [SEED ...]
HOUSE=1 adds the kept library stills' look (medium-dark words + style reference); HOUSE_W sets the reference weight."""
import asyncio, os, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v6_posed_anime as v6
import v11_hero  # noqa: F401  registers the hero shots in v5.SHOTS
from finish import add_lora

OUT = Path(__file__).parent / "out" / "v12"
LIB = Path("design-data/lab-archive")


async def main(name, photo_seed, lora, weight, seeds):
    import json
    from narrator.comfyui_backend import ComfyUIBackend
    s, d = v6.SHOTS[name], OUT / name
    d.mkdir(parents=True, exist_ok=True)
    photo, depth = v6.V5 / name / f"photo-{photo_seed}.png", v6.V5 / name / f"photo-{photo_seed}.depth.png"
    be = ComfyUIBackend(base_url=v6.URL, profile="noobai", timeout=900.0)
    back = json.loads((v6.V5 / name / "board.pose.json").read_text())[name].get("back", False)
    pose = await be.upload_image(f"v6-{name}-pose.png", (v6.V5 / name / "board.pose.png").read_bytes())
    ref = house_ref(s["who"], s.get("state", "work")) if HOUSE else None
    pn = await be.upload_image(f"v6-{name}-photo-{photo_seed}{'-graded' if ref else ''}.png",
                               grade(photo, ref) if ref else photo.read_bytes())
    dn = await be.upload_image(f"v6-{name}-pdepth-{photo_seed}.png", depth.read_bytes())
    tag = Path(lora).stem
    for seed in seeds:
        out = d / f"anime-{photo_seed}-{seed}-{tag}-{weight}{'-house2' if HOUSE else ''}.png"
        wf = v6.anime_wf(s, pn, dn, pose, seed, back)
        wf["6"]["inputs"]["text"] = f"nw_{s['who'].split('-')[0]}, " + wf["6"]["inputs"]["text"]
        wf = add_lora(wf, lora, weight)
        if HOUSE:
            await house(be, wf, ref)
        out.write_bytes(await be.run_workflow(wf))
        print(name, seed, out.name, flush=True)


HOUSE = os.environ.get("HOUSE") == "1"


def house_ref(who, state="work"):
    """The character's main reference (fresh start 2026-12-22: not the old library stills); else their portrait."""
    from narrator.designs import load_designs
    main = Path(load_designs()[who].main_reference or "")
    ref = main if main.is_file() else Path("design-data") / who / "wardrobe" / state / "portrait.png"
    print("house reference:", ref, flush=True)
    return ref


def grade(photo, ref) -> bytes:
    """The photo recoloured to the kept still's light (Lab mean and spread per channel): the anime step keeps the photo's
    colours at denoise 0.7, so words alone could not darken a bright magenta room (2026-11-30 test)."""
    import io
    import numpy as np
    from PIL import Image
    from skimage import color
    a = color.rgb2lab(np.asarray(Image.open(photo).convert("RGB")) / 255)
    b = color.rgb2lab(np.asarray(Image.open(ref).convert("RGB")) / 255)
    a = (a - a.mean((0, 1))) / (a.std((0, 1)) + 1e-6) * b.std((0, 1)) + b.mean((0, 1))
    out = io.BytesIO()
    Image.fromarray((np.clip(color.lab2rgb(a), 0, 1) * 255).astype("uint8")).save(out, "PNG")
    return out.getvalue()


async def house(be, wf, ref):
    """The kept library stills' look (owner 2026-11-30: "i want be same as kept"): the approved medium-dark scene words and
    negatives (narrator/design_sheets.py SCENE_MOOD, which the photo route never used; it asked for "high contrast"), and
    the character's own kept still as a style reference through the same IPAdapter the library scenes used."""
    from narrator import design_sheets as ds
    wf["6"]["inputs"]["text"] = wf["6"]["inputs"]["text"].replace(", high contrast", "") + ", " + ds.SCENE_MOOD
    wf["7"]["inputs"]["text"] += ", " + ds._SCENE_NEGATIVE
    if ref:
        name = await be.upload_image(f"house-{ref.name}", ref.read_bytes())
        wf["60"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "noobIPAMARK1_mark1.safetensors"}}
        wf["61"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip-vision_vit-g.safetensors"}}
        wf["62"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        wf["63"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": wf["3"]["inputs"]["model"], "ipadapter": ["60", 0],
                    "image": ["62", 0], "clip_vision": ["61", 0], "weight": float(os.environ.get("HOUSE_W", 0.6)),
                    "weight_type": "style transfer", "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0,
                    "embeds_scaling": "V only"}}
        wf["3"]["inputs"]["model"] = ["63", 0]


def photos(name) -> int:
    """New shots: v11's guides and three photos, best by the pose check."""
    v11_hero.guides(name)
    asyncio.run(v11_hero.v5.photos(name, [11, 22, 33]))
    scores = {k: v6.check(name, v6.V5 / name / f"photo-{k}.png") for k in (11, 22, 33)}
    heads = {k: head_area(v6.V5 / name / f"photo-{k}.png") for k in scores}
    print(name, "photos", scores, "head area", heads, flush=True)
    # fewest problems first; ties go to the biggest face (2026-11-30: a pass-all tie picked a small ghostly Ayame)
    return min(scores, key=lambda k: (len(scores[k]), -heads[k]))


def head_area(path) -> float:
    """Largest detected head as a share of the frame (0 if none)."""
    from imgutils.detect import detect_heads
    from PIL import Image
    im = Image.open(path)
    return max(((b[2] - b[0]) * (b[3] - b[1]) / (im.width * im.height) for b, _, _ in detect_heads(im)), default=0.0)


if __name__ == "__main__":
    a = sys.argv[1:]  # SHOT PHOTO_SEED (0 = make new photos) LORA WEIGHT [SEED ...]
    try:
        seed = int(a[1]) or photos(a[0])
        if not (v6.V5 / a[0] / f"photo-{seed}.depth.png").exists():
            from tools.shorts.plate_camera import depth_map
            depth_map(v6.V5 / a[0] / f"photo-{seed}.png").save(v6.V5 / a[0] / f"photo-{seed}.depth.png")
        asyncio.run(main(a[0], seed, a[2], float(a[3]), [int(x) for x in a[4:]] or [5, 6]))
    finally:
        v6.v1.comfy_free()
