"""Finish a rendered set view: a night sky behind the transparent sky, then a light NoobAI v-pred anime pass
(img2img, denoise 0.45, tile guide 0.5) with the house scene words."""
import io

import numpy as np
from PIL import Image

from narrator.design_sheets import SCENE_MOOD, _SCENE_NEGATIVE

POS = ("anime screenshot, anime coloring, cel shading, thick outlines, detailed background, scenery, no humans, "
       "narrow back alley in a Japanese city at night, glowing neon signs with japanese text, " + SCENE_MOOD)
NEG = ("worst quality, low quality, lowres, blurry, people, person, english text, latin letters, watermark, "
       "signature, smeared, distorted, " + _SCENE_NEGATIVE)
TOP, BOTTOM = (8, 10, 20), (24, 30, 48)   # night sky: near-black navy, a little lighter at the horizon


def night_sky(rgba: Image.Image) -> Image.Image:
    """The render over a vertical night gradient where it is transparent (the open sky has no geometry)."""
    w, h = rgba.size
    t = np.linspace(0, 1, h)[:, None, None]
    sky = (np.array(TOP) * (1 - t) + np.array(BOTTOM) * t).repeat(w, axis=1).astype(np.uint8)
    out = Image.fromarray(sky, "RGB")
    out.paste(rgba.convert("RGBA"), (0, 0), rgba.convert("RGBA"))
    return out


def graph(name: str, seed: int, denoise: float = 0.45) -> dict:
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "NoobAI-XL-Vpred-v1.0.safetensors"}},
        "2": {"class_type": "ModelSamplingDiscrete", "inputs": {"model": ["1", 0], "sampling": "v_prediction", "zsnr": True}},
        "3": {"class_type": "RescaleCFG", "inputs": {"model": ["2", 0], "multiplier": 0.6}},
        "4": {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -2}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": POS}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": NEG}},
        "7": {"class_type": "LoadImage", "inputs": {"image": name}},
        "8": {"class_type": "VAEEncode", "inputs": {"pixels": ["7", 0], "vae": ["1", 2]}},
        "9": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "noob-sdxl-controlnet-tile.fp16.safetensors"}},
        "10": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["5", 0], "negative": ["6", 0],
               "control_net": ["9", 0], "image": ["7", 0], "strength": 0.5, "start_percent": 0.0, "end_percent": 0.8,
               "vae": ["1", 2]}},
        "11": {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["10", 0], "negative": ["10", 1],
               "latent_image": ["8", 0], "seed": seed, "steps": 28, "cfg": 5.0, "sampler_name": "euler",
               "scheduler": "normal", "denoise": denoise}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["1", 2]}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "nightwire_set"}},
    }


async def finish(views: dict[str, Image.Image], seed: int, url: str) -> dict[str, bytes]:
    from narrator.comfyui_backend import ComfyUIBackend

    b = ComfyUIBackend(url, timeout=900)
    try:
        out = {}
        for name, im in views.items():
            buf = io.BytesIO()
            night_sky(im).save(buf, "PNG")
            up = await b.upload_image(f"nightwire_set_{name}.png", buf.getvalue())
            out[name] = await b.run_workflow(graph(up, seed), node="13")
        return out
    finally:
        await b._client.post("/free", json={"unload_models": True, "free_memory": True})
