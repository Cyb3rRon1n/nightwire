"""v9 test: Z-Image-Turbo (6B, Apache-2.0) + Fun ControlNet Union 2.1 lite for the PHOTO step, in place of RealVisXL +
Union ProMax. Same plates, grey-figure guides (pose + depth from v8) and prompts; the anime step stays v6's locked NoobAI
recipe, so only the photo model changes. Picked 2026-11-29 for its stronger text encoder (Qwen3-4B): the weak points
are hands, props and prompt adherence (phone in the LEFT hand, leaning on a machine, eating a skewer).
Run after v8: .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v9_zimage.py [SHOT ...]"""
import asyncio, json, sys, traceback
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v8_overnight as v8  # registers the v8 shots and points v5/v6 at out/v8 (guides are reused from there)
import v6_posed_anime as v6
import v1_whole_plate as v1

OUT = Path(__file__).parent / "out" / "v9"
SHOTS = ["rin-bed-phone", "ayame-vending", "kaede-yakitori"]
POSE, DEPTH = (0.85, 0.8), (0.5, 0.6)  # (strength, end)


def photo_wf(plate, depth, pose, text, seed, denoise=0.75):
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_bf16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8_mixed.safetensors", "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "ModelPatchLoader", "inputs": {"name": "Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors"}},
        "5": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.0}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["2", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "11": {"class_type": "LoadImage", "inputs": {"image": plate}},
        "12": {"class_type": "ImageScale", "inputs": {"image": ["11", 0], "upscale_method": "lanczos", "width": 1216, "height": 832, "crop": "center"}},
        "13": {"class_type": "VAEEncode", "inputs": {"pixels": ["12", 0], "vae": ["3", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": "nightwire_phototest/v9-zimage", "images": ["8", 0]}},
    }
    model = ["5", 0]
    for base, img, (st, end) in ((20, pose, POSE), (30, depth, DEPTH)):
        wf[str(base)] = {"class_type": "LoadImage", "inputs": {"image": img}}
        wf[str(base + 1)] = {"class_type": "ImageScale", "inputs": {"image": [str(base), 0], "upscale_method": "lanczos",
                             "width": 1216, "height": 832, "crop": "center"}}
        wf[str(base + 2)] = {"class_type": "ZImageFunControlnet", "inputs": {"model": model, "model_patch": ["4", 0], "vae": ["3", 0],
                             "strength": st, "image": [str(base + 1), 0], "start_percent": 0.0, "end_percent": end}}
        model = [str(base + 2), 0]
    wf["9"] = {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
               "denoise": denoise, "model": model, "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["13", 0]}}
    return wf


async def photos(name, seeds):
    from narrator.comfyui_backend import ComfyUIBackend
    s, g, d = v8.SHOTS[name], v8.OUT / name, OUT / name
    d.mkdir(parents=True, exist_ok=True)
    be = ComfyUIBackend(base_url=v8.v5.URL, profile="noobai", timeout=1800.0)
    up = [await be.upload_image(f"v9-{name}-{k}.png", b) for k, b in
          (("plate", s["plate"].read_bytes()), ("depth", (g / "depth-guide.png").read_bytes()), ("pose", (g / "board.pose.png").read_bytes()))]
    # Z-Image wants long, concrete prompts; v8's photo prompts already are
    for seed in seeds:
        (d / f"photo-{seed}.png").write_bytes(await be.run_workflow(photo_wf(*up, s["photo"], seed)))
        print(name, "zimage photo", seed, flush=True)


def run(name):
    asyncio.run(photos(name, [11, 22, 33]))
    # check + anime step read their photo from v6.V5/<name>: point it at v9, but keep the v8 guides (pose json/png)
    for f in ("board.pose.json", "board.pose.png"):
        (OUT / name / f).write_bytes((v8.OUT / name / f).read_bytes())
    v6.V5 = v6.OUT = OUT
    scores = {seed: v6.check(name, OUT / name / f"photo-{seed}.png") for seed in (11, 22, 33)}
    for k, bad in scores.items():
        print(name, "zimage photo", k, "PASS" if not bad else "FAIL: " + "; ".join(bad), flush=True)
    best = min(scores, key=lambda k: len(scores[k]))
    asyncio.run(v6.main(name, best, [5, 6, 7, 8]))
    return {"photo_checks": scores, "photo": best}


if __name__ == "__main__":
    log = OUT / "batch.json"
    OUT.mkdir(parents=True, exist_ok=True)
    done = json.loads(log.read_text()) if log.exists() else {}
    try:
        for n in (sys.argv[1:] or SHOTS):
            if n in done and "error" not in done[n]:
                continue
            try:
                done[n] = run(n)
            except Exception as e:
                traceback.print_exc()
                done[n] = {"error": repr(e)[:400]}
            log.write_text(json.dumps(done, indent=1))
    finally:
        v1.comfy_free()
