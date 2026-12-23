"""Face import (spec docs/superpowers/specs/2026-12-22-face-import-design.md): the attribute vocabulary and the ComfyUI
workflows, as proven in tools/photo_first/face_trial.py. Pure builders; no network, no image libraries."""

from narrator.design_sheets import candidate_workflow, edit_workflow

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
FROM_PHOTO_NEGATIVE = "nude, nsfw, cleavage, revealing clothes, see-through, suggestive, lighter skin"
EDIT_B = ("Redraw this person as an anime character in a neon cyberpunk anime screenshot style, cel shading, thick "
          "outlines, night. Keep the face exactly as it is in the photo. Add nothing the photo does not show: no beard, "
          "moustache, glasses, jewellery, tattoos or face markings unless they are in the photo.")
EDIT_W = ("Replace the face and hair of the main person in picture 1 with the face and hair of the person in picture 2. "
          "Draw the new face in picture 1's exact art style, colours and lighting. Keep everything else in picture 1 "
          "the same: pose, clothes, body, background and framing.")
# Never name a feature the photo lacks: the edit draws what it reads (trial rounds 1 and 4 added glasses and beards).
DEPTH_CONTROLNET = "noob_sdxl_controlnet_depth.safetensors"
SIZE = (896, 1152)


def attribute_tags(a: dict) -> list[str]:
    """Danbooru tags from the confirmed answers, in a fixed order. Anything outside the vocabulary is dropped."""
    a = {k: v for k, v in a.items() if k in VOCAB and v in VOCAB[k]}
    t = []
    if a.get("hair_length") == "bald" or a.get("hair_colour") == "none":
        t.append("bald")
    else:
        if "hair_colour" in a:
            t.append(f"{a['hair_colour']} hair")
        t += [TAG[a[k]] for k in ("hair_length", "hair_style") if a.get(k) in TAG]
    if "eye_colour" in a:
        t.append(f"{a['eye_colour']} eyes")
    if a.get("glasses"):
        t.append("glasses")
    if a.get("facial_hair") in TAG:
        t.append(TAG[a["facial_hair"]])
    if a.get("freckles"):
        t.append("freckles")
    return t


def attribute_schema() -> dict:
    """The answer shape Ollama is held to when it reads a face photo."""
    return {"type": "object", "required": list(VOCAB), "properties": {
        k: ({"type": "boolean"} if v == [True, False] else {"type": "string", "enum": v}) for k, v in VOCAB.items()}}


def _node(class_type: str, **inputs) -> dict:
    return {"class_type": class_type, "inputs": inputs}


def photo_start_workflow(method: str, positive: str, negative: str, seed: int, photo: str = "") -> dict:
    """A first picture from the uploaded photo (node "40"). A: NoobAI depth repaint of the photo itself.
    B: Qwen turns the photo into anime first, then the same repaint, lighter."""
    if method not in ("A", "B"):
        raise ValueError(f"unknown photo method: {method!r}")
    wf = candidate_workflow(positive, negative, seed)
    source = ["40", 0]
    if method == "B":
        # the edit graph numbers from 1 and would overwrite NoobAI's nodes: move it to 100+, its photo to "40"
        edit = edit_workflow(photo, EDIT_B, seed)
        del edit["15"]
        ids = {k: "40" if k == "8" else str(100 + int(k)) for k in edit}
        for k, n in edit.items():
            n["inputs"] = {i: [ids[v[0]], v[1]] if isinstance(v, list) else v for i, v in n["inputs"].items()}
            wf[ids[k]] = n
        source = [ids["14"], 0]
    del wf["5"]
    wf["40"] = _node("LoadImage", image=photo)
    wf["30"] = _node("ImageScale", image=source, upscale_method="lanczos", width=SIZE[0], height=SIZE[1], crop="center")
    wf["31"] = _node("VAEEncode", pixels=["30", 0], vae=["4", 2])
    wf["50"] = _node("ControlNetLoader", control_net_name=DEPTH_CONTROLNET)
    wf["51"] = _node("DepthAnythingV2Preprocessor", image=["30", 0])
    wf["52"] = _node("ControlNetApplyAdvanced", positive=["6", 0], negative=["7", 0], control_net=["50", 0],
                     image=["51", 0], strength=0.7, start_percent=0.0, end_percent=0.7)
    wf["3"]["inputs"].update(latent_image=["31", 0], denoise=0.65 if method == "A" else 0.5,
                             positive=["52", 0], negative=["52", 1])
    wf["9"]["inputs"]["filename_prefix"] = "character_creator/c"
    return wf


def face_picture_workflow(picture: str, face: str, box: tuple[float, float, float, float], seed: int,
                          size: tuple[int, int]) -> dict:
    """The face from `face` drawn into `picture`, then only the head area pasted over the untouched original.
    `box` is the face in fractions (x0, y0, x1, y1) of the picture, `size` the picture's pixels."""
    if not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError(f"face box must be fractions x0 < x1, y0 < y1: {box!r}")
    wf = edit_workflow(picture, EDIT_W, seed)
    del wf["15"]
    wf["40"] = wf.pop("8")
    # not the edit graph's FluxKontextImageScale: it centre-crops to a preset ratio, so the stretched-back head would miss
    wf["9"] = _node("ImageScaleToTotalPixels", image=["40", 0], upscale_method="lanczos", megapixels=1.0,
                    resolution_steps=16)
    wf["41"] = _node("LoadImage", image=face)
    wf["42"] = _node("FluxKontextImageScale", image=["41", 0])
    for n in ("10", "11"):
        wf[n]["inputs"]["image2"] = ["42", 0]

    width, height = size
    x0, y0, x1, y1 = box[0] * width, box[1] * height, box[2] * width, box[3] * height
    w, h = x1 - x0, y1 - y0
    # grown to take in the hair
    left, top = max(0, int(x0 - .6 * w)), max(0, int(y0 - .9 * h))
    right, bottom = min(width, int(x1 + .6 * w)), min(height, int(y1 + .5 * h))
    soft = int(w / 6)
    wf["60"] = _node("GetImageSize", image=["40", 0])
    wf["61"] = _node("ImageScale", image=["14", 0], upscale_method="lanczos", width=["60", 0], height=["60", 1],
                     crop="disabled")
    wf["62"] = _node("SolidMask", value=0.0, width=width, height=height)
    wf["63"] = _node("SolidMask", value=1.0, width=right - left, height=bottom - top)
    # FeatherMask fades from its mask's own borders, so the box is feathered before it goes on the empty canvas;
    # a side lying on the picture's edge stays solid
    wf["64"] = _node("FeatherMask", mask=["63", 0], left=soft if left else 0, top=soft if top else 0,
                     right=soft if right < width else 0, bottom=soft if bottom < height else 0)
    wf["65"] = _node("MaskComposite", destination=["62", 0], source=["64", 0], x=left, y=top, operation="add")
    wf["66"] = _node("ImageCompositeMasked", destination=["40", 0], source=["61", 0], x=0, y=0, resize_source=False,
                     mask=["65", 0])
    wf["67"] = _node("SaveImage", images=["66", 0], filename_prefix="character_creator/f")
    return wf
