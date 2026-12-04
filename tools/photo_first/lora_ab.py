"""Did a LoRA retrain help? The same prompt and seed with the old and the new LoRA, side by side (2026-12-04).
Per outfit: the sheet's portrait prompt and its first body view, each drawn twice. Nothing but the LoRA differs, so
what changes between the two columns is what the retrain changed. No sheet is touched; results in out/lora-ab/<who>/.
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/lora_ab.py WHO OLD_FOLDER [SEED ...]
OLD_FOLDER is the folder under ComfyUI's loras/ that holds the LoRA being replaced (e.g. old-2026-12-04)."""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image, ImageDraw

from finish import add_lora
from lora_data import trigger
from narrator import design_sheets as ds
from narrator.designs import load_designs

OUT = Path(__file__).parent / "out" / "lora-ab"
URL = "http://192.168.10.41:8188"
WEIGHT = 0.8  # what the still pipeline uses (v12_lora)


def shots(d) -> list[tuple[str, str, str]]:
    """(name, positive, negative) per outfit: its portrait and its first body view."""
    out = []
    for state in sorted(d.wardrobe, key=lambda s: (s != "signature", s)):
        out.append((f"{state}-portrait", *ds.portrait_prompt(d, state)))
        label, pos, neg = ds.body_view_prompts(d, state)[0]
        out.append((f"{state}-{label.lower().replace(' ', '-')}", pos, neg))
    return out


def board(folder: Path, names: list[str], seed: int) -> Path:
    cell, pad = 512, 28
    sheet = Image.new("RGB", (cell * 2, (cell + pad) * len(names)), (30, 30, 30))
    dr = ImageDraw.Draw(sheet)
    for r, n in enumerate(names):
        for c, which in enumerate(("old", "new")):
            im = Image.open(folder / f"{which}-{n}-{seed}.png")
            im.thumbnail((cell, cell))
            sheet.paste(im, (c * cell + (cell - im.width) // 2, r * (cell + pad) + pad))
            dr.text((c * cell + 6, r * (cell + pad) + 6), f"{which.upper()}  {n}", fill=(255, 255, 120))
    path = folder / f"board-{seed}.jpg"
    sheet.save(path, quality=90)
    return path


async def main(who: str, old: str, seeds: list[int]) -> None:
    from narrator.comfyui_backend import ComfyUIBackend
    d = load_designs()[who]
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=900.0)
    folder = OUT / who
    folder.mkdir(parents=True, exist_ok=True)
    name = f"nw_{who}.safetensors"
    todo = shots(d)
    for seed in seeds or [d.seed]:
        for n, pos, neg in todo:
            for which, lora in (("old", f"{old}/{name}"), ("new", name)):
                wf = add_lora(ds.sheet_workflow(f"{trigger(who)}, {pos}", neg, seed, size=ds.EXPRESSION_SIZE), lora, WEIGHT)
                (folder / f"{which}-{n}-{seed}.png").write_bytes(await be.run_workflow(wf))
                print(who, which, n, seed, flush=True)
        print("board", board(folder, [n for n, *_ in todo], seed), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        asyncio.run(main(a[0], a[1], [int(x) for x in a[2:]]))
    finally:
        import v6_posed_anime as v6
        v6.v1.comfy_free()
