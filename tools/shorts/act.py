"""Act it yourself (owner kept 2026-12-18, card test--act-it-yourself-rin-smoke): a real person's clip moves a character.

    python -m tools.shorts.act CLIP STILL OUT.mp4 --looks "..." --pose "..." [--start 13 --seconds 5] [--mirror]
        [--crop X0,Y0,X1,Y1] [--seed 42]

CLIP: anyone doing the gesture (a phone clip or a free stock clip), framed like STILL (waist-up to waist-up).
--mirror flips it, so a right-handed actor gives a left-handed character. Five seconds at 16 fps make one 81-frame
Wan Animate 2 pass (distilled int8, Apache 2.0, about 6 min on the 4070). STILL is the character; --crop takes part of
it (fractions). Wan Animate 2 draws the background from --looks, not from STILL, so describe the place there; the hair
too, word for word. Known limit (2026-12-19): Rin's one-sided cut (long on one side, short on the other) came back
with a small knot at the back in three takes; neither the words nor reference_image_strength 1.6 fixed it. The result is one take of the action, not a loop.
"""

import argparse
import asyncio
import io
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

W, H, FRAMES, FPS = 832, 480, 81, 16
COMFYUI_URL = os.environ.get("COMFYUI_URL", "http://192.168.10.41:8188")
UNET = "wan_animate_2_distill_int8_convrot.safetensors"
# the template's own negative (cfg 1 means it barely counts, but the graph wants one)
NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，"
            "多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")


def prep_command(clip: Path, out: Path, start: float, seconds: float, mirror: bool) -> list[str]:
    """ffmpeg: the gesture's seconds, mirrored if asked, at 16 fps, exactly 81 frames, no sound."""
    vf = ("hflip," if mirror else "") + f"fps={FPS},scale={W}:-2"
    return ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(clip), "-t", str(seconds + 0.2), "-vf", vf,
            "-frames:v", str(FRAMES), "-an", "-c:v", "libopenh264", "-b:v", "6M", str(out)]


def act_graph(video: str, image: str, looks: str, pose: str, seed: int) -> dict:
    """The official Wan Animate 2 distilled template's subgraph in API form, one pass. Node "25" is the result."""
    def resize(src):
        return {"class_type": "ResizeImageMaskNode", "inputs": {"input": src, "resize_type": "scale dimensions",
                "resize_type.width": W, "resize_type.height": H, "resize_type.crop": "center", "scale_method": "area"}}
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image}},
        "2": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "3": {"class_type": "GetVideoComponents", "inputs": {"video": ["2", 0]}},
        "4": resize(["3", 0]),
        "5": resize(["1", 0]),
        "6": {"class_type": "UNETLoader", "inputs": {"unet_name": UNET, "weight_dtype": "default"}},
        "7": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "8": {"class_type": "VAELoader", "inputs": {"vae_name": "Wan2_1_VAE_bf16.safetensors"}},
        "9": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
        "10": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": looks}},
        "11": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": NEGATIVE}},
        "12": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": pose}},
        "13": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["9", 0], "image": ["5", 0], "crop": "none"}},
        "14": {"class_type": "ImageFromBatch", "inputs": {"image": ["4", 0], "batch_index": 0, "length": 1}},
        "15": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["9", 0], "image": ["14", 0], "crop": "none"}},
        # the cache in RAM: the 4070's 12 GB hold the model, not both
        "16": {"class_type": "WanAnimate2Cache", "inputs": {"model": ["6", 0], "device": "cpu", "dtype": "int8"}},
        "17": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["16", 0], "shift": 5}},
        "18": {"class_type": "BasicScheduler", "inputs": {"model": ["16", 0], "scheduler": "simple", "steps": 10, "denoise": 1}},
        "19": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "lcm"}},
        "20": {"class_type": "WanAnimate2ToVideo", "inputs": {"positive": ["10", 0], "negative": ["11", 0], "vae": ["8", 0],
               "reference_image": ["5", 0], "pose_video": ["4", 0], "clip_vision_output": ["13", 0], "positive_pose": ["12", 0],
               "clip_vision_output_pose": ["15", 0], "width": W, "height": H, "length": FRAMES, "batch_size": 1,
               "video_frame_offset": 0, "pose_strength": 1.0, "pose_start_percent": 0.0, "pose_end_percent": 1.0,
               "reference_image_strength": 1.0}},
        "21": {"class_type": "SamplerCustom", "inputs": {"model": ["17", 0], "add_noise": True, "noise_seed": seed, "cfg": 1,
               "positive": ["20", 0], "negative": ["20", 1], "sampler": ["19", 0], "sigmas": ["18", 0], "latent_image": ["20", 2]}},
        "22": {"class_type": "TrimVideoLatent", "inputs": {"samples": ["21", 0], "trim_amount": ["20", 3]}},
        "23": {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["8", 0]}},
        "24": {"class_type": "CreateVideo", "inputs": {"images": ["23", 0], "fps": FPS}},
        "25": {"class_type": "SaveVideo", "inputs": {"video": ["24", 0], "filename_prefix": "nightwire_act/take",
               "format": "mp4", "codec": "h264"}},
    }


def crop_still(still: Path, box: tuple[float, float, float, float] | None) -> bytes:
    im = Image.open(still).convert("RGB")
    if box:
        w, h = im.size
        im = im.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


async def act(clip_mp4: bytes, still_png: bytes, looks: str, pose: str, seed: int, url: str) -> bytes:
    from narrator.comfyui_backend import ComfyUIBackend

    b = ComfyUIBackend(url, timeout=1800)
    try:
        video = await b.upload_image(f"nightwire_act_{seed}.mp4", clip_mp4)
        image = await b.upload_image(f"nightwire_act_{seed}.png", still_png)
        return await b.run_workflow(act_graph(video, image, looks, pose, seed), node="25")
    finally:
        await b._client.post("/free", json={"unload_models": True, "free_memory": True})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.shorts.act")
    ap.add_argument("clip", type=Path)
    ap.add_argument("still", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--looks", required=True, help="'Character appearance description: ... Background description: ...'")
    ap.add_argument("--pose", required=True, help="what the clip shows, e.g. 'a person taking one drag from a cigarette'")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--seconds", type=float, default=FRAMES / FPS)
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--crop", help="X0,Y0,X1,Y1 fractions of STILL")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--comfyui-url", default=COMFYUI_URL)
    a = ap.parse_args(argv)
    box = tuple(float(v) for v in a.crop.split(",")) if a.crop else None
    with TemporaryDirectory() as tmp:
        cut = Path(tmp) / "clip.mp4"
        subprocess.run(prep_command(a.clip, cut, a.start, a.seconds, a.mirror), check=True)
        a.out.write_bytes(asyncio.run(act(cut.read_bytes(), crop_still(a.still, box), a.looks, a.pose, a.seed, a.comfyui_url)))
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
