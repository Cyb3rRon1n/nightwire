"""The Train service on gpu-box: `python -m tools.train.service` serves /train/api/ on 127.0.0.1:8190 (nginx proxies
it). Wires the Trainer to ComfyUI, Ollama, the game server's /api/live and the CPU checks. Game practice is not built
yet (plan phase C); asking for it says so."""
import asyncio
import json
import os
import time
from pathlib import Path

import httpx

from narrator.comfyui_backend import ComfyUIBackend, gpu_temp
from narrator.designs import load_design
from tools.train.gpu import Gpu
from tools.train.pictures import make_render, practice_unit, qa_check, shot_prompts
from tools.train.run import Run
from tools.train.shots import practice_shots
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


def build(comfy: str, ollama: str, game: str, gpu_host: str | None) -> Trainer:
    http = Http()
    gpu = Gpu(http, comfy, ollama, temp=(lambda: gpu_temp(gpu_host)) if gpu_host else (lambda: None), sleep=asyncio.sleep)
    backend = ComfyUIBackend(base_url=comfy)
    backend.on_submit = gpu.prompts.add
    designs = {p.stem: load_design(p) for p in DESIGNS.glob("*.toml")}

    def units_for(mode: str, focus: str | None) -> list[dict]:
        if mode != "pictures":
            raise ValueError("game practice isn't built yet")
        return practice_shots(designs, _history(), focus)

    def do_unit_for(mode: str, run: Run):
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

    return Trainer(ROOT, gpu, units_for=units_for, do_unit_for=do_unit_for, live_players=live_players)


def main() -> None:
    import uvicorn
    from tools.train.api import create_app
    trainer = build(os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188"), os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
                    os.environ.get("GAME_URL", "http://127.0.0.1:8000"), os.environ.get("GPU_HOST"))
    uvicorn.run(create_app(trainer), host="127.0.0.1", port=int(os.environ.get("TRAIN_PORT", "8190")))


if __name__ == "__main__":
    main()
