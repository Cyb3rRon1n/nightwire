"""Steady rain and a rain sound on a looping AI clip (owner 2026-12-09: "either rain or don't"; kept on card
test--loop-smoke-final-rin-alley). The clip is rendered dry with first = last frame; this lays the Loops page's rain
over it in whole cycles, so it rains the same from first frame to last and the wrap stays seamless.

python -m tools.loop_still.over_video IN.mp4 OUT.mp4 [--preset steady] [--no-sound] [--upscale]

--upscale doubles the dry clip on the GPU box first (owner kept 2026-12-17, card test--loop-upscale-rin-smoke): an
anime-video upscaler keeps the lines crisp and the colours flat, and the rain is drawn after, at full size. RelayVSR
was tried and lost: it adds live-action texture and a red fringe on hair.
"""

import argparse
import asyncio
import os
import subprocess
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.loop_still.layers import Rain, Splashes
from tools.loop_still.realism import light_map, rain_tint

BLEND = 6  # she is back at rest by the end: the last frames fade into the first, so the model's redraw of the still
#            (about 1% different everywhere) doesn't shimmer at the wrap
SR = 48000
LOUDNESS = -30.0  # dBFS RMS: quiet, under everything else
UPSCALER = "realesr-animevideov3.pth"  # BSD-3, in ComfyUI models/upscale_models; x4, then lanczos down to x2
COMFYUI_URL = os.environ.get("COMFYUI_URL", "http://192.168.10.41:8188")


def upscale_graph(clip: str, w: int, h: int) -> dict:
    """ComfyUI job: the uploaded clip at twice the size, same fps; node "7" is the result."""
    return {
        "1": {"class_type": "LoadVideo", "inputs": {"file": clip}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "4": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["3", 0], "image": ["2", 0]}},
        "5": {"class_type": "ImageScale", "inputs": {"image": ["4", 0], "upscale_method": "lanczos",
                                                     "width": 2 * w, "height": 2 * h, "crop": "disabled"}},
        "6": {"class_type": "CreateVideo", "inputs": {"images": ["5", 0], "fps": ["2", 2]}},
        "7": {"class_type": "SaveVideo", "inputs": {"video": ["6", 0], "filename_prefix": "loop_upscale/clip",
                                                    "format": "mp4", "codec": "h264"}},
    }


async def _upscale(src: Path, url: str) -> bytes:
    from narrator.comfyui_backend import ComfyUIBackend

    b = ComfyUIBackend(url, timeout=900)
    try:
        name = await b.upload_image(f"loop_upscale_{src.stem}.mp4", src.read_bytes())
        w, h, _ = _probe(src)
        return await b.run_workflow(upscale_graph(name, w, h), node="7")
    finally:
        await b._client.post("/free", json={"unload_models": True, "free_memory": True})


def rain_frames(frames: np.ndarray, preset: str = "steady", seed: int = 1):
    """RGB uint8 frames (N+1, H, W, 3), last = first, -> N frames with rain, splashes, matched brightness and a soft wrap."""
    n = len(frames) - 1
    h, w = frames.shape[1:3]
    # Wan 2.2 Q4 drifts ~6% brighter by its last frame and pops back at the wrap: a per-channel gain ramp brings the end
    # back to the start
    m0, mn = frames[0].reshape(-1, 3).mean(0), frames[n].reshape(-1, 3).mean(0)
    gain = m0 / np.maximum(mn, 1) - 1
    far, near = Rain((w, h), n, preset, seed), Rain((w, h), n, preset, seed, near=True)
    splash = Splashes((w, h), n, 0.8, seed, 25) if preset != "none" else None
    first = frames[0].astype(np.float32)
    for i in range(n):  # the duplicate last frame is dropped: the player's wrap is the seam
        x = frames[i].astype(np.float32) * (1 + gain * i / n)
        if i > n - 1 - BLEND:
            a = (i - (n - 1 - BLEND)) / (BLEND + 1)
            x = x * (1 - a) + first * a
        x = np.clip(x, 0, 255)[..., ::-1] / 255  # BGR, as the layers expect
        tint = rain_tint(light_map(x))
        x = x + far.layer(i)[..., None] * tint + near.layer(i)[..., None] * tint
        if splash is not None:
            x = x + splash.layer(i)[..., None] * 0.5
        yield (np.clip(x, 0, 1)[..., ::-1] * 255).round().astype(np.uint8)


def rain_sound(seconds: float, sr: int = SR, seed: int = 7) -> np.ndarray:
    """Stereo (samples, 2) float: steady rain, water on stone, a far city hum and a few drips. Built in the frequency
    domain, so it repeats exactly over `seconds` with no jump."""
    n = int(round(seconds * sr))
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / sr)

    def band(lo, hi, tilt):
        spec = rng.normal(size=f.size) + 1j * rng.normal(size=f.size)
        g = ((f > lo) & (f < hi)) * (np.maximum(f, lo) / lo) ** (tilt / 6.02) / (1 + (f / hi) ** 4)
        x = np.fft.irfft(spec * g, n)
        return x / np.sqrt((x ** 2).mean())

    def drips(count):
        out, t = np.zeros(n), np.arange(int(0.06 * sr)) / sr
        for _ in range(count):
            p = 1700 * rng.uniform(0.8, 1.25)
            blip = np.sin(2 * np.pi * p * t * (1 - 2.5 * t)) * np.exp(-t * 70) * rng.uniform(0.4, 1.0)
            out[(rng.integers(n) + np.arange(blip.size)) % n] += blip  # wrapped, so a drip can straddle the seam
        return out

    x = np.stack([0.55 * band(400, 7000, -2.5) + 0.35 * band(80, 900, -4.0) + 0.18 * band(30, 160, -6.0)
                  + 0.5 * drips(int(seconds * 1.6)) for _ in range(2)], 1)
    return np.clip(x * 10 ** (LOUDNESS / 20) / np.sqrt((x ** 2).mean()), -0.99, 0.99)


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip().split(",")
    return int(out[0]), int(out[1]), out[2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.loop_still.over_video")
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--preset", default="steady", choices=["none", "drizzle", "steady", "heavy"])
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--upscale", action="store_true", help="double the dry clip on the GPU box before the rain")
    ap.add_argument("--comfyui-url", default=COMFYUI_URL)
    a = ap.parse_args(argv)
    with TemporaryDirectory() as tmp:
        src = a.src
        if a.upscale:
            src = Path(tmp) / "upscaled.mp4"
            src.write_bytes(asyncio.run(_upscale(a.src, a.comfyui_url)))
        w, h, fps = _probe(src)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
        silent = Path(tmp) / "video.mp4"
        rate = "10M" if a.upscale else "4M"  # 4M smeared the rain at twice the size
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", fps,
                                "-i", "-", "-c:v", "libopenh264", "-pix_fmt", "yuv420p", "-b:v", rate, str(silent)],
                               stdin=subprocess.PIPE)
        for f in rain_frames(frames, a.preset):
            enc.stdin.write(f.tobytes())
        enc.stdin.close()
        if enc.wait():
            raise SystemExit("ffmpeg could not encode the clip")
        if a.no_sound:
            a.dst.write_bytes(silent.read_bytes())
        else:
            num, _, den = fps.partition("/")
            audio = rain_sound((len(frames) - 1) * float(den or 1) / float(num))
            wav = Path(tmp) / "rain.wav"
            with wave.open(str(wav), "wb") as wf:
                wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
                wf.writeframes((audio * 32767).astype("<i2").tobytes())
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(a.dst)], check=True)
    print("wrote", a.dst, len(frames) - 1, "frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
