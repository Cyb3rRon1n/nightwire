"""World references and city life (owner 2026-12-14: "build the world references and immersive stills too", "i want to feel
and see day to day"). Writes to out/world/ only; nothing in design-data changes until the owner keeps it.
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/world_life.py refs [PLACE ...]
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/world_life.py city [SHOT ...]
refs: the sheets a place still lacks (second view, light and mood strip, props), in the kept location recipe.
city: wide stills of ordinary people going about their night, in the same recipe."""
import asyncio, sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, ".")
from narrator import design_sheets as ds
from narrator.designs import load_designs

URL, OUT, D = "http://192.168.10.41:8188", Path(__file__).parent / "out" / "world", Path("design-data")
# No dawn (the owner turned down every daytime picture, 2026-11-07): the third mood is the dead hours instead.
MOODS = ("night, neon lights, evening", "heavy rain, wet, night", "fog, 3am, most lights off, one warm lamp, night")
PLACES = ("danchi-block", "ring-line", "rins-room", "ogane-precinct", "old-family-house")
PEOPLE = "1girl, 1boy, people, person, silhouette, crowd, "
CITY = {
    "commute": "train station platform, crowd of commuters waiting, people from behind, office workers, umbrellas, backpacks, "
               "train arriving, motion blur, station signs, warm train window light, wet floor",
    "konbini": "small convenience store on a street corner, bright shop window, customer leaving with plastic bag and umbrella, "
               "parked bicycles, vending machines, power lines, rain, wet road reflections, from across the street",
    "danchi": "(apartment building exterior:1.3), concrete housing block, rows of balconies, (laundry hanging on balconies:1.2), many lit windows, "
              "person leaning on balcony railing, small food cart at the entrance, from below, looking up at building, night sky",
    "izakaya": "crowded small izakaya seen through open door from the street, customers sitting at counter from behind, steam, "
               "paper lanterns, noren curtain, cook behind counter, warm light spilling on wet street",
    "market": "covered shopping street at night, food stalls, shoppers walking, shopkeeper closing shutter, hanging lanterns, "
              "neon signs, crates of vegetables, delivery bicycle, steam, depth",
    "crossing": "(crosswalk:1.3), street level, pedestrians crossing the road, from behind, (transparent umbrellas:1.2), rain, "
                "wet asphalt reflections, zebra stripes, taxi waiting at the lights, elevated expressway in background",
}
SEEDS = {"danchi": (3, 4), "crossing": (3, 4)}  # 1 and 2 (older wording) showed no balconies, and taxis at the wrong scale

# The kept seed put a stranger in the second view of three places. Rin's room: another seed. Ring-line and ogane-precinct were
# better places than their reseeded takes, so there the stranger was erased with an edit (alternate-with-person.png = before).
VIEW_SEED = {"rins-room": 52818}
# One prop per render, joined two by two: asked for four at once the model repeated one or fused them (a bonsai growing out
# of a lantern). Plainer words where the design's own word drew the wrong thing.
# Five stayed wrong in plain words too (ticket gate, line map, station clock, mailboxes, laundry pole); those came from the
# edit model: the vending machine render with "replace the vending machine with ...".
PROP_WORDS = {"laundry pole": "clothes drying rack with shirts", "mailboxes": "grid of small metal letterboxes with letter slots, wall mounted, front view",
              "ticket gate": "automatic ticket barrier, waist-high turnstile with two flaps, card reader", "line map": "subway map, flat poster, colored lines with station dots, front view",
              "station clock": "modern round wall clock, plain white dial, black hands, front view", "energy drink": "plain teal drink can, blank label",
              "case file": "closed brown paper folder", "duty roster": "clipboard with paper", "radio": "handheld police radio",
              "tea set": "japanese teapot and teacups on tray", "bonsai": "bonsai tree in ceramic pot", "monitor": "computer monitor"}


async def render(be, f: Path, pos: str, neg: str, seed: int, **kw) -> None:
    if f.exists():
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(await be.run_workflow(ds.sheet_workflow(pos, neg, seed, **kw)))
    print(f.relative_to(OUT), flush=True)


def join_grid(files: list[Path]) -> Image.Image:
    ims = [Image.open(f).convert("RGB") for f in files]
    w, h = ims[0].size
    out = Image.new("RGB", (w * 2, h * ((len(ims) + 1) // 2)), "white")
    for i, im in enumerate(ims):
        out.paste(im, (i % 2 * w, i // 2 * h))
    return out


async def main(mode: str, names: list[str]) -> None:
    from narrator.comfyui_backend import ComfyUIBackend
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=1800.0)
    if mode == "refs":
        for slug in names or PLACES:
            d = load_designs()[slug]
            if not (D / slug / "alternate.png").exists():
                pos, neg = ds.sheet_prompt(d, "alternate")
                await render(be, OUT / slug / "alternate.png", pos.replace("no humans", "(no humans:1.3), empty place"),
                             ds._join(neg, "(1girl, 1boy, person, face:1.3)"), VIEW_SEED.get(slug, d.seed), cfg=3.5)
            if not (D / slug / "props.png").exists():
                fs = [OUT / slug / f"prop-{i}.png" for i in range(len(d.props))]
                for f, prop in zip(fs, d.props):
                    pos, neg = ds.sheet_prompt(d, "props")
                    pos = pos.replace(", ".join(d.props), f"({PROP_WORDS.get(prop, prop)}:1.3), one object, centered, full view").replace("multiple views, ", "")
                    await render(be, f, pos, ds._join(neg.replace("simple background, ", ""), "brand logo, text, multiple views"), d.seed, high_res=False)
                join_grid(fs).save(OUT / slug / "props.png")
            if not (D / slug / "moodkeys.png").exists():
                fs = [OUT / slug / f"mood-{i}.png" for i in range(len(MOODS))]
                for f, mood in zip(fs, MOODS):
                    pos, neg = ds.sheet_prompt(d, "moodkeys", mood=mood)
                    await render(be, f, pos, neg, d.seed, high_res=False, cfg=3.5)
                (OUT / slug / "moodkeys.png").write_bytes(ds.join_strip([f.read_bytes() for f in fs]))
    elif mode == "city":
        neg = ds._join(ds.NEGATIVE, ds._LOCATION_NEGATIVE.replace(PEOPLE, ""), "child, aged down, close-up, portrait, looking at viewer")
        for name in names or CITY:
            pos = ds._join(ds.QUALITY, ds.STYLE, "scenery, wide shot, slice of life", CITY[name], ds._LOCATION_MOOD.replace("serious atmosphere", "calm atmosphere"))
            for seed in SEEDS.get(name, (1, 2)):
                await render(be, OUT / "city" / f"{name}-{seed}.png", pos, neg, seed, cfg=3.5)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2:]))
