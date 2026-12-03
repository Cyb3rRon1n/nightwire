"""Render instrumental music takes with ACE-Step 1.5 on the gpu-box ComfyUI (plan 2026-12-02-music-first-run.md).

    python -m tools.taste
    .venv/bin/python tools/photo_first/gentle.py tools/music/generate.py --seeds 11 12 13 [--only menu] [--shift 5] [--no-plan]

Moods come from design-data/music/moods.toml ([<mood>] caption, bpm, key, seconds). Each take lands in
design-data/music/raw/<mood>-s<seed>[-shiftN][-noplan].flac with a JSON of every setting and the seconds it took.
"""
import argparse
import asyncio
import json
import os
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from narrator.comfyui_backend import ComfyUIBackend  # noqa: E402

CHECKPOINT = "ace_step_1.5_turbo_aio.safetensors"
LYRICS = "[Instrumental]"  # no Intro/Outro tags: they bring fades (third research pass)
MUSIC = Path("design-data/music")


def music_workflow(caption: str, bpm: int, key: str, seconds: float, seed: int, *, shift: float = 3.0,
                   plan: bool = True, temperature: float = 0.7, cfg_scale: float = 2.0, top_p: float = 0.9) -> dict:
    """ComfyUI API graph from the gpu-box ACE-Step 1.5 template: turbo AIO, 8 steps euler/simple, CFG 1."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CHECKPOINT}},
        "2": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": shift}},
        "3": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {
            "clip": ["1", 1], "tags": caption, "lyrics": LYRICS, "seed": seed, "bpm": bpm, "duration": seconds,
            "timesignature": "4", "language": "en", "keyscale": key, "generate_audio_codes": plan,
            "cfg_scale": cfg_scale, "temperature": temperature, "top_p": top_p, "top_k": 0, "min_p": 0.0}},
        "4": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["3", 0]}},
        "5": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0], "seed": seed,
            "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "7": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveAudio", "inputs": {"audio": ["7", 0], "filename_prefix": "nightwire/music"}},
    }


def take_name(mood: str, seed: int, shift: float, plan: bool) -> str:
    return f"{mood}-s{seed}" + ("" if shift == 3.0 else f"-shift{shift:g}") + ("" if plan else "-noplan")


async def render(moods: dict, args, backend) -> None:
    raw = MUSIC / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for mood, m in moods.items():
        for seed in args.seeds:
            name = take_name(mood, seed, args.shift, not args.no_plan)
            if (raw / f"{name}.flac").exists():
                print(f"{name}: already there", flush=True)
                continue
            settings = dict(caption=m["caption"], bpm=m["bpm"], key=m["key"], seconds=m.get("seconds", 60.0), seed=seed,
                            shift=args.shift, plan=not args.no_plan, temperature=args.temperature, cfg_scale=2.0, top_p=0.9)
            start = time.monotonic()
            flac = await backend.run_workflow(music_workflow(**settings))
            taken = round(time.monotonic() - start, 1)
            (raw / f"{name}.flac").write_bytes(flac)
            (raw / f"{name}.json").write_text(json.dumps({"mood": mood, **settings, "seconds_taken": taken}, indent=2))
            print(f"{name}: {taken}s", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--moods", type=Path, default=MUSIC / "moods.toml")
    p.add_argument("--only", help="just this mood")
    p.add_argument("--seeds", type=int, nargs="+", required=True)
    p.add_argument("--shift", type=float, default=3.0)
    p.add_argument("--no-plan", action="store_true", help="turn the audio-code planner (LLM) off")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--comfyui-url", default=os.environ.get("COMFYUI_URL", "http://192.168.10.41:8188"))
    args = p.parse_args(argv)
    moods = tomllib.loads(args.moods.read_text())
    if args.only:
        moods = {args.only: moods[args.only]}
    asyncio.run(render(moods, args, ComfyUIBackend(base_url=args.comfyui_url, timeout=900.0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
