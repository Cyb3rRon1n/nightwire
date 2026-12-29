"""A character sheet drawn in ONE picture with the turnaround add-on (spec 2026-12-22-studio-departments): the model draws
every view side by side, so hair, clothes and details stay one character, and no view is ever mirrored.
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/sheet_canvas.py WHO:OUTFIT SEED [SEED ...]
Input: FRONT=<path> (a kept full-body front on plain ground), else turn-1216/<who>/<outfit>/init-2026-12-22/front.png.
WORDS=<text> is added after the trigger; TAG=<name> writes to canvas-<name>/ instead of canvas/.
Writes turn-1216/<who>/<outfit>/canvas/<seed>.png (stretched 20% wider, as the add-on's author advises) and each figure,
cut by person boxes, as canvas/<seed>/<view>.png with canvas/<seed>/views.json. Views follow the add-on's order (its
example sheets): front, profile facing image-left, back, three-quarter back, three-quarter front."""
import asyncio, io, json, os, sys
from pathlib import Path

sys.path.insert(0, ".")
from narrator import design_sheets as ds

C = Path("~/.cache/nightwire-heads-2026-12-05/turn-1216").expanduser()
URL = "http://192.168.10.41:8188"
ORDER = ("front", "side", "back", "tqb", "tqf")
FACING = {"side": "image-left", "tqb": "image-right", "tqf": "image-left"}  # where each figure's face points, as drawn
INPUT = (600, 1080)
PAD = 0.04  # share of the figure's height kept around it when cropping the input and the panels


def fit(im, box):
    """The figure in `box`, padded, centred on a plain canvas of INPUT's shape (filled with the picture's corner colour)."""
    from PIL import Image
    x0, y0, x1, y1 = box
    p = int((y1 - y0) * PAD)
    fig = im.crop((max(0, x0 - p), max(0, y0 - p), min(im.width, x1 + p), min(im.height, y1 + p)))
    h = int(fig.height)
    w = max(fig.width, h * INPUT[0] // INPUT[1])
    out = Image.new("RGB", (w, h), im.getpixel((2, 2)))
    out.paste(fig, ((w - fig.width) // 2, 0))
    return out.resize(INPUT, Image.LANCZOS)


def panels(im) -> list[tuple[int, int, int, int]]:
    """Person boxes left to right; a box under half the tallest one is not a figure."""
    from imgutils.detect import detect_person
    boxes = [tuple(int(v) for v in b[0]) for b in detect_person(im)]
    tall = max((b[3] - b[1] for b in boxes), default=0)
    return sorted((b for b in boxes if b[3] - b[1] > tall / 2), key=lambda b: b[0])


async def main(who: str, state: str, seeds: list[int]) -> None:
    from PIL import Image
    from narrator.comfyui_backend import ComfyUIBackend
    from tools.parts import cut
    out = C / who / state / ("canvas-" + os.environ["TAG"] if os.environ.get("TAG") else "canvas")
    prompt = " ".join(["Character turnaround sheet.", os.environ.get("WORDS", "")]).strip()
    out.mkdir(parents=True, exist_ok=True)
    src = Path(os.environ.get("FRONT") or C / who / state / "init-2026-12-22" / "front.png")
    im = Image.open(src).convert("RGB")
    fig = fit(im, panels(im)[0])
    fig.save(out / "input.png")
    buf = io.BytesIO()
    fig.save(buf, "PNG")
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=1800.0)
    image = await be.upload_image(f"canvas-{who}-{state}.png", buf.getvalue())
    for seed in seeds:
        sheet = Image.open(io.BytesIO(await be.run_workflow(ds.canvas_workflow(image, seed, prompt)))).convert("RGB")
        sheet = sheet.resize((ds.CANVAS_STRETCH, sheet.height), Image.LANCZOS)
        sheet.save(out / f"{seed}.png")
        boxes = panels(sheet)
        d = out / str(seed)
        d.mkdir(exist_ok=True)
        info = {"count": len(boxes), "views": {}}
        if len(boxes) != len(ORDER):
            print(f"{seed}: {len(boxes)} figures, not {len(ORDER)}: views not named")
        for n, b in enumerate(boxes):
            name = ORDER[n] if len(boxes) == len(ORDER) else f"figure-{n + 1}"
            p = int((b[3] - b[1]) * PAD)
            sheet.crop((max(0, b[0] - p), max(0, b[1] - p), min(sheet.width, b[2] + p), min(sheet.height, b[3] + p))).save(d / f"{name}.png")
            info["views"][name] = {"box": b, "facing": FACING.get(name) or cut(d / f"{name}.png")["facing"]}
        (d / "views.json").write_text(json.dumps(info, indent=1))
        print(f"{seed}: {out / f'{seed}.png'} " + ", ".join(f"{k} {v['facing']}" for k, v in info["views"].items()))


if __name__ == "__main__":
    who, _, state = sys.argv[1].partition(":")
    asyncio.run(main(who, state, [int(s) for s in sys.argv[2:]]))
