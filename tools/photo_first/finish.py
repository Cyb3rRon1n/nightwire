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
DENOISE, TILE = 0.35, (0.6, 0.9)  # detail pass strength; tile ControlNet (strength, end). First finishes (2026-11-29)
# used these and the owner saw no difference ("look the same"): --denoise/--tile/--face are the knobs being tested.
TILED = {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}


def finish_wf(image: str, text: str, subject: str, seed: int, denoise: float = DENOISE, tile: tuple = TILE) -> dict:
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
               "image": ["32", 0], "strength": tile[0], "start_percent": 0.0, "end_percent": tile[1], "vae": ["4", 2]}},
        "8": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["3", 0], "vae": ["4", 2], **TILED}},
        "40": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["8", 0]}},
    })
    wf["3"]["inputs"].update(latent_image=["33", 0], denoise=denoise, steps=20, positive=["51", 0], negative=["51", 1])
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
    rough = a.rough.read_bytes()
    if a.face:  # redraw the head at 1024 px first: in a full-body still the face is ~60 px and can't resolve on its own
        from narrator.design_sheets import SCENE_MOOD, _join, face_workflow, portrait_prompt
        from tools.scene_images import face_box, paste_face
        box = face_box(rough)
        if box:
            from PIL import Image
            import io
            buf = io.BytesIO()
            Image.open(io.BytesIO(rough)).convert("RGB").crop(box).resize((1024, 1024), Image.LANCZOS).save(buf, "PNG")
            crop = await be.upload_image(f"finish-face-{a.rough.stem}.png", buf.getvalue())
            pos, neg = portrait_prompt(d, a.state)
            rough = paste_face(rough, await be.run_workflow(face_workflow(_join(pos, SCENE_MOOD), neg, d.seed, crop)), box)
            print("face pass", box, flush=True)
        else:
            print("no head found, face pass skipped", flush=True)
    name = await be.upload_image(f"finish-{a.rough.stem}.png", rough)
    a.out.write_bytes(await be.run_workflow(finish_wf(name, text, subj, a.seed, a.denoise, (a.tile, TILE[1]))))
    print("finished", a.out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("rough", type=Path)
    p.add_argument("who")
    p.add_argument("state")
    p.add_argument("out", type=Path)
    p.add_argument("--tags", default="")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--denoise", type=float, default=DENOISE, help="detail pass strength (more = more new detail, more drift)")
    p.add_argument("--tile", type=float, default=TILE[0], help="how hard the tile ControlNet holds the rough")
    p.add_argument("--face", action="store_true", help="redraw the face large before upscaling")
    asyncio.run(main(p.parse_args()))
