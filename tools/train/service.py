"""The Train service on gpu-box: `python -m tools.train.service` serves /train/api/ on 127.0.0.1:8190 (nginx proxies
it). Wires the Trainer to ComfyUI, Ollama, the game server's /api/live and the CPU checks. Zero tokens: local
models only. The contradiction judge (MiniCheck, then gemma4:12b) plugs into GamePractice once downloaded."""
import asyncio
import json
import os
import time
from pathlib import Path

import httpx

from narrator.comfyui_backend import ComfyUIBackend, gpu_temp
from narrator.designs import load_design
from tools.train.game import GamePractice, game_units, pick_personas
from tools.train.gpu import Gpu
from tools.train.pictures import make_render, practice_unit, qa_check, shot_prompts
from tools.train.run import Run
from tools.train.history import record
from tools.train.shots import practice_shots, with_regressions
from tools.train.trainer import Trainer

ROOT = Path(os.environ.get("NIGHTWIRE_DESIGN_DIR", "design-data")) / "train"
DESIGNS = Path("narrator/worlds/designs")
HOUSE_STYLE = Path("tools/poses/house_style.png")


class Http:
    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30)

    async def get_json(self, url):
        r = await self.client.get(url)
        r.raise_for_status()
        return r.json()

    async def post_json(self, url, body):
        (await self.client.post(url, json=body)).raise_for_status()


def _history() -> dict[str, float]:
    p = ROOT / "history.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _tested(unit: dict) -> None:
    h = _history()
    h[f"{unit['character']}/{unit['state']}"] = time.time()
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "history.json").write_text(json.dumps(h, indent=1, sort_keys=True))


NARRATOR_MODEL = os.environ.get("NIGHTWIRE_MODEL", "qwen3:8b")
PLAYER_MODEL = os.environ.get("TRAIN_PLAYER_MODEL", "qwen3:4b")


def _game(run: Run, http: Http, gpu: Gpu, ollama: str) -> GamePractice:
    """Game practice on the local narrator only: NarratorClient is the Ollama backend (never the paid API one)."""
    from engine.persistence import JSONFileSessionStore
    from narrator.client import NarratorClient
    from narrator.image_backend import FluxWorkerBackend
    from narrator.tts_backend import KokoroBackend
    from server.__main__ import build_system_prompt
    from tools.soak_test import new_soak_session, play_turn
    os.environ.setdefault("OLLAMA_HOST", ollama)  # the narrator and the GPU lock watch the same Ollama
    client = NarratorClient(model=NARRATOR_MODEL, think=False)
    client.system_prompt = build_system_prompt()
    gpu.models |= {NARRATOR_MODEL, PLAYER_MODEL}  # ours: idle() ignores them, free() unloads them

    async def chat(messages: list[dict], seed: int) -> str:
        r = await http.client.post(f"{ollama}/api/chat", json={"model": PLAYER_MODEL, "messages": messages, "stream": False,
                                                               "think": False, "options": {"seed": seed, "temperature": 0.9}})
        r.raise_for_status()
        return r.json()["message"]["content"]

    nli: dict = {}

    async def judge(transcript: str) -> list[dict]:
        """After the session: free VRAM of the narrator and player, then NLI on the CPU and the gemma judge."""
        from tools.train.judge import JUDGE_MODEL, contradictions, load_nli
        for m in (NARRATOR_MODEL, PLAYER_MODEL):
            await http.post_json(f"{ollama}/api/generate", {"model": m, "keep_alive": 0})
        gpu.models.add(JUDGE_MODEL)
        if "score" not in nli:
            nli["score"] = load_nli()

        async def ask(messages: list[dict]) -> str:
            r = await http.client.post(f"{ollama}/api/chat", json={"model": JUDGE_MODEL, "messages": messages, "stream": False,
                                                                   "think": False, "format": "json", "options": {"temperature": 0}},
                                       timeout=300)
            r.raise_for_status()
            return r.json()["message"]["content"]
        return await contradictions(transcript, nli=nli["score"], ask=ask)

    return GamePractice(run.dir, store=JSONFileSessionStore(run.dir / "sessions"), client=client, contradictions=judge,
                        images=FluxWorkerBackend(base_url="http://127.0.0.1:9"), tts=KokoroBackend(base_url="http://127.0.0.1:9"), chat=chat,
                        play_turn=play_turn, new_session=new_soak_session, coverage_path=ROOT / "coverage.json")


def local_temp() -> int | None:
    """The GPU temperature from this machine's nvidia-smi (the container gets it from the NVIDIA runtime)."""
    import subprocess
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"], capture_output=True,
                           text=True, timeout=10)
        return int(r.stdout.split()[0]) if r.returncode == 0 else None
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def build(comfy: str, ollama: str, game: str, gpu_host: str | None) -> Trainer:
    http = Http()
    gpu = Gpu(http, comfy, ollama, temp=(lambda: gpu_temp(gpu_host)) if gpu_host else local_temp, sleep=asyncio.sleep)
    backend = ComfyUIBackend(base_url=comfy)
    backend.on_submit = gpu.prompts.add
    designs = {p.stem: load_design(p) for p in DESIGNS.glob("*.toml")}

    def units_for(mode: str, focus: str | None) -> list[dict]:
        regs = json.loads((ROOT / "regressions.json").read_text()) if (ROOT / "regressions.json").exists() else []
        if mode == "game":
            cov = ROOT / "coverage.json"
            return with_regressions(game_units(pick_personas(json.loads(cov.read_text()) if cov.exists() else {}, focus)),
                                    regs, "replay")
        return with_regressions(practice_shots(designs, _history(), focus), regs, "shot")

    def do_unit_for(mode: str, run: Run):
        if mode == "game":
            return _game(run, http, gpu, ollama).do
        style: dict[str, str] = {}

        async def do(unit: dict) -> dict:
            if "name" not in style:
                style["name"] = await backend.upload_image("style-house_style.png", HOUSE_STYLE.read_bytes())
            result = await practice_unit(unit, render=make_render(backend, style["name"]), check=qa_check,
                                         prompts=shot_prompts(DESIGNS), out=run.dir, seed=designs[unit["character"]].seed)
            _tested(unit)
            return result
        return do

    async def live_players() -> int:
        try:
            return (await http.get_json(f"{game}/api/live"))["players"]
        except Exception:  # noqa: BLE001 - a game server that's down has nobody playing
            return 0

    def on_end(run: Run, state: str) -> None:
        models = [NARRATOR_MODEL, PLAYER_MODEL] if run.mode == "game" else ["NoobAI-XL-Vpred-v1.0", "house_style@0.4"]
        record(ROOT, run.dir, run.mode, models, state)

    trainer = Trainer(ROOT, gpu, units_for=units_for, do_unit_for=do_unit_for, live_players=live_players, on_end=on_end)
    trainer.recover()  # a run cut off by a restart comes back as paused
    return trainer


def main() -> None:
    import uvicorn
    from tools.train.api import create_app
    trainer = build(os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188"), os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
                    os.environ.get("GAME_URL", "http://127.0.0.1:8000"), os.environ.get("GPU_HOST"))
    uvicorn.run(create_app(trainer, ROOT), host="127.0.0.1", port=int(os.environ.get("TRAIN_PORT", "8190")))


if __name__ == "__main__":
    main()
