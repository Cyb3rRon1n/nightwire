"""Character portrait in the kept library stills' look (owner 2026-12-01: "redo the character portraits based off the
kept images ... stay true to the original kept images"). The approved portrait prompt (face canon, neutral expression)
with the medium-dark scene words in place of the grey studio light, and the character's own kept still as an IPAdapter
style reference (style only: content stays the prompt's). Writes to out/kept-portrait/, never over a sheet.
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/kept_portrait.py WHO STATE [SEED ...]"""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
from narrator import design_sheets as ds
from narrator.designs import load_designs

OUT = Path(__file__).parent / "out" / "kept-portrait"
URL = "http://192.168.10.41:8188"


async def main(who: str, state: str, seeds: list[int]) -> None:
    from narrator.comfyui_backend import ComfyUIBackend
    from v12_lora import house_ref
    d = load_designs()[who]
    ref = house_ref(who)
    if not ref:
        sys.exit(f"{who} has no kept library still")
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=900.0)
    image = await be.upload_image(f"kept-{ref.name}", ref.read_bytes())
    pos, neg = ds.kept_portrait_prompt(d, state)
    OUT.mkdir(parents=True, exist_ok=True)
    for seed in seeds or [d.seed]:
        out = OUT / f"{who}-{state}-{seed}.png"
        out.write_bytes(await be.run_workflow(ds.kept_style_workflow(ds.sheet_workflow(pos, neg, seed, size=ds.EXPRESSION_SIZE), image)))
        print(who, state, out, flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        asyncio.run(main(a[0], a[1], [int(x) for x in a[2:]]))
    finally:
        import v6_posed_anime as v6
        v6.v1.comfy_free()
