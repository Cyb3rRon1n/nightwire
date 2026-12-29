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
FRONT = (f"Show this same character full body, standing straight, front view, facing the viewer, arms relaxed at the sides, empty hands with no props, no cigarette, "
         f"seen from head to shoes. {KEEP} {GROUND}.")
TURN = {"tqf": "front-right quarter view", "side": "right side view", "tqb": "back-right quarter view", "back": "back view"}


def front_prompt(d, state: str) -> str:
    """The reference is lit by its scene (Jun's white shirt read blue at the pier, owner 2026-12-21): name the true colours."""
    import re
    tags = re.sub(r"[()]|:\d(\.\d+)?", "", ds._state_tags(d, state))
    ident = [t.strip() for t in re.sub(r"[()]|:\d(\.\d+)?", "", d.tags).split(",")]
    skin = ", ".join(t for t in ident if "skin" in t or t == "tan")
    hair = ", ".join(t for t in ident if t.endswith(" hair") and t.split()[0] not in ("long", "short", "messy", "straight", "curly", "streaked"))
    keep = ", ".join(dict.fromkeys(list(d.required) + KEEP_ALSO.get(d.slug, [])))  # Tadamori lost his glasses and cane without it
    return (f"{FRONT} Show the clothes in their true colours under neutral light: {tags}." + (f" True skin tone: {skin}." if skin else "")
            + (f" True hair colour: {hair}." if hair else "") + (f" Keep every one of these visible: {keep}." if keep else ""))


# What the review panel found lost on the 2026-12-21 sheets (2026-12-22): named so the edit keeps it.
KEEP_ALSO = {"hoshikawa-tadamori": ["red tinted round glasses",  # his cane is a scene prop, never on a sheet (owner 2026-12-22)
                                    "shoulder-length wavy white hair swept back and loose, ending at the collar, never tied",
                                    "pointed white goatee with a moustache"],
             "rin-kageyama": ["shaved grey-blue side of the head clearly showing", "short hair above the jaw",
                              "pink only in one section of the fringe", "black lipstick"],
             "mei-lan": ["hair in a high bun on top of the head"],
             "kenji-moro": ["short spiked black hair", "plain chest with no symbols, letters or glowing marks"],
             "captain-ide": ["short swept-back hair", "one armband on his left upper arm only"],
             "akira-sendo": ["plain coat with no extra glowing patches"]}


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
        wf = ds.edit_workflow(image, front_prompt(d, state), seed) if view == "front" else ds.edit_workflow(image, turn_prompt(view), seed, angles=0.9)
        png = await be.run_workflow(wf)
        f.write_bytes(await be.run_workflow(ds.upscale_workflow(await be.upload_image(f"qedit-up-{who}.png", png))))
        print(who, state, view, seed, Image.open(f).size, flush=True)


if __name__ == "__main__":
    w, s, v = sys.argv[1].split(":")
    asyncio.run(main(w, s, v, [int(x) for x in sys.argv[2:]]))
