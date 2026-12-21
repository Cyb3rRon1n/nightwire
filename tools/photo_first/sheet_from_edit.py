"""Sheet views edited out of the main reference instead of drawn from words (owner 2026-12-21: the word-drawn Jun sheet
had "no consistency compared to reference"). Qwen-Image-Edit-2511 first stands the thigh-up reference up full body
(front), then the Multiple-Angles add-on turns that front to the other views, so face, hair and clothes come from the
picture itself. Writes turn-1216/<who>/<outfit>/qedit/<view>-<seed>.png, 2x upscaled, never over a sheet.
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/sheet_from_edit.py WHO:OUTFIT:VIEW SEED [SEED ...]
VIEW: front (from the reference), or tqf, side, tqb, back (from front-<FRONT>.png, FRONT=seed of the kept front)."""
import asyncio, io, os, sys
from pathlib import Path

sys.path.insert(0, ".")
from narrator import design_sheets as ds
from narrator.designs import load_designs

C = Path("~/.cache/nightwire-heads-2026-12-05/turn-1216").expanduser()
URL = "http://192.168.10.41:8188"
KEEP = "Keep the same face, hair, skin, clothes, accessories and colours exactly as in the picture."
GROUND = "plain dark teal background, soft light, anime screenshot style"
FRONT = (f"Show this same character full body, standing straight, front view, facing the viewer, arms relaxed at the sides, "
         f"seen from head to shoes. {KEEP} {GROUND}.")
TURN = {"tqf": "front-right quarter view", "side": "right side view", "tqb": "back-right quarter view", "back": "back view"}


def turn_prompt(view: str) -> str:
    return f"<sks> {TURN[view]} eye-level shot wide shot. Same character, same outfit and colours, full body standing, {GROUND}."


async def main(who: str, state: str, view: str, seeds: list[int]) -> None:
    from PIL import Image
    from narrator.comfyui_backend import ComfyUIBackend
    d = load_designs()[who]
    out = C / who / state / "qedit"
    out.mkdir(parents=True, exist_ok=True)
    src = Path(d.main_reference) if view == "front" else out / f"front-{os.environ['FRONT']}.png"
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=1800.0)
    image = await be.upload_image(f"qedit-{who}-{state}-{src.stem}.png", src.read_bytes())
    for seed in seeds:
        f = out / f"{view}-{seed}.png"
        if f.exists():
            continue
        wf = ds.edit_workflow(image, FRONT, seed) if view == "front" else ds.edit_workflow(image, turn_prompt(view), seed, angles=0.9)
        png = await be.run_workflow(wf)
        f.write_bytes(await be.run_workflow(ds.upscale_workflow(await be.upload_image(f"qedit-up-{who}.png", png))))
        print(who, state, view, seed, Image.open(f).size, flush=True)


if __name__ == "__main__":
    w, s, v = sys.argv[1].split(":")
    asyncio.run(main(w, s, v, [int(x) for x in sys.argv[2:]]))
