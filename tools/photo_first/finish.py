"""Finishing step for a kept rough still (owner 2026-11-29: roughs that are kept move on to upscaling and detailing).
2x AnimeSharp -> NoobAI detail pass at low denoise, held to the rough by the tile ControlNet so faces and poses don't
drift -> 2x AnimeSharp again. 1216x832 in, 3648x2496 out. Local fixes (fix_area.py) come BEFORE this, on the rough.
Run from the repo root:
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/finish.py ROUGH.png WHO STATE OUT.png [--tags "..."]"""
import argparse, asyncio, sys
from pathlib import Path

sys.path.insert(0, ".")
from narrator.design_sheets import UPSCALER
from narrator.designs import load_designs
from tools.imagegen import build

URL = "http://192.168.10.41:8188"
DENOISE, TILE = 0.35, (0.6, 0.9)  # detail pass strength; tile ControlNet (strength, end)
TILED = {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}


def finish_wf(image: str, text: str, subject: str, seed: int) -> dict:
    wf = build(text, "subject", False, "photorealistic, photo, 3d, realistic, text, logo, extra limbs, blurry, cleavage",
               "base", seed, subject=subject)
    del wf["5"]
    wf.update({
        "60": {"class_type": "LoadImage", "inputs": {"image": image}},
        "30": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "31": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["60", 0]}},
        "32": {"class_type": "ImageScaleBy", "inputs": {"image": ["31", 0], "upscale_method": "lanczos", "scale_by": 0.75}},
        "33": {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["32", 0], "vae": ["4", 2], **TILED}},
        "50": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "noob-sdxl-controlnet-tile.fp16.safetensors"}},
        "51": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["6", 0], "negative": ["7", 0], "control_net": ["50", 0],
               "image": ["32", 0], "strength": TILE[0], "start_percent": 0.0, "end_percent": TILE[1], "vae": ["4", 2]}},
        "8": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["3", 0], "vae": ["4", 2], **TILED}},
        "40": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["8", 0]}},
    })
    wf["3"]["inputs"].update(latent_image=["33", 0], denoise=DENOISE, steps=20, positive=["51", 0], negative=["51", 1])
    wf["9"]["inputs"].update(images=["40", 0], filename_prefix="nightwire_phototest/finished")
    return wf


async def main(a):
    from narrator.comfyui_backend import ComfyUIBackend
    from tools.image_studio import _subject
    d = load_designs()[a.who]
    subj = _subject(d)
    text = ", ".join(x for x in (subj, "solo", d.appearance, d.wardrobe[a.state].tags, a.tags,
                                 "anime screenshot coloring, cel shading, thick outlines, night, cyberpunk, high contrast, "
                                 "detailed face, detailed eyes, sharp focus") if x)
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=1800.0)
    name = await be.upload_image(f"finish-{a.rough.stem}.png", a.rough.read_bytes())
    a.out.write_bytes(await be.run_workflow(finish_wf(name, text, subj, a.seed)))
    print("finished", a.out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("rough", type=Path)
    p.add_argument("who")
    p.add_argument("state")
    p.add_argument("out", type=Path)
    p.add_argument("--tags", default="")
    p.add_argument("--seed", type=int, default=7)
    asyncio.run(main(p.parse_args()))
