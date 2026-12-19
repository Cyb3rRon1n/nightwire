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


def add_lora(wf: dict, lora: str | None, weight: float = 0.8) -> dict:
    """Route every use of the checkpoint's model and clip through the character's LoRA (v12, 2026-11-30)."""
    if not lora:
        return wf
    for node in wf.values():
        for k, v in node["inputs"].items():
            if v == ["4", 0]:
                node["inputs"][k] = ["80", 0]
            elif v == ["4", 1]:
                node["inputs"][k] = ["80", 1]
    wf["80"] = {"class_type": "LoraLoader", "inputs": {"model": ["4", 0], "clip": ["4", 1], "lora_name": lora,
                                                         "strength_model": weight, "strength_clip": weight}}
    return wf


HOUSE = "nw_house.safetensors"  # house-style LoRA: the drawing of the owner's pier-like picks (owner kept 2026-12-19)
HOUSE_NIGHT = (", (dark:1.2), (night:1.2), dim lighting, deep shadows, low key",  # it brightens scenes on its own
               ", (daylight:1.3), (bright:1.2), sunlight, overexposed, washed out, high key")


def add_house(wf: dict, weight: float) -> dict:
    """Chain the house-style LoRA after whatever feeds the model now (the character's LoRA "80", else the checkpoint)."""
    if not weight:
        return wf
    src = "80" if "80" in wf else "4"
    for node in wf.values():
        for k, v in node["inputs"].items():
            if v in ([src, 0], [src, 1]):
                node["inputs"][k] = ["81", v[1]]
    wf["81"] = {"class_type": "LoraLoader", "inputs": {"model": [src, 0], "clip": [src, 1], "lora_name": HOUSE,
                                                         "strength_model": weight, "strength_clip": weight}}
    return wf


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
    trig = f"nw_{a.who.split('-')[0]}" if a.lora else ""
    text = ", ".join(x for x in (trig, subj, "solo", d.appearance, d.wardrobe[a.state].tags, a.tags,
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
            fw = add_lora(face_workflow(_join(trig, pos, SCENE_MOOD), neg, d.seed, crop), a.lora, a.lora_weight)
            rough = paste_face(rough, await be.run_workflow(fw), box)
            print("face pass", box, flush=True)
        else:
            print("no head found, face pass skipped", flush=True)
    name = await be.upload_image(f"finish-{a.rough.stem}.png", rough)
    a.out.write_bytes(await be.run_workflow(add_lora(finish_wf(name, text, subj, a.seed, a.denoise, (a.tile, TILE[1])), a.lora, a.lora_weight)))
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
    p.add_argument("--lora", default=None, help="the character's LoRA (nw_<who>.safetensors) for the face and detail passes")
    p.add_argument("--lora-weight", type=float, default=0.8)
    asyncio.run(main(p.parse_args()))
