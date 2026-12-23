"""Face import trial (spec docs/superpowers/specs/2026-12-22-face-import-design.md). Made-up faces only, no real people.

Steps, run in order from the worktree (GPU steps through gentle.py):
  faces    Z-Image: 8 made-up adult face photos + 2 stand-in "wallpapers" (painterly, 3D); fetches one Nightwire still
  attrs    NUC qwen3-vl:4b reads hair, eyes, glasses, facial hair, freckles (closed vocabulary; never age, gender, ethnicity)
  edit     Qwen-Image-Edit-2511: B photo -> anime; W face photo into each stand-in picture (two-picture edit)
  anime    NoobAI: A depth repaint of the photo (0.65); B repaint of the edit (0.5)
  paste    W: keep only the head area of each edit, pasted over the untouched picture
"""
import asyncio, base64, io, json, sys, urllib.request
from pathlib import Path

sys.path.insert(0, ".")
from PIL import Image, ImageFilter

URL = "http://192.168.10.41:8188"
NUC = "http://192.168.10.21:11434"
OUT = Path(__file__).parent / "out" / "face-trial"
SIZE = (896, 1152)

# Each made-up face: the prompt for the photo, and the two answers a player gives themselves (presentation, skin swatch).
FACES = {
    "f1": ("a man in his thirties with dark brown skin, short black coily hair and a full trimmed beard", "1boy", "dark skin"),
    "f2": ("a woman in her twenties, East Asian, long straight black hair, thin black-framed glasses", "1girl", ""),
    "f3": ("a man in his forties, South Asian, brown skin, wavy black hair, a moustache, round glasses", "1boy", "dark skin"),
    "f4": ("a woman in her thirties with pale skin, curly red shoulder-length hair and freckles", "1girl", ""),
    "f5": ("a man in his twenties, Southeast Asian, light brown skin, short black undercut hair, clean-shaven", "1boy", "tan"),
    "f6": ("a woman in her thirties with dark skin and long black box braids", "1girl", "dark skin"),
    "f7": ("a man in his thirties, Latino, tan skin, shaved bald head, a goatee", "1boy", "tan"),
    "f8": ("a man in his fifties with fair skin, short grey hair, rectangular glasses", "1boy", ""),
}
PHOTO = ("candid smartphone photo of {}, head and shoulders, looking at the camera, plain wall behind, soft indoor light, "
         "casual t-shirt, natural skin texture, sharp focus")
WALLS = {
    "paint": "digital painting wallpaper, painterly brush strokes, a lone man in a dark travelling cloak standing on a rocky "
             "cliff at night under a huge moon, three-quarter view, his face clearly visible, fantasy concept art",
    "render": "stylized 3D animated film still, a woman astronaut with her helmet off inside a neon-lit space station "
              "corridor at night, upper body, face clearly visible, soft subsurface skin, cinematic lighting",
}
NIGHTWIRE = "http://192.168.10.41:8080/world/dl-jun-arakawa-130-full.jpg"  # "Jun closing up", a kept still
# Who goes into which picture: a matching presentation, two faces each.
PAIRS = {"nightwire": ("f1", "f5"), "paint": ("f7", "f8"), "render": ("f2", "f6")}

VOCAB = {
    "hair_colour": ["black", "brown", "blonde", "red", "grey", "white", "none"],
    "hair_length": ["bald", "very short", "short", "medium", "long"],
    "hair_style": ["straight", "wavy", "curly", "coily", "braids", "undercut", "shaved"],
    "eye_colour": ["brown", "blue", "green", "grey"],
    "glasses": [True, False],
    "facial_hair": ["none", "stubble", "moustache", "beard", "goatee"],
    "freckles": [True, False],
}
TAG = {"very short": "very short hair", "short": "short hair", "medium": "medium hair", "long": "long hair",
       "wavy": "wavy hair", "curly": "curly hair", "coily": "curly hair, afro", "braids": "braid, multiple braids",
       "undercut": "undercut", "shaved": "very short hair, buzz cut", "moustache": "mustache", "beard": "beard", "goatee": "goatee", "stubble": "stubble"}
HOUSE = "anime screenshot coloring, cel shading, thick outlines, night, cyberpunk, neon rim light, high contrast"
EDIT_B = ("Redraw this person as an anime character in a neon cyberpunk anime screenshot style, cel shading, thick "
          "outlines, night. Keep the face exactly as it is in the photo. Add nothing the photo does not show: no beard, "
          "moustache, glasses, jewellery, tattoos or face markings unless they are in the photo.")
EDIT_W = ("Replace the face and hair of the main person in picture 1 with the face and hair of the person in picture 2. "
          "Draw the new face in picture 1's exact art style, colours and lighting. Keep everything else in picture 1 "
          "the same: pose, clothes, body, background and framing.")


def edit_w(a: dict) -> str:
    """EDIT_W plus only what the photo shows: naming an absent feature draws it (round 4 put glasses and beards on
    people without them)."""
    keep = (["glasses"] if a["glasses"] else []) + ([TAG[a["facial_hair"]]] if a["facial_hair"] in TAG else [])
    return EDIT_W + (f" Keep their {' and '.join(keep)} exactly as in picture 2." if keep else "")


def tags(a: dict) -> list[str]:
    """Danbooru tags from the confirmed answers, in a fixed order."""
    t = []
    if a["hair_length"] == "bald" or a["hair_colour"] == "none":
        t.append("bald")
    else:
        t += [f"{a['hair_colour']} hair", TAG[a["hair_length"]]]
        if a["hair_style"] in TAG:
            t.append(TAG[a["hair_style"]])
    t.append(f"{a['eye_colour']} eyes")
    if a["glasses"]:
        t.append("glasses")
    if a["facial_hair"] in TAG:
        t.append(TAG[a["facial_hair"]])
    if a["freckles"]:
        t.append("freckles")
    return t


FACIAL_HAIR = ("beard", "goatee", "moustache", "stubble")


def absent(a: dict) -> list[str]:
    """Facial hair the photo does not show, for the negative (round 3 drew a goatee on a moustache)."""
    return [TAG[f] for f in FACIAL_HAIR if f != a["facial_hair"] and not (a["facial_hair"] == "beard" and f in ("moustache", "stubble"))]


def weighted(a: dict, t: list[str]) -> list[str]:
    """Prompt-only: the hair style weighted (round 3 drew curls wavy and a short cut spiky). Players see plain tags."""
    style = TAG.get(a["hair_style"], "")
    return [", ".join(f"({x}:1.3)" for x in w.split(", ")) if w == style else w for w in t]


def comfy_free():
    req = urllib.request.Request(f"{URL}/free", data=b'{"unload_models":true,"free_memory":true}',
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30)


def zimage_wf(text: str, seed: int, size=SIZE) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_bf16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8_mixed.safetensors", "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "5": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.0}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["2", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": size[0], "height": size[1], "batch_size": 1}},
        "9": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
              "denoise": 1.0, "model": ["5", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["13", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": "nightwire_facetrial/z", "images": ["8", 0]}},
    }


def two_picture_wf(picture: str, face: str, prompt: str, seed: int) -> dict:
    """Qwen edit with picture 1 as the canvas and picture 2 as the face to bring in."""
    from narrator.design_sheets import edit_workflow
    wf = edit_workflow(picture, prompt, seed)
    # Keep the picture's shape (the Kontext scale crops to a preset ratio, which shifts the head when pasted back).
    wf["9"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["8", 0], "upscale_method": "lanczos",
               "megapixels": 1.0, "resolution_steps": 16}}
    wf["16"] = {"class_type": "LoadImage", "inputs": {"image": face}}
    wf["17"] = {"class_type": "FluxKontextImageScale", "inputs": {"image": ["16", 0]}}
    for n in ("10", "11"):
        wf[n]["inputs"]["image2"] = ["17", 0]
    return wf


def anime_wf(photo: str, depth: str, text: str, subject: str, seed: int, denoise: float) -> dict:
    from tools.imagegen import build
    neg = ("photorealistic, photo, 3d, realistic, text, logo, extra limbs, cleavage, nude, lighter skin, "
           "tattoo, facial tattoo, facial mark, glowing lines on skin, circuitry on skin")  # as the product (PHOTO_EXTRA_NEGATIVE)
    wf = build(text, "portrait", False, neg, "base", seed, subject=subject)
    wf["5"]["inputs"].update(width=SIZE[0], height=SIZE[1])
    wf["30"] = {"class_type": "LoadImage", "inputs": {"image": photo}}
    wf["31"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["30", 0], "vae": ["4", 2]}}
    wf["40"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "noob_sdxl_controlnet_depth.safetensors"}}
    wf["41"] = {"class_type": "LoadImage", "inputs": {"image": depth}}
    wf["42"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["6", 0], "negative": ["7", 0], "control_net": ["40", 0],
                "image": ["41", 0], "strength": 0.7, "start_percent": 0.0, "end_percent": 0.7}}
    wf["3"]["inputs"].update(latent_image=["31", 0], denoise=denoise, positive=["42", 0], negative=["42", 1])
    wf["9"]["inputs"]["filename_prefix"] = "nightwire_facetrial/anime"
    return wf


def backend():
    from narrator.comfyui_backend import ComfyUIBackend
    return ComfyUIBackend(base_url=URL, profile="noobai", timeout=900.0)


def fit(p: Path, size=SIZE) -> bytes:
    im = Image.open(p).convert("RGB").resize(size, Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


async def faces():
    OUT.mkdir(parents=True, exist_ok=True)
    be = backend()
    for k, (who, _, _) in FACES.items():
        if not (OUT / f"{k}.png").exists():
            (OUT / f"{k}.png").write_bytes(await be.run_workflow(zimage_wf(PHOTO.format(who), 7)))
            print("face", k, flush=True)
    for k, text in WALLS.items():
        if not (OUT / f"wall-{k}.png").exists():
            (OUT / f"wall-{k}.png").write_bytes(await be.run_workflow(zimage_wf(text, 7, (1216, 832))))
            print("wall", k, flush=True)
    if not (OUT / "wall-nightwire.png").exists():
        Image.open(io.BytesIO(urllib.request.urlopen(NIGHTWIRE).read())).convert("RGB").save(OUT / "wall-nightwire.png")


def attrs():
    """Closed-vocabulary reading on the NUC (the AI stays off the GPU box's card)."""
    schema = {"type": "object", "required": list(VOCAB), "properties": {
        k: ({"type": "boolean"} if v == [True, False] else {"type": "string", "enum": v}) for k, v in VOCAB.items()}}
    for k in FACES:
        img = base64.b64encode((OUT / f"{k}.png").read_bytes()).decode()
        body = {"model": "qwen3-vl:4b", "stream": False, "format": schema, "options": {"temperature": 0},
                "messages": [{"role": "user", "images": [img], "content":
                              "Describe only this person's hair colour, hair length, hair style, eye colour, whether they "
                              "wear glasses, facial hair and freckles. Answer in the JSON schema."}]}
        req = urllib.request.Request(f"{NUC}/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        a = json.loads(json.loads(urllib.request.urlopen(req, timeout=300).read())["message"]["content"])
        (OUT / f"{k}.attrs.json").write_text(json.dumps(a, indent=1))
        print(k, tags(a), flush=True)


async def edit():
    be = backend()
    for k in FACES:
        name = await be.upload_image(f"ft-{k}.png", (OUT / f"{k}.png").read_bytes())
        for s in (1, 2):
            p = OUT / f"{k}-B-edit-{s}.png"
            if not p.exists():
                p.write_bytes(await be.run_workflow(__import__("narrator.design_sheets", fromlist=["x"]).edit_workflow(name, EDIT_B, s)))
                print("B edit", k, s, flush=True)
    for wall, ks in PAIRS.items():
        pic = await be.upload_image(f"ft-wall-{wall}.png", (OUT / f"wall-{wall}.png").read_bytes())
        for k in ks:
            face = await be.upload_image(f"ft-{k}.png", (OUT / f"{k}.png").read_bytes())
            for s in (1, 2, 3):
                p = OUT / f"W-{wall}-{k}-{s}.png"
                if not p.exists():
                    a = json.loads((OUT / f"{k}.attrs.json").read_text())
                    p.write_bytes(await be.run_workflow(two_picture_wf(pic, face, edit_w(a), s)))
                    print("W edit", wall, k, s, flush=True)


async def anime():
    from tools.shorts.plate_camera import depth_map
    be = backend()
    for k, (_, subject, skin) in FACES.items():
        a = json.loads((OUT / f"{k}.attrs.json").read_text())
        text = ", ".join(tags(a) + ([skin] if skin else []) + ["black jacket", HOUSE])
        jobs = [("A", OUT / f"{k}.png", 0.65)] + [(f"B{s}", OUT / f"{k}-B-edit-{s}.png", 0.5) for s in (1, 2)]
        for label, src, dn in jobs:
            depth = src.with_suffix(".depth.png")
            if not depth.exists():
                Image.open(io.BytesIO(fit(src))).save(src.with_suffix(".fit.png"))
                depth_map(src.with_suffix(".fit.png")).save(depth)
            pn = await be.upload_image(f"ft-{src.stem}.png", fit(src))
            dn_ = await be.upload_image(f"ft-{src.stem}-depth.png", depth.read_bytes())
            for s in ((5, 6) if label == "A" else (5,)):
                p = OUT / f"{k}-{label}-anime-{s}.png"
                if not p.exists():
                    p.write_bytes(await be.run_workflow(anime_wf(pn, dn_, text, subject, s, dn)))
                    print("anime", k, label, s, flush=True)


# Round 2 (lead 2026-12-22): B dropped (the edit model's own cartoon look survives the repaint); A in the pier
# artist's words (the one-artist target) at two strengths, to see how far the style can move before the likeness goes.
PIER = "anime screenshot, anime coloring, soft cel shading, thin lineart, low contrast, muted colors, night, dim lighting"


async def pier():
    from tools.shorts.plate_camera import depth_map
    be = backend()
    for k, (_, subject, skin) in FACES.items():
        a = json.loads((OUT / f"{k}.attrs.json").read_text())
        text = ", ".join(tags(a) + ([skin] if skin else []) + ["black jacket", PIER])
        src = OUT / f"{k}.png"
        depth = src.with_suffix(".depth.png")
        if not depth.exists():
            Image.open(io.BytesIO(fit(src))).save(src.with_suffix(".fit.png"))
            depth_map(src.with_suffix(".fit.png")).save(depth)
        pn = await be.upload_image(f"ft-{src.stem}.png", fit(src))
        dn_ = await be.upload_image(f"ft-{src.stem}-depth.png", depth.read_bytes())
        for dn in (0.65, 0.75):
            p = OUT / f"{k}-P{int(dn * 100)}-5.png"
            if not p.exists():
                p.write_bytes(await be.run_workflow(anime_wf(pn, dn_, text, subject, 5, dn)))
                print("pier", k, dn, flush=True)


def head_mask(orig: Image.Image) -> Image.Image | None:
    """The head area (face box, grown to take in the hair), feathered."""
    from imgutils.detect import detect_faces
    found = detect_faces(orig)
    if not found:
        return None
    (x0, y0, x1, y1), _, _ = max(found, key=lambda f: (f[0][2] - f[0][0]) * (f[0][3] - f[0][1]))
    w, h = x1 - x0, y1 - y0
    box = (max(0, int(x0 - .6 * w)), max(0, int(y0 - .9 * h)), min(orig.width, int(x1 + .6 * w)), min(orig.height, int(y1 + .5 * h)))
    mask = Image.new("L", orig.size, 0)
    mask.paste(255, box)
    return mask.filter(ImageFilter.GaussianBlur(max(6, w // 6)))


def paste_heads(orig_path: Path, edits: list[Path]):
    orig = Image.open(orig_path).convert("RGB")
    mask = head_mask(orig)
    if mask is None:
        print("no face found in", orig_path.name); return
    for src in edits:
        if src.exists():
            ed = Image.open(src).convert("RGB").resize(orig.size, Image.LANCZOS)
            Image.composite(ed, orig, mask).save(src.with_suffix(".head.png"))


def paste():
    """Keep only the head area of each W edit, over the original."""
    for wall, ks in PAIRS.items():
        paste_heads(OUT / f"wall-{wall}.png", [OUT / f"W-{wall}-{k}-{s}.png" for k in ks for s in (1, 2, 3)])
        print("pasted", wall, flush=True)


# Round 3 (lead 2026-12-22): the repaint never left its semi-real look, so method C draws the character in house words
# from the photo reader's description (no photo pixels), then puts the face on with the W edit that held our style.
async def c():
    from tools.imagegen import build
    be = backend()
    neg = "photorealistic, photo, 3d, realistic, text, logo, extra limbs, cleavage, nude, tattoo, facial mark, glowing lines on skin"
    for k, (_, subject, skin) in FACES.items():
        a = json.loads((OUT / f"{k}.attrs.json").read_text())
        text = ", ".join(weighted(a, tags(a)) + ([skin] if skin else []) + ["black jacket", "upper body, looking at viewer, city street at night", PIER])
        base = OUT / f"{k}-C-base.png"
        if not base.exists():
            wf = build(text, "portrait", False, ", ".join([neg] + absent(a)), "base", 5, subject=subject)
            wf["5"]["inputs"].update(width=SIZE[0], height=SIZE[1])
            base.write_bytes(await be.run_workflow(wf))
            print("C base", k, flush=True)
        pic = await be.upload_image(f"ft-{k}-C-base.png", base.read_bytes())
        face = await be.upload_image(f"ft-{k}.png", (OUT / f"{k}.png").read_bytes())
        for s in (1, 2):
            p = OUT / f"{k}-C-{s}.png"
            if not p.exists():
                p.write_bytes(await be.run_workflow(two_picture_wf(pic, face, edit_w(a), s)))
                print("C edit", k, s, flush=True)


# Round 6 (owner 2026-12-23: "good interpretation of face but still not quite similar"): the house style pushes every
# face to one anime build (harder, older). L1 names the parts every face has (safe: nothing absent is named); L2 runs
# the same edit twice so the face is pulled toward the photo again.
LIKENESS = (" Keep their face shape, eye shape, nose, lips, eyebrows and age exactly as in picture 2: only the drawing "
            "style changes.")
SIX = ("f1", "f2", "f3", "f5", "f8")


async def likeness():
    be = backend()
    for k in SIX:
        a = json.loads((OUT / f"{k}.attrs.json").read_text())
        prompt = edit_w(a) + LIKENESS
        pic = await be.upload_image(f"ft-{k}-C-base.png", (OUT / f"{k}-C-base.png").read_bytes())
        face = await be.upload_image(f"ft-{k}.png", (OUT / f"{k}.png").read_bytes())
        for s in (1, 2):
            p = OUT / f"{k}-L1-{s}.png"
            if not p.exists():
                p.write_bytes(await be.run_workflow(two_picture_wf(pic, face, prompt, s)))
                print("L1", k, s, flush=True)
        first = OUT / f"{k}-L1-1.png"
        p = OUT / f"{k}-L2-1.png"
        if not p.exists():
            again = await be.upload_image(f"ft-{k}-L1-1.png", first.read_bytes())
            p.write_bytes(await be.run_workflow(two_picture_wf(again, face, prompt, 3)))
            print("L2", k, flush=True)


def likeness_paste():
    for k in SIX:
        paste_heads(OUT / f"{k}-C-base.png", [OUT / f"{k}-L1-1.png", OUT / f"{k}-L1-2.png", OUT / f"{k}-L2-1.png"])


# Round 7 (lead 2026-12-23): likeness wording helped only face 8; the drawing sets the face's build. imagegen fixes every
# man at "30 years old, defined jawline" and the adult guard negates "round face", so a round-faced 20-something can't
# come out right. Here the age and face shape come from the photo (by hand, standing in for a reader that would give
# them); the guard keeps every child/baby/underage word and drops only "round face" for a round-faced adult.
SHAPE = {"f1": (33, "oval face"), "f2": (26, "oval face"), "f5": (25, "round face, full cheeks, soft jawline"),
         "f8": (55, "oval face, wrinkles, crow's feet")}


async def shaped():
    from tools.imagegen import build, MATURE_18, MATURE_18_MALE
    be = backend()
    neg = "photorealistic, photo, 3d, realistic, text, logo, extra limbs, cleavage, nude, tattoo, facial mark, glowing lines on skin"
    for k, (age, shape) in SHAPE.items():
        a = json.loads((OUT / f"{k}.attrs.json").read_text())
        _, subject, skin = FACES[k]
        text = ", ".join(weighted(a, tags(a)) + ([skin] if skin else []) + [shape, "black jacket",
                         "upper body, looking at viewer, city street at night", PIER])
        base = OUT / f"{k}-S-base.png"
        if not base.exists():
            wf = build(text, "portrait", False, ", ".join([neg] + absent(a)), "base", 5, subject=subject)
            wf["5"]["inputs"].update(width=SIZE[0], height=SIZE[1])
            for n in wf.values():
                if n["class_type"] == "CLIPTextEncode":
                    t = n["inputs"]["text"]
                    t = t.replace("30 years old", f"{age} years old").replace("25 years old", f"{age} years old")
                    t = t.replace("defined jawline, ", "") if "round" in shape else t
                    t = t.replace("round face, ", "") if "round" in shape else t
                    n["inputs"]["text"] = t
            base.write_bytes(await be.run_workflow(wf))
            print("S base", k, flush=True)
        pic = await be.upload_image(f"ft-{k}-S-base.png", base.read_bytes())
        face = await be.upload_image(f"ft-{k}.png", (OUT / f"{k}.png").read_bytes())
        for s in (1, 2):
            p = OUT / f"{k}-S-{s}.png"
            if not p.exists():
                p.write_bytes(await be.run_workflow(two_picture_wf(pic, face, edit_w(a) + LIKENESS, s)))
                print("S edit", k, s, flush=True)


def shaped_paste():
    for k in SHAPE:
        paste_heads(OUT / f"{k}-S-base.png", [OUT / f"{k}-S-{s}.png" for s in (1, 2)])


def c_paste():
    for k in FACES:
        paste_heads(OUT / f"{k}-C-base.png", [OUT / f"{k}-C-{s}.png" for s in (1, 2)])


if __name__ == "__main__":
    step = sys.argv[1]
    try:
        {"faces": lambda: asyncio.run(faces()), "attrs": attrs, "edit": lambda: asyncio.run(edit()),
         "anime": lambda: asyncio.run(anime()), "pier": lambda: asyncio.run(pier()), "paste": paste,
         "c": lambda: asyncio.run(c()), "c_paste": c_paste,
         "likeness": lambda: asyncio.run(likeness()), "likeness_paste": likeness_paste,
         "shaped": lambda: asyncio.run(shaped()), "shaped_paste": shaped_paste}[step]()
    finally:
        if step in ("faces", "edit", "anime", "pier", "c", "likeness", "shaped"):
            comfy_free()
