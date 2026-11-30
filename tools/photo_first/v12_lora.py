"""v12: the anime step (and later the face pass) with the character's own LoRA, so identity and the house look come from
the approved sheets instead of tags alone (owner 2026-11-30: faces drift, Rin's face reads as another art style).
Run from the repo root:
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v12_lora.py SHOT PHOTO_SEED LORA WEIGHT [SEED ...]"""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v6_posed_anime as v6
import v11_hero  # noqa: F401  registers the hero shots in v5.SHOTS
from finish import add_lora

OUT = Path(__file__).parent / "out" / "v12"


async def main(name, photo_seed, lora, weight, seeds):
    import json
    from narrator.comfyui_backend import ComfyUIBackend
    s, d = v6.SHOTS[name], OUT / name
    d.mkdir(parents=True, exist_ok=True)
    photo, depth = v6.V5 / name / f"photo-{photo_seed}.png", v6.V5 / name / f"photo-{photo_seed}.depth.png"
    be = ComfyUIBackend(base_url=v6.URL, profile="noobai", timeout=900.0)
    back = json.loads((v6.V5 / name / "board.pose.json").read_text())[name].get("back", False)
    pose = await be.upload_image(f"v6-{name}-pose.png", (v6.V5 / name / "board.pose.png").read_bytes())
    pn = await be.upload_image(f"v6-{name}-photo-{photo_seed}.png", photo.read_bytes())
    dn = await be.upload_image(f"v6-{name}-pdepth-{photo_seed}.png", depth.read_bytes())
    tag = Path(lora).stem
    for seed in seeds:
        out = d / f"anime-{photo_seed}-{seed}-{tag}-{weight}.png"
        wf = v6.anime_wf(s, pn, dn, pose, seed, back)
        wf["6"]["inputs"]["text"] = f"nw_{s['who'].split('-')[0]}, " + wf["6"]["inputs"]["text"]
        out.write_bytes(await be.run_workflow(add_lora(wf, lora, weight)))
        print(name, seed, out.name, flush=True)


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
