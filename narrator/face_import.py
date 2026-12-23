"""Face import (spec docs/superpowers/specs/2026-12-22-face-import-design.md): the attribute vocabulary and the ComfyUI
workflows, as proven in tools/photo_first/face_trial.py (method C: c, weighted, absent, edit_w, paste_heads). Pure
builders; no network, no image libraries."""

from narrator.design_sheets import CHARACTER_SHEET_STYLE, TURNAROUND_TAGS, candidate_workflow, edit_workflow
from narrator.image_prompt import STYLE

VOCAB = {
    "hair_colour": ["black", "brown", "blonde", "red", "grey", "white", "none"],
    "hair_length": ["bald", "very short", "short", "medium", "long"],
    "hair_style": ["straight", "wavy", "curly", "coily", "braids", "undercut", "shaved"],
    "eye_colour": ["brown", "blue", "green", "grey"],
    "glasses": [True, False],
    "facial_hair": ["none", "stubble", "moustache", "beard", "goatee"],
    "freckles": [True, False],
    # For the drawing only (trial round 7): the face's build is set there and the edit can't undo it. Adult bands only:
    # a reading can never draw anyone younger than the 20s words.
    "age_band": ["20s", "30s", "40s", "50s", "60s+"],
    "face_shape": ["oval", "round", "square", "long"],
}
YEARS = {"20s": 25, "30s": 35, "40s": 45, "50s": 55, "60s+": 65}
SHAPE = {"round": "round face, full cheeks, soft jawline", "oval": "oval face", "square": "square jaw", "long": "long face"}
# The trial's adult guard (tools/imagegen.MATURE_18_NEG). Only "round face" ever leaves it, for a round-faced adult.
ADULT_NEGATIVE = "child face, baby face, round face, youthful face, oversized eyes, small nose, loli face, underage"
TAG = {"very short": "very short hair", "short": "short hair", "medium": "medium hair", "long": "long hair",
       "wavy": "wavy hair", "curly": "curly hair", "coily": "curly hair, afro", "braids": "braid, multiple braids",
       "undercut": "undercut", "shaved": "very short hair, buzz cut", "moustache": "mustache", "beard": "beard", "goatee": "goatee", "stubble": "stubble"}
FROM_PHOTO_NEGATIVE = "nude, nsfw, cleavage, revealing clothes, see-through, suggestive, lighter skin"
EDIT_W = ("Replace the face and hair of the main person in picture 1 with the face and hair of the person in picture 2. "
          "Draw the new face in picture 1's exact art style, colours and lighting. Keep everything else in picture 1 "
          "the same: pose, clothes, body, background and framing.")
# When the player answered their hair, the drawing's hair stays (their own answers win over the photo).
EDIT_FACE = ("Replace the face of the main person in picture 1 with the face of the person in picture 2. Keep picture 1's "
             "hair exactly as it is. Draw the new face in picture 1's exact art style, colours and lighting. Keep "
             "everything else in picture 1 the same: pose, clothes, body, background and framing.")
# Never name a feature the photo lacks: the edit draws what it reads (trial rounds 1 and 4 added glasses and beards).
FACIAL_HAIR = ("beard", "goatee", "moustache", "stubble")
# Trial rounds 6-7: names only parts every face has. Unlike the trial's LIKENESS it never names age: that would override
# the player's "Apparent age" answer, and ask the edit (which no negative guards) to keep a young-looking face.
LIKENESS = (" Keep their face shape, eye shape, nose, lips and eyebrows exactly as in picture 2: only the drawing style "
            "changes, and they are drawn as an adult.")
SIZE = (896, 1152)
# The drawing's framing; HEAD_BOX assumes it.
FRAMING = "upper body, looking at viewer"
# The trial's approved drawing words (face_trial.c, PIER): the sheet's grey studio words came back from the edit as
# checkerboard and mosaic backgrounds and a flat western cartoon look (GPU run 2026-12-23, product-c/).
PIER = "anime screenshot, anime coloring, soft cel shading, thin lineart, low contrast, muted colors, night, dim lighting"
PHOTO_SCENE = f"{FRAMING}, city street at night, {PIER}"
DEFAULT_OUTFIT = "black jacket"   # as the trial, when the player chose no outfit
# Sheet-only negatives that fight a night street (or a dark face); the rest of the creator's negative stays.
_SHEET_ONLY_NEGATIVE = {"scenery", "background clutter", "(shadow over face:1.2)", "(dark face:1.2)", "low key",
                        "underexposed", "silhouette", "black background", "(white background:1.4)",
                        "(light background:1.2)"}
PHOTO_NEGATIVE = ("multiple views, character sheet, turnaround, full body, feet, shoes, boots, legs, lower body, "
                  "flat color, simple background")
# The face in the drawing, in fractions of SIZE: the union of imgutils detect_faces on the trial's 8 method-C drawings
# (tools/photo_first/out/face-trial/f*-C-base.png, 2026-12-23). Per drawing x0 .27-.36, y0 .24-.27, x1 .75-.87,
# y1 .58-.72; mean (.296, .256, .779, .668).
HEAD_BOX = (0.27, 0.236, 0.869, 0.724)
# Grown less than a picture's head (0.35 face width each side, 0.7 face height up for the hair, 0.25 down for chin
# and neck), so the drawing's clothes and background stay: on 896x1152 the paste is x 54-896, y 0-974 (.06-1, 0-.85),
# feathered 89 px on the left and bottom. The full-size growth kept 97% of the edit and brought the photo's t-shirts.
HEAD_GROW = (0.35, 0.7, 0.25)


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


def prompt_tags(a: dict) -> list[str]:
    """attribute_tags with the hair style weighted, for the prompt only (trial round 3 drew curls wavy and a short cut
    spiky). Players see the plain tags."""
    style = TAG.get(a["hair_style"]) if a.get("hair_style") in VOCAB["hair_style"] else None
    if not style:
        return attribute_tags(a)
    parts = style.split(", ")
    # a plain tag the weighted style repeats goes ("very short hair" with a shaved head)
    return [", ".join(f"({x}:1.3)" for x in parts) if t == style else t for t in attribute_tags(a) if t == style or t not in parts]


def absent(a: dict) -> list[str]:
    """Facial hair the photo does not show, for the negative (trial round 3 drew a goatee on a moustache). A beard keeps
    moustache and stubble allowed. Nothing when facial hair isn't in `a`: the player answered it, or never wants it."""
    shown = a.get("facial_hair")
    if shown not in VOCAB["facial_hair"]:
        return []
    return [TAG[f] for f in FACIAL_HAIR if f != shown and not (shown == "beard" and f in ("moustache", "stubble"))]


def shape_tags(a: dict) -> list[str]:
    """The drawing words for the person's age and face shape (trial round 7). Nothing for what isn't in `a`."""
    t = []
    if a.get("age_band") in VOCAB["age_band"]:
        t += [f"{YEARS[a['age_band']]} years old", "mature face", "adult proportions"]
        if YEARS[a["age_band"]] >= 50:
            t.append("wrinkles, crow's feet")
    if a.get("face_shape") in VOCAB["face_shape"]:
        t.append(SHAPE[a["face_shape"]])
    return t


def edit_prompt(a: dict, own_hair: bool = False) -> str:
    """EDIT_W (EDIT_FACE when the player answered their hair) plus LIKENESS and only what the photo shows: round 4 put glasses and
    beards on people without them. `a` is the glasses and facial hair the photo shows and the player kept."""
    keep = (["glasses"] if a.get("glasses") is True else []) + \
        ([TAG[a["facial_hair"]]] if a.get("facial_hair") in FACIAL_HAIR else [])
    return (EDIT_FACE if own_hair else EDIT_W) + (f" Keep their {' and '.join(keep)} exactly as in picture 2." if keep else "") \
        + LIKENESS


def attribute_schema() -> dict:
    """The answer shape Ollama is held to when it reads a face photo."""
    return {"type": "object", "required": list(VOCAB), "properties": {
        k: ({"type": "boolean"} if v == [True, False] else {"type": "string", "enum": v}) for k, v in VOCAB.items()}}


def _node(class_type: str, **inputs) -> dict:
    return {"class_type": class_type, "inputs": inputs}


def photo_start_workflow(positive: str, negative: str, seed: int, attributes: dict, edit: str, photo: str = "") -> dict:
    """Method C (owner kept it 2026-12-23): the character drawn from words only (no photo pixels), upper body on a night
    street in the trial's words, then the photo's face put on with the two-picture edit (the photo is picture 2, node
    "40", the edit's prompt `edit`) and only the head area kept. `positive` and `negative` are the creator's character
    sheet prompt; `positive` already holds prompt_tags of `attributes`, the photo's reading the player kept. Their
    age_band and face_shape are added here."""
    if CHARACTER_SHEET_STYLE not in positive or TURNAROUND_TAGS not in positive:
        # anything else could frame the face away from HEAD_BOX
        raise ValueError("a photo start needs the character sheet prompt")
    positive = ", ".join([positive.replace(CHARACTER_SHEET_STYLE, STYLE).replace(
        TURNAROUND_TAGS, "solo, upper body, portrait, looking at viewer"), *shape_tags(attributes), PHOTO_SCENE])
    dropped = _SHEET_ONLY_NEGATIVE | ({"round face"} if attributes.get("face_shape") == "round" else set())
    if ADULT_NEGATIVE not in negative:   # the creator's from_photo prompts already carry it
        negative = f"{negative}, {ADULT_NEGATIVE}"
    negative = ", ".join([*(t for t in negative.split(", ") if t not in dropped), PHOTO_NEGATIVE,
                          *absent(attributes)])
    wf = candidate_workflow(positive, negative, seed)
    wf["5"]["inputs"].update(width=SIZE[0], height=SIZE[1])
    wf["40"] = _node("LoadImage", image=photo)
    # the edit numbers its nodes from 1 and would overwrite NoobAI's: it goes at 100+
    wf["9"]["inputs"].update(images=_put_face(wf, ["8", 0], ["40", 0], edit, seed, HEAD_BOX, SIZE, 100, HEAD_GROW),
                             filename_prefix="character_creator/c")
    return wf


def face_picture_workflow(picture: str, face: str, box: tuple[float, float, float, float], seed: int,
                          size: tuple[int, int]) -> dict:
    """The face from `face` drawn into `picture`, then only the head area pasted over the untouched original.
    `box` is the face in fractions (x0, y0, x1, y1) of the picture, `size` the picture's pixels."""
    # no prompt line for glasses or facial hair: these sessions have no reading of the face photo
    wf = {"40": _node("LoadImage", image=picture), "41": _node("LoadImage", image=face)}
    wf["67"] = _node("SaveImage", images=_put_face(wf, ["40", 0], ["41", 0], EDIT_W, seed, box, size),
                     filename_prefix="character_creator/f")
    return wf


def _put_face(wf: dict, picture: list, face: list, prompt: str, seed: int, box: tuple[float, float, float, float],
              size: tuple[int, int], at: int = 0, grow: tuple[float, float, float] = (0.6, 0.9, 0.5)) -> list:
    """Adds to `wf` the two-picture edit (picture 1 = `picture`, picture 2 = `face`, both node outputs), its nodes
    numbered from `at`, and the head area of the edit pasted over `picture`. Returns the pasted result's output.
    `grow` widens the face box for the hair: (each side, up, down), in face widths and heights."""
    if not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError(f"face box must be fractions x0 < x1, y0 < y1: {box!r}")

    def n(k: int) -> str:
        return str(at + k)

    edit = edit_workflow("", prompt, seed)
    del edit["8"], edit["15"]
    taken = wf.keys() & ({n(int(k)) for k in edit} | {n(k) for k in (42, *range(60, 67))})
    if taken:
        raise ValueError(f"the face edit would overwrite nodes {sorted(taken)}: number it from a higher `at`")
    for k, node in edit.items():
        node["inputs"] = {i: [n(int(v[0])), v[1]] if isinstance(v, list) else v for i, v in node["inputs"].items()}
        wf[n(int(k))] = node
    # not the edit graph's FluxKontextImageScale: it centre-crops to a preset ratio, so the stretched-back head would miss
    wf[n(9)] = _node("ImageScaleToTotalPixels", image=picture, upscale_method="lanczos", megapixels=1.0,
                     resolution_steps=16)
    wf[n(42)] = _node("FluxKontextImageScale", image=face)
    for k in (10, 11):
        wf[n(k)]["inputs"]["image2"] = [n(42), 0]

    width, height = size
    x0, y0, x1, y1 = box[0] * width, box[1] * height, box[2] * width, box[3] * height
    w, h = x1 - x0, y1 - y0
    side, up, down = grow
    left, top = max(0, int(x0 - side * w)), max(0, int(y0 - up * h))
    right, bottom = min(width, int(x1 + side * w)), min(height, int(y1 + down * h))
    soft = int(w / 6)
    wf[n(60)] = _node("GetImageSize", image=picture)
    wf[n(61)] = _node("ImageScale", image=[n(14), 0], upscale_method="lanczos", width=[n(60), 0], height=[n(60), 1],
                      crop="disabled")
    wf[n(62)] = _node("SolidMask", value=0.0, width=width, height=height)
    wf[n(63)] = _node("SolidMask", value=1.0, width=right - left, height=bottom - top)
    # FeatherMask fades from its mask's own borders, so the box is feathered before it goes on the empty canvas;
    # a side lying on the picture's edge stays solid
    wf[n(64)] = _node("FeatherMask", mask=[n(63), 0], left=soft if left else 0, top=soft if top else 0,
                      right=soft if right < width else 0, bottom=soft if bottom < height else 0)
    wf[n(65)] = _node("MaskComposite", destination=[n(62), 0], source=[n(64), 0], x=left, y=top, operation="add")
    wf[n(66)] = _node("ImageCompositeMasked", destination=picture, source=[n(61), 0], x=0, y=0, resize_source=False,
                      mask=[n(65), 0])
    return [n(66), 0]
