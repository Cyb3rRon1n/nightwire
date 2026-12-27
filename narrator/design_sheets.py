"""Phase 19b sheet prompts and ComfyUI workflows (19a look) for the design studio.
Pure builders plus two Pillow helpers; no network here."""

import io
import re

from narrator.designs import Design, parse_expression
from narrator.image_prompt import NEGATIVE, QUALITY, STYLE, _below_chest, weight

CHECKPOINT = "NoobAI-XL-Vpred-v1.0.safetensors"
LORA = "Smooth_Booster_v3.safetensors"
UPSCALER = "2x-AnimeSharpV2_RPLKSR_Soft.pth"
BASE_SIZE = (1216, 832)
SHEET_SIZE = (3648, 2496)
SHEET_STYLE = ("anime coloring, cel shading, thick outlines, official art, flat lighting, simple background, "
               "white background")
# Turnarounds and colour guides: the portraits' drawn look under plain light on mid-grey, so a sheet shows the same
# person in true colours (owner approved, 2026-11-02; glossy `official art` read as a different person).
CHARACTER_SHEET_STYLE = ("anime screenshot, anime coloring, cel shading, thick outlines, simple background, (grey background:1.3), "
                         "even lighting, front lighting, cyberpunk")
_SHEET_GUARD = ("(realistic:1.4), (photorealistic:1.4), (photo (medium):1.3), (3d:1.3), (semi-realistic:1.3), painterly, oil painting, "
                "(skin texture:1.3), pores, airbrushed, detailed skin, hairy, (shadow over face:1.2), (dark face:1.2), low key, "
                "underexposed, silhouette, black background, multiple heads, extra heads, disembodied head, "
                "(white background:1.4), (light background:1.2)")  # "white" pulls pale outfits that change from view to view
# Tattoos, scars and the like belong in each character's own tags: listed here they appeared on everyone.
CHARACTER_MATURE = "mature, adult, serious, cyberpunk, techwear"
CHARACTER_QUALITY = QUALITY.replace("safe", "sensitive")  # suggestive allowed, explicit not
CHARACTER_NEGATIVE_EXTRA = ("nude, nipples, pussy, penis, sex, explicit, loli, shota, child, petite, flat chest, young, "
                            "teenage, aged down, chibi, kawaii, moe, cute, big eyes, deformed")
SHEET_NEGATIVE_EXTRA = ("scenery, background clutter, inconsistent outfit, different clothes, different hairstyle, "
                        "floating object, mismatched footwear, extra arms, extra legs")
POSE_CONTROLNET = "noob_openpose_pre.safetensors"
CHARACTER_SHEETS = ("turnaround", "expressions", "colorguide", "portrait")
LOCATION_SHEETS = ("establishing", "alternate", "moodkeys", "props")
MOOD_SUFFIXES = ("night, neon lights", "rain, wet street", "dawn, sunrise, soft light")
TURNAROUND_TAGS = ("character sheet, reference sheet, turnaround, multiple views, front view, from side, "
                   "from behind, full body, standing")
_SHEET_TAGS = {"turnaround": TURNAROUND_TAGS}
# One image per expression, assembled into a grid: a single render drawing 6-8 heads picks its own layout, drifts
# between panels and strands carried items in mid-air (owner audit, 2026-11-01).
EXPRESSIONS = (("Neutral", "expressionless, closed mouth"), ("Smile", "smile, closed mouth"),
               ("Angry", "angry, frown, clenched teeth"), ("Surprised", "surprised, wide-eyed, open mouth"),
               ("Sad", "sad, looking down, closed mouth"), ("Smirk", "smirk, closed mouth"))
# AI characters default to logic over feeling and are still learning emotion (owner, 2026-11-01), so their sheets
# show restraint and misfires instead of full human moods.
AI_EXPRESSIONS = (("Neutral", "expressionless, closed mouth"), ("Polite", "light smile, closed mouth, expressionless"),
                  ("Attentive", "expressionless, head tilt, closed mouth"), ("Confused", "confused, expressionless, closed mouth"),
                  ("Processing", "expressionless, looking to the side, closed mouth"), ("Almost sad", "expressionless, looking down, closed mouth"))
EXPRESSION_SIZE = (1024, 1024)
_BELOW_FRAME_WORDS = ("heels", "fishnet", "garter", "hakama", "slit", "belt", "holster", "knee", "hip", "legs",
                      "breasts", "waist", "tall", "slender", "toned", "lean", "wiry", "muscular", "abs", "shoulders",
                      "gaunt", "cleavage", "neckline", "midriff", "backless", "gloves", "rings", "bracelet", "sleeve")
_EXPRESSION_WORDS = ("smile", "smirk", "grin", "scowl", "expression", "stern", "serene", "calm")
_EXPRESSION_NEGATIVE = ("multiple views, character sheet, expression chart, turnaround, split screen, full body, sitting, squatting, knee up, bare legs, thighs, "
                        "child face, baby face, round face, youthful face, cowboy shot, breast focus, cleavage, hand up, hands, hand on own face, hand on own chin, fingers, "
                        "holding, cigarette, smoking, floating object, extra hands, sharp teeth, vampire, monster, "
                        "pink skin, red skin, blue skin, purple skin, colored skin, monochrome, red theme, pink theme, neon lights, backlighting")
# Neon light tints faces and pulls older men towards realism; these keep portraits in the same drawn style.
_PORTRAIT_GUARD = ("realistic, photorealistic, photo (medium), 3d, semi-realistic, painterly, oil painting, skin texture, pores, "
                   "airbrushed, (blue skin:1.3), (colored skin:1.3), (grey skin:1.3), (shadow over face:1.2)")
_PROPS_TAGS = "still life, no humans, object focus, multiple views, white background"
# Wardrobe-state sheets (character bible v2): neutral light so the outfit's true colours read, no scene neon.
NEUTRAL_LIGHT = "plain grey background, soft even studio light, neutral colors"
NEUTRAL_NEGATIVE = "neon, blue light, cyan tint, colored light, rim light"
_NEUTRAL_STYLE = "anime screenshot, anime coloring, cel shading, thick outlines"
_PRESENTATION = {"feminine": "1girl", "masculine": "1boy", "androgynous": "1other"}


def subject_for(d: Design) -> str:
    if d.kind == "location":
        return "scenery, no humans"
    if "android" in d.tags:
        return "1other"
    return _PRESENTATION.get(d.presentation, "1other")


def _join(*parts: str) -> str:
    return ", ".join(p for p in parts if p)


def _character_negative(d: Design, mature: bool = True) -> str:
    return _join(NEGATIVE.replace(", text,", ","), SHEET_NEGATIVE_EXTRA, CHARACTER_NEGATIVE_EXTRA if mature else "", d.negative)


def _styled_negative(d: Design, guard: str, scene: bool = False) -> str:
    """The character negative without the tags this sheet's own look asks for, plus the guard that holds that look."""
    neg = _character_negative(d)
    for allowed in ("flat color, ", "simple background, ", *(("scenery, background clutter, ",) if scene else ())):
        neg = neg.replace(allowed, "")
    return _join(neg, guard)


def _unless_in(neg: str, pos: str) -> str:
    """Under a wardrobe state the bible is the truth: drop negative tags the positive itself asks for."""
    have = {t.strip().lower() for t in pos.split(",")}
    return ", ".join(t for t in (x.strip() for x in neg.split(",")) if t and t.lower() not in have)


def _location_negative(d: Design) -> str:
    return _join(NEGATIVE, d.negative)


def candidate_prompt(d: Design) -> tuple[str, str]:
    if d.kind == "character":
        return sheet_prompt(d, "turnaround")
    return sheet_prompt(d, "establishing")


def _state_tags(d: Design, state: str) -> str:
    """A wardrobe state's outfit tags. The rule: with a state, `d.tags` and `required` (both mix in outfit items) are
    dropped whole; the look is `appearance` + the state's tags + `identity`."""
    if state not in d.wardrobe:
        raise ValueError(f"{d.name}: no wardrobe state {state!r} (has: {', '.join(d.wardrobe) or 'none'})")
    return d.wardrobe[state].tags


_COLOURS = {"red", "black", "white", "blonde", "blond", "brown", "blue", "green", "pink", "purple", "silver", "grey", "gray",
            "orange", "yellow", "aqua", "teal", "cyan", "golden", "gold", "violet", "crimson", "auburn", "lavender", "magenta", "turquoise"}
# Under a state, a covered outfit must stay covered: the model's mature tags drift to cleavage and open jackets.
_COVERED = ("cleavage:1.4", "open jacket:1.3", "unbuttoned:1.3", "open shirt:1.3", "midriff:1.3", "navel:1.2", "bare thighs:1.2", "bare back:1.3", "backless:1.3", "bare shoulders:1.2", "off shoulder:1.3", "plunging neckline:1.4", "sideboob:1.4", "cleavage cutout:1.4", "keyhole:1.3")


def _lock(tag: str) -> str:
    """Hair and eye colour tags get a weight so every sheet of a state agrees on them."""
    t = tag.strip().lower()
    return weight(t, 1.25) if t.endswith(" eyes") or (t.endswith(" hair") and set(t.split()) & _COLOURS) else tag.strip()


def _appearance(d: Design) -> str:
    return ", ".join(_lock(t) for t in d.appearance.split(",") if t.strip())


def _covered_negative(d: Design, state: str | None) -> str:
    """The safety negative for a state, minus any term the state's own tags deliberately ask for."""
    if not state:
        return ""
    tags = _state_tags(d, state).lower()
    for asked, also in (("open coat", "open jacket"), ("midriff", "navel")):  # the same ask in other words
        if asked in tags:
            tags += f", {also}"
    return ", ".join(f"({t})" for t in _COVERED if t.split(":")[0] not in tags)


def _outfit(d: Design, state: str | None) -> str:
    if state:
        # Per tag, so a tag the bible weights itself ("(white fur coat:1.3)") keeps its weight; one group flattened it.
        tags = (t.strip() for t in _state_tags(d, state).split(","))
        return _join(_appearance(d), ", ".join(t if t.startswith("(") else weight(t, 1.2) for t in tags if t))
    return ", ".join(t for t in (x.strip() for x in d.tags.split(",")) if t not in d.required)


def _identity(d: Design, state: str | None) -> str:
    return ", ".join(d.identity) if state else ""


def _face_identity(d: Design, state: str | None) -> str:
    """Face panels under a state lean on `appearance`; identity text carries moods and body words."""
    return "" if state else _identity(d, state)


def state_props_prompt(d: Design, state: str) -> tuple[str, str]:
    """Hands-and-props close-up for one wardrobe state, on grey."""
    if state not in d.wardrobe:
        raise ValueError(f"{d.name}: no wardrobe state {state!r}")
    # Objects only: "hands" in the prompt gave lone hands, and still-life tags drifted photo-real (2026-11-10 v2 batch).
    # Where it's worn ("katana at hip", "goggles on forehead") drew a whole figure; the sheet wants the object alone.
    props = [re.sub(r"\s+(?:at|on|in|around|over)\s+(?:the\s+)?(?:hip|forehead|head|hand|neck|waist|back|belt)s?$", "", p) for p in d.wardrobe[state].props]
    items = f"({', '.join(props)}:1.3)" if props else f"(clothes laid out, {_state_tags(d, state)}:1.2)"
    pos = _join(CHARACTER_QUALITY, _NEUTRAL_STYLE, "flat color, lineart, no humans, still life, object focus, item sheet, "
                "multiple views, grey background, soft even studio light, neutral colors", items)
    neg = _join(NEUTRAL_NEGATIVE, "white background, 1girl, 1boy, person, face, hand, hands, fingers, legs, feet, mannequin, armor, bodysuit, "
                "(photorealistic, realistic, photo, 3d render:1.3)")
    return pos, _join(_unless_in(_styled_negative(d, neg), pos), _covered_negative(d, state))


def sheet_prompt(d: Design, sheet: str, mood: str | None = None, state: str | None = None) -> tuple[str, str]:
    if state and d.kind != "character":
        raise ValueError("wardrobe states are for characters")
    if d.kind == "character":
        if sheet not in CHARACTER_SHEETS:
            raise ValueError(f"{sheet!r} is not a character sheet")
        if sheet == "colorguide":
            raise ValueError("the colour guide is built from the turnaround, see colour_guide")
        if sheet == "portrait":
            return portrait_prompt(d, state)
        style, mature = (CHARACTER_SHEET_STYLE.removesuffix(", cyberpunk"), CHARACTER_MATURE.removesuffix(", cyberpunk, techwear")) if state \
            else (CHARACTER_SHEET_STYLE, CHARACTER_MATURE)
        pos = _join(CHARACTER_QUALITY, style, mature, _SHEET_TAGS[sheet], subject_for(d), "" if state else ", ".join(d.required),
                    _outfit(d, state), _identity(d, state))
        neg = _styled_negative(d, _SHEET_GUARD)
        return pos, _join(_unless_in(neg, pos), _covered_negative(d, state)) if state else neg
    if sheet not in LOCATION_SHEETS:
        raise ValueError(f"{sheet!r} is not a location sheet")
    if sheet == "props":
        return _join(QUALITY, SHEET_STYLE, _PROPS_TAGS, ", ".join(d.props)), _character_negative(d, mature=False)
    content = d.alt_tags if sheet == "alternate" else d.tags
    style = STYLE
    if sheet == "moodkeys":
        # STYLE's standalone "night" tag would override the mood suffix (dawn, rain...); the mood supplies its own time of day
        style = ", ".join(t for t in STYLE.split(", ") if t != "night")
    # The owner's medium dark look for places (2026-11-03); mood strips keep their own time of day, so only "dim" stays out.
    look = _LOCATION_MOOD.replace("dim lighting, ", "") if sheet == "moodkeys" else _LOCATION_MOOD
    pos = _join(QUALITY, style, subject_for(d), content, look, mood if sheet == "moodkeys" else "")
    return pos, _join(_location_negative(d), _LOCATION_NEGATIVE)


def expressions_for(d: Design) -> tuple[tuple[str, str], ...]:
    if d.expressions:
        return tuple((label, words) for _, label, words in map(parse_expression, d.expressions))
    return AI_EXPRESSIONS if "android" in d.tags else EXPRESSIONS


def _held(d: Design, state: str | None) -> set[str]:
    return {h.strip() for h in (d.wardrobe[state].props if state else d.held)}


def _face_tags(d: Design, state: str | None = None) -> list[str]:
    """The character's face and upper-body canon: no carried items, lower body or fixed mood."""
    held = _held(d, state)
    source = _join(d.appearance, _state_tags(d, state)) if state else d.tags
    skip = set() if state else set(d.required)
    kept = [t for t in dict.fromkeys(x.strip() for x in source.split(",")) if t and t not in held and t not in skip
            and not _below_chest(t) and not any(w in t for w in (*_BELOW_FRAME_WORDS, *_EXPRESSION_WORDS))]
    return [_lock(t) for t in kept] if state else kept


def portrait_prompt(d: Design, state: str | None = None) -> tuple[str, str]:
    """The avatar is the neutral expression panel at full quality, so avatar and expressions share one face and look."""
    return expression_prompts(d, state)[0][1:]


KEPT_LOOK = "dark background, night, cinematic lighting, upper body"
# the build words an upper-body frame shows; the grey face close-ups still drop them (Asuka's bust, owner 2026-12-08)
_CHEST_UP_WORDS = ("breasts", "flat chest", "shoulders", "muscular", "toned", "slender", "skinny", "slim", "lean", "athletic")


def kept_portrait_prompt(d: Design, state: str) -> tuple[str, str]:
    """The portrait in the kept library stills' look (owner 2026-12-01): the medium-dark scene words in place of the grey
    studio light. Paired with kept_style_workflow, which takes the look from the character's own kept still."""
    _, pos, neg = expression_prompts(d, state)[0]
    # the dark look washes out required marks (Rin's black lips and pink tips, 2026-12-01): weight them up
    build = [t.strip() for t in d.appearance.split(",") if any(w in t for w in _CHEST_UP_WORDS) and t.strip() not in pos]
    pos = _join(pos.replace(NEUTRAL_LIGHT, _join(SCENE_MOOD, KEPT_LOOK)), *build, *(f"({t}:1.3)" for t in d.required
                                                                                if t in d.appearance))  # body marks, not outfit
    return pos, _join(neg.replace(NEUTRAL_NEGATIVE, ""), _SCENE_NEGATIVE, "grey background, simple background, white background, text, letters, name tag, chest text")


def kept_style_workflow(wf: dict, reference: str, weight: float = 0.55) -> dict:
    """Adds the kept still as an IPAdapter style reference (style only: the content stays the prompt's) to both passes."""
    wf["60"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "noobIPAMARK1_mark1.safetensors"}}
    wf["61"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip-vision_vit-g.safetensors"}}
    wf["62"] = {"class_type": "LoadImage", "inputs": {"image": reference}}
    wf["63"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": wf["3"]["inputs"]["model"], "ipadapter": ["60", 0],
                "image": ["62", 0], "clip_vision": ["61", 0], "weight": weight, "weight_type": "style transfer",
                "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}}
    wf["3"]["inputs"]["model"] = ["63", 0]
    if "34" in wf:
        wf["34"]["inputs"]["model"] = ["63", 0]
    return wf


HEAD_ANGLES = (("Front", "front view, looking at viewer"), ("Three-quarter", "three-quarter view, looking to the side"),
               ("Profile", "from side, profile, looking to the side"), ("From below", "from below, looking down at viewer"),
               ("From above", "from above, looking up at viewer"))
BODY_VIEWS = (("Three-quarter front", "three-quarter view, looking at viewer"), ("Three-quarter back", "from behind, three-quarter view, looking back"))


def head_angle_prompts(d: Design, state: str) -> list[tuple[str, str, str]]:
    """Single heads at five angles on grey (2026-12-01 research: the angle coverage a face model needs; one head per
    image, since grids blend identity across panels)."""
    _, pos, neg = expression_prompts(d, state)[0]
    base = pos.replace("close-up, face focus, looking at viewer", "portrait, head and shoulders")
    return [(label, _join(base, angle), _join(neg, "multiple views")) for label, angle in HEAD_ANGLES]


def body_view_prompts(d: Design, state: str) -> list[tuple[str, str, str]]:
    """The two standard turnaround angles the three-figure sheet lacks, one figure per image."""
    pos, neg = sheet_prompt(d, "turnaround", state=state)
    pos = pos.replace(_SHEET_TAGS["turnaround"], "full body, standing, solo")
    # single figures lose the sheet's grey and drift semi-real (Rin, 2026-12-01): ask for the studio grey outright
    pos = _join(pos, NEUTRAL_LIGHT, "(grey background:1.3), simple background")
    neg = _join(neg, NEUTRAL_NEGATIVE, "multiple views, character sheet, turnaround, black background, dark background, logo, brand logo, "
                "realistic, semi-realistic, 3d")
    return [(label, _join(pos, view), neg) for label, view in BODY_VIEWS]


def expression_prompts(d: Design, state: str | None = None) -> list[tuple[str, str, str]]:
    """(label, positive, negative) per panel, in the scene look like the portrait (owner pick, 2026-11-01): the
    character's face and upper-body canon only. Tags for carried items,
    the lower body and a fixed mood are left out, so each panel can only show the face and the mood it's asking for."""
    held = _held(d, state)
    tags = [t.strip() for t in d.tags.split(",")]
    face = _face_tags(d, state)
    fang = any(w in tags for w in ("fang", "fangs"))
    negative = _join(_styled_negative(d, _PORTRAIT_GUARD, scene=True), _EXPRESSION_NEGATIVE, "" if fang else "fang, fangs", ", ".join(held),
                     ", ".join(d.expression_never))
    if state:  # neutral light replaces the scene's neon look
        negative = _join(negative, NEUTRAL_NEGATIVE)
    style = _join(_NEUTRAL_STYLE, NEUTRAL_LIGHT) if state else STYLE
    out = []
    for label, mood in expressions_for(d):
        pos = _join(CHARACTER_QUALITY, style, "mature, adult, solo, portrait, close-up, face focus, looking at viewer",
                    subject_for(d), mood, "" if state else ", ".join(d.required), ", ".join(face), _face_identity(d, state))
        out.append((label, pos, _join(_unless_in(negative, pos), _covered_negative(d, state)) if state else negative))
    return out


def _base(positive: str, negative: str, seed: int, *, checkpoint: str = CHECKPOINT, lora: str | None = LORA,
          lora_strength: float = 0.6, steps: int = 28, cfg: float = 4.5, sampler: str = "euler",
          scheduler: str = "normal", vpred: bool = True, clip_skip: int = -2) -> dict:
    wf = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}}}
    model, clip = ["4", 0], ["4", 1]
    if lora and lora != "none":
        wf["20"] = {"class_type": "LoraLoader", "inputs": {"model": model, "clip": clip, "lora_name": lora,
                    "strength_model": lora_strength, "strength_clip": lora_strength}}
        model, clip = ["20", 0], ["20", 1]
    if vpred:
        wf["21"] = {"class_type": "ModelSamplingDiscrete", "inputs": {"model": model, "sampling": "v_prediction", "zsnr": True}}
        wf["22"] = {"class_type": "RescaleCFG", "inputs": {"model": ["21", 0], "multiplier": 0.6}}
        model = ["22", 0]
    wf["10"] = {"class_type": "CLIPSetLastLayer", "inputs": {"clip": clip, "stop_at_clip_layer": clip_skip}}
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": positive, "clip": ["10", 0]}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["10", 0]}}
    wf["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": BASE_SIZE[0], "height": BASE_SIZE[1], "batch_size": 1}}
    wf["3"] = {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": cfg, "sampler_name": sampler,
          "scheduler": scheduler, "denoise": 1.0, "model": model, "positive": ["6", 0],
          "negative": ["7", 0], "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["3", 0], "vae": ["4", 2], "tile_size": 512,
          "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}}
    return wf


def candidate_workflow(positive: str, negative: str, seed: int, **options) -> dict:
    wf = _base(positive, negative, seed, **options)
    wf["9"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "nightwire_design", "images": ["8", 0]}}
    return wf


def sheet_workflow(positive: str, negative: str, seed: int, high_res: bool = True, size: tuple[int, int] | None = None,
                   pose: str | None = None, **options) -> dict:
    """`pose` is an uploaded skeleton image that fixes the layout during the first pass; the refine pass stays free."""
    if not high_res:
        return candidate_workflow(positive, negative, seed, **options)
    wf = _base(positive, negative, seed, **options)
    if size:
        wf["5"]["inputs"].update(width=size[0], height=size[1])
    tiled = {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}
    wf["30"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}}
    wf["31"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["8", 0]}}
    wf["32"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["31", 0], "upscale_method": "lanczos", "scale_by": 0.75}}
    wf["33"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["32", 0], "vae": ["4", 2], **tiled}}
    wf["34"] = {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 20,
                "cfg": options.get("cfg", 4.5), "sampler_name": options.get("sampler", "euler"),
                "scheduler": options.get("scheduler", "normal"), "denoise": 0.35,
                "model": wf["3"]["inputs"]["model"], "positive": ["6", 0],
                "negative": ["7", 0], "latent_image": ["33", 0]}}
    wf["35"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["34", 0], "vae": ["4", 2], **tiled}}
    wf["40"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["35", 0]}}
    wf["9"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "nightwire_design", "images": ["40", 0]}}
    if pose:
        wf["50"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": POSE_CONTROLNET}}
        wf["51"] = {"class_type": "LoadImage", "inputs": {"image": pose}}
        wf["52"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["6", 0], "negative": ["7", 0], "control_net": ["50", 0],
                    "image": ["51", 0], "strength": 0.7, "start_percent": 0.0, "end_percent": 0.7}}
        wf["3"]["inputs"].update(positive=["52", 0], negative=["52", 1])
    return wf


# The owner's approved "medium dark" scene look (2026-11-03): a solo character painted into the place in one pass.
SCENE_SIZE = (1216, 848)
SCENE_MOOD = "dim lighting, muted colors, soft rim light, subtle neon glow, serious atmosphere, detailed clothes"
_SCENE_NEGATIVE = ("science fiction, machinery, control room, computer, monitor, cable, oversaturated, vivid colors, "
                   "pink theme, purple theme, blue theme, blue skin, purple skin, english text, latin letters")
_LOCATION_MOOD = "dim lighting, muted colors, soft rim light, subtle neon glow, serious atmosphere"
_LOCATION_NEGATIVE = ("oversaturated, vivid colors, pink theme, purple theme, blue theme, english text, latin letters, "
                      "1girl, 1boy, people, person, silhouette, crowd, realistic, photorealistic, photo (medium), 3d, painterly, oil painting")
_SCENE_PX_PER_CM = 3.0
_SCENE_FEET_Y = 770
_FACE_DENOISE = 0.4
_TILED = {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}


def scene_prompt(d: Design, what: str) -> tuple[str, str]:
    who = _join(", ".join(d.required), ", ".join(t for t in (x.strip() for x in d.tags.split(",")) if t and t not in d.required))
    pos = _join(CHARACTER_QUALITY, STYLE.replace(", cyberpunk", ""), "mature, adult, solo", subject_for(d), who, what, SCENE_MOOD)
    return pos, _join(_styled_negative(d, _PORTRAIT_GUARD, scene=True), _SCENE_NEGATIVE)


def scene_workflow(positive: str, negative: str, seed: int, pose: str, reference: str) -> dict:
    """Skeleton for pose and height, the turnaround as outfit reference early on so the scene's light still lands, then a refine."""
    wf = sheet_workflow(positive, negative, seed, size=SCENE_SIZE, pose=pose, cfg=3.5)
    wf["60"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "noobIPAMARK1_mark1.safetensors"}}
    wf["61"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip-vision_vit-g.safetensors"}}
    wf["62"] = {"class_type": "LoadImage", "inputs": {"image": reference}}
    wf["63"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": wf["3"]["inputs"]["model"], "ipadapter": ["60", 0], "image": ["62", 0],
                "clip_vision": ["61", 0], "weight": 0.8, "weight_type": "linear", "combine_embeds": "concat", "start_at": 0.2,
                "end_at": 0.5, "embeds_scaling": "V only"}}
    wf["3"]["inputs"]["model"] = ["63", 0]
    wf["34"]["inputs"]["model"] = ["63", 0]
    wf["9"]["inputs"]["images"] = ["35", 0]  # the final upscale waits until after the face pass
    del wf["40"]
    return wf


def natural_scene_workflow(positive: str, negative: str, seed: int, reference: str, place: str | None = None) -> dict:
    """A character doing something: no skeleton, so the pose follows the action. Started from the empty location when there
    is one, so the figure takes the room's light. The reference comes in late for the same reason."""
    wf = scene_workflow(positive, negative, seed, None, reference)
    wf["63"]["inputs"].update(weight=0.7, start_at=0.35, end_at=0.75)
    if place:
        del wf["5"]
        wf["70"] = {"class_type": "LoadImage", "inputs": {"image": place}}
        wf["71"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["70", 0], "vae": ["4", 2], **_TILED}}
        wf["3"]["inputs"].update(latent_image=["71", 0], denoise=0.8)
    return wf


def face_workflow(positive: str, negative: str, seed: int, crop: str) -> dict:
    """Repaint an enlarged head crop lightly, for faces too small in a full-body shot to resolve on their own."""
    wf = candidate_workflow(positive, negative, seed, cfg=3.5)
    del wf["5"]
    wf["60"] = {"class_type": "LoadImage", "inputs": {"image": crop}}
    wf["61"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["60", 0], "vae": ["4", 2], **_TILED}}
    wf["3"]["inputs"].update(latent_image=["61", 0], denoise=_FACE_DENOISE)
    return wf


def upscale_workflow(image: str) -> dict:
    return {"30": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
            "60": {"class_type": "LoadImage", "inputs": {"image": image}},
            "31": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["60", 0]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "nightwire_scene", "images": ["31", 0]}}}


def height_pose(template: bytes, height_cm: int) -> bytes:
    """The turnaround skeleton's front figure, scaled to the character's height with the feet on one ground line."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(template)).convert("RGB")
    lit = np.asarray(im).sum(axis=2) > 30
    cols = np.where(lit.any(axis=0))[0]
    gap = np.where(np.diff(cols) > 15)[0]
    x1 = int(cols[gap[0]]) if len(gap) else int(cols[-1])
    rows = np.where(lit[:, :x1 + 1].any(axis=1))[0]
    figure = im.crop((int(cols[0]), int(rows[0]), x1 + 1, int(rows[-1]) + 1))
    h = round(height_cm * _SCENE_PX_PER_CM)
    figure = figure.resize((round(figure.width * h / figure.height), h), Image.LANCZOS)
    canvas = Image.new("RGB", SCENE_SIZE, "black")
    canvas.paste(figure, ((SCENE_SIZE[0] - figure.width) // 2, _SCENE_FEET_Y - h))
    out = io.BytesIO()
    canvas.save(out, "PNG")
    return out.getvalue()


def lift_blacks(png: bytes) -> bytes:
    """Dark clothes stay readable against dark scenes."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype("float32")
    out = io.BytesIO()
    Image.fromarray((10 + a * 0.96).astype("uint8")).save(out, "PNG")
    return out.getvalue()


def front_figure(turnaround: bytes, grey: int = 128):
    """The turnaround's leftmost figure, cut at the first empty column and trimmed to the head and soles."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(turnaround)).convert("RGB")
    fg = np.abs(np.asarray(im).astype(int) - grey).sum(axis=2) > 24
    cols = fg.any(axis=0)
    start = int(np.argmax(cols))
    gaps = np.where(~cols[start:])[0]
    gaps = gaps[gaps > im.width * .05]
    end = min(start + int(gaps[0]) if len(gaps) else im.width, start + int(im.width * .45))
    rows = np.where(fg[:, start:end].any(axis=1))[0]
    return im.crop((start, int(rows[0]), end, int(rows[-1]) + 1))


def height_lineup(entries: list[tuple[str, int, bytes]], px_per_cm: int = 4, grey: int = 128) -> bytes:
    """Everyone at one scale on one ground line, tallest first, with 10 cm guides. Entries are (name, height_cm, turnaround png)."""
    from PIL import Image, ImageDraw, ImageFont
    people = sorted(entries, key=lambda e: -e[1])
    figures = []
    for name, cm, png in people:
        f = front_figure(png, grey)
        h = cm * px_per_cm
        figures.append((name, cm, f.resize((max(1, f.width * h // f.height), h), Image.LANCZOS)))
    pad, left, top = 20, 90, 30
    ground = top + people[0][1] * px_per_cm
    width = left + sum(f.width + pad for _, _, f in figures)
    sheet = Image.new("RGB", (width, ground + 90), (grey, grey, grey))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=22)
    for cm in range(100, people[0][1] + 1, 10):
        y = ground - cm * px_per_cm
        d.line((left - 10, y, width, y), fill=(105, 105, 105))
        d.text((8, y - 13), f"{cm} cm", fill=(235, 235, 235), font=font)
    x = left
    for name, cm, f in figures:
        sheet.paste(f, (x, ground - f.height))
        d.text((x, ground + 10), name, fill=(255, 255, 255), font=font)
        d.text((x, ground + 40), f"{cm} cm", fill=(235, 235, 235), font=font)
        x += f.width + pad
    out = io.BytesIO()
    sheet.save(out, "PNG")
    return out.getvalue()


def expression_grid(panels: list[tuple[str, bytes]], columns: int = 3) -> bytes:
    from PIL import Image, ImageDraw
    frames = [(label, Image.open(io.BytesIO(b)).convert("RGB")) for label, b in panels]
    w, h = frames[0][1].size
    rows = -(-len(frames) // columns)
    sheet = Image.new("RGB", (w * columns, h * rows), "#17151c")
    draw = ImageDraw.Draw(sheet)
    for i, (label, frame) in enumerate(frames):
        x, y = (i % columns) * w, (i // columns) * h
        sheet.paste(frame, (x, y))
        draw.text((x + 16, y + 12), label, fill="#ffffff", stroke_width=3, stroke_fill="#000000", font_size=max(18, h // 24))
    out = io.BytesIO()
    sheet.save(out, "PNG")
    return out.getvalue()


_MIN_FIGURE_SHARE = 0.01


def flatten_background(png: bytes, grey: int = 128) -> bytes:
    """Puts the figures on one flat grey, so a whole cast's body sheets match; prompts alone land anywhere from near-white
    to near-black. A segmentation model, because colour fills ate dark dresses that matched a dark backdrop (pilot,
    2026-11-02). Generated swatches go with the backdrop: the record's palette comes from extract_palette."""
    import numpy as np
    from imgutils.segment import segment_rgba_with_isnetis
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    def firmed(source):  # the model is unsure on dark cloth: firm up its soft edges
        return np.clip((segment_rgba_with_isnetis(source)[0] - 0.25) / 0.5, 0, 1)
    alpha = firmed(im)
    if alpha.mean() < _MIN_FIGURE_SHARE:  # a dark figure on near-black can vanish whole (Wataru Ono, 2026-11-04)
        alpha = firmed(im.point(lambda v: int(255 * (v / 255) ** 0.5)))
    if alpha.mean() < _MIN_FIGURE_SHARE:
        raise ValueError("no figure found to keep; refusing to write a blank sheet")
    im.paste((grey, grey, grey), mask=Image.fromarray(((1 - alpha) * 255).astype("uint8")))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def figure_spans(pose: bytes) -> list[tuple[float, float]]:
    """The x ranges (0..1 of the width) of the turnaround skeleton's figures."""
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(io.BytesIO(pose)).convert("L"))
    cols = np.where(a.max(0) > 30)[0]
    if not len(cols):
        return []
    breaks = np.where(np.diff(cols) > a.shape[1] // 50)[0]
    starts, ends = [cols[0], *cols[breaks + 1]], [*cols[breaks], cols[-1]]
    return [(s / a.shape[1], e / a.shape[1]) for s, e in zip(starts, ends)]


def keep_skeleton_figures(png: bytes, spans: list[tuple[float, float]], grey: int = 128, pad: float = 0.02) -> bytes:
    """Paints out anything on a flattened turnaround that touches none of the skeleton's figure columns: face insets,
    swatches, loose props and text the model adds beside the three views (v2 batch, 2026-11-10)."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    im = np.array(Image.open(io.BytesIO(png)).convert("RGB"))
    w = im.shape[1]
    mask = np.abs(im.astype(int) - grey).max(2) > 8
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    for i, sl in enumerate(ndimage.find_objects(labels), 1):
        x0, x1 = sl[1].start / w, sl[1].stop / w
        mid = (x0 + x1) / 2  # centre, not overlap: insets hug the last figure's edge
        # ...or it stands on a skeleton: two figures joined by a cast shadow are one shape whose centre falls between them
        # (Tomo's long coat, 2026-12-04: the front and side views were painted out)
        if not any(s - pad <= mid <= e + pad or x0 <= (s + e) / 2 <= x1 for s, e in spans):
            im[sl][labels[sl] == i] = grey
    out = io.BytesIO()
    Image.fromarray(im).save(out, "PNG")
    return out.getvalue()


# The turnaround is drawn AROUND the kept front body view (owner 2026-12-04, after rejecting turnarounds that "do not match
# their other sheets"): the kept figure is pasted into the first figure's place and only the side and back are drawn,
# so the model copies hair, face, build and outfit from a figure it can see. A picture reference alone carried colours
# only. The shared skeleton is broad with big heads; narrowed and with smaller heads it gave the kept figures' build on
# every character tried (a pose detector found no figure on three of five kept views, so the factors are fixed).
TURNAROUND_SLIM, TURNAROUND_HEAD = 0.8, 0.85
AROUND_VIEW_NEGATIVE = "logo, emblem, patch, clothes writing"


def _pose_rows(pose: bytes) -> tuple[int, int, int]:
    """(first lit row, shoulder row, last lit row) of the turnaround skeleton; the shoulders are the first row wider than a head."""
    import numpy as np
    from PIL import Image
    lit = np.array(Image.open(io.BytesIO(pose)).convert("RGB")).max(2) > 30
    rows = np.where(lit.any(1))[0]
    s, e = figure_spans(pose)[0]
    front = lit[:, max(0, int(s * lit.shape[1]) - 4):int(e * lit.shape[1]) + 5]
    def extent(row):
        xs = np.where(row)[0]
        return xs[-1] - xs[0] if len(xs) else 0
    shoulder = next(y for y in range(lit.shape[0]) if extent(front[y]) > front.shape[1] * 0.35) - 3
    return int(rows[0]), int(shoulder), int(rows[-1])


def around_view_pose(pose: bytes, slim: float = TURNAROUND_SLIM, head: float = TURNAROUND_HEAD, blank_back_head: bool = False) -> bytes:
    """The shared skeleton with every figure narrower below the shoulders and smaller above them. `blank_back_head`
    removes the back figure's face points: beside a pasted front figure they make the model draw a second front view
    (the feminine skeleton has them; Tomo, 2026-12-04)."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(pose)).convert("RGB")
    w, h = im.size
    lit = np.array(im).max(2) > 30
    top, shoulder, _ = _pose_rows(pose)
    spans = figure_spans(pose)
    out = Image.new("RGB", im.size, (0, 0, 0))
    for n, (s, e) in enumerate(spans):
        x0, x1 = max(0, int(s * w) - 6), min(w, int(e * w) + 7)
        body = im.crop((x0, shoulder, x1, h))
        narrow = body.resize((max(1, round(body.width * slim)), body.height), Image.LANCZOS)
        out.paste(narrow, (x0 + (body.width - narrow.width) // 2, shoulder))
        part = im.crop((x0, 0, x1, shoulder))
        neck = np.where(lit[shoulder - 6:shoulder, x0:x1].any(0))[0]
        nx = int(neck.mean()) if len(neck) else part.width // 2  # the head shrinks toward the neck
        small = part.resize((max(1, round(part.width * head)), max(1, round(part.height * head))), Image.LANCZOS)
        out.paste(small, (x0 + nx - round(nx * head), shoulder - small.height))
        if blank_back_head and n == len(spans) - 1:
            out.paste((0, 0, 0), (x0, 0, x1, shoulder - round((shoulder - top) * head * 0.45)))  # the neck stays
    b = io.BytesIO()
    out.save(b, "PNG")
    return b.getvalue()


def around_view_canvas(figure: bytes, pose: bytes, grey: int = 128) -> tuple[bytes, bytes]:
    """(canvas, mask) for the masked draw. `figure` is the kept front body view on the flat grey (flatten_background),
    `pose` the skeleton the draw will use. The figure is scaled to the skeleton's height and put in the first figure's
    place; the mask is white where the side and back are to be drawn."""
    import numpy as np
    from PIL import Image, ImageFilter
    w, h = BASE_SIZE
    top, _, bottom = _pose_rows(pose)
    spans = figure_spans(pose)
    fig = Image.open(io.BytesIO(figure)).convert("RGB")
    on = np.abs(np.array(fig).astype(int) - grey).max(2) > 8
    ys, xs = np.where(on.any(1))[0], np.where(on.any(0))[0]
    fig = fig.crop((xs[0], ys[0], xs[-1] + 1, ys[-1] + 1))
    tall = (bottom - top) * 1.13  # a drawn figure runs from the hair above the skeleton's eyes to the soles below its ankles
    fig = fig.resize((max(1, round(fig.width * tall / fig.height)), round(tall)), Image.LANCZOS)
    cx = round((spans[0][0] + spans[0][1]) / 2 * w)
    y = min(h - fig.height - 4, max(2, round(bottom + (bottom - top) * 0.045 - fig.height)))
    canvas = Image.new("RGB", (w, h), (grey, grey, grey))
    canvas.paste(fig, (cx - fig.width // 2, y))
    edge = round((spans[0][1] + spans[1][0]) / 2 * w)
    if cx + fig.width // 2 + 20 > edge:  # a wide coat or hair: draw from just past it, but never into the side figure
        edge = min(cx + fig.width // 2 + 20, int(spans[1][0] * w) - 4)
    mask = Image.new("L", (w, h), 0)
    mask.paste(255, (edge, 0, w, h))
    soft = np.array(mask.filter(ImageFilter.GaussianBlur(6)))
    soft[:, :cx + fig.width // 2 + 1][soft[:, :cx + fig.width // 2 + 1] < 255] = 0  # the soft edge never reaches the kept figure
    soft[:, int(spans[1][0] * w) - 2:] = 255
    out = []
    for im in (canvas, Image.fromarray(soft).convert("RGB")):
        b = io.BytesIO()
        im.save(b, "PNG")
        out.append(b.getvalue())
    return out[0], out[1]


def around_view_workflow(wf: dict, canvas: str, mask: str) -> dict:
    """A sheet_workflow whose first pass starts from the uploaded canvas and draws only under the uploaded mask."""
    wf["70"] = {"class_type": "LoadImage", "inputs": {"image": canvas}}
    wf["71"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["70", 0], "vae": ["4", 2]}}
    wf["72"] = {"class_type": "LoadImageMask", "inputs": {"image": mask, "channel": "red"}}
    wf["73"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["71", 0], "mask": ["72", 0]}}
    wf["3"]["inputs"]["latent_image"] = ["73", 0]
    return wf


# An edit model redraws a kept picture instead of drawing from words (owner 2026-12-05, after the consistency research
# docs/superpowers/research/2026-12-04-character-consistency.md): Qwen-Image-Edit-2511 with the 4-step Lightning LoRA,
# plus the Multiple-Angles LoRA when the camera moves. It keeps what the same-canvas draw loses from behind (a mechanical
# arm on one side, long hair, a long coat, an unusual pose) and holds one face across a whole expression sheet.
EDIT_UNET = "qwen-image-edit-2511-Q4_K_M.gguf"
EDIT_LIGHTNING = "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"
EDIT_ANGLES = "qwen-image-edit-2511-multiple-angles-lora.safetensors"
ANGLE_VIEWS = (("side", "right side view"), ("back", "back view"))  # front and quarter prompts barely turn the figure
_EXPRESSION_EDITS = {
    "Neutral": "calm and expressionless: eyebrows relaxed, mouth closed",
    "Smile": "a warm smile with the mouth closed", "Angry": "a fierce scowl: eyebrows drawn down and together, teeth clenched",
    "Surprised": "surprised: eyebrows raised high, mouth open", "Sad": "downcast: inner ends of the eyebrows raised, mouth closed with the corners turned down",
    "Smirk": "a smirk: one corner of the mouth raised, mouth closed", "Polite": "a faint polite smile with the mouth closed",
    "Attentive": "blank and attentive, head tilted slightly, mouth closed", "Confused": "mildly puzzled: one eyebrow raised, mouth closed",
    "Processing": "blank, the eyes look to one side, mouth closed", "Almost sad": "blank, eyes looking down, mouth closed"}


def edit_workflow(image: str, prompt: str, seed: int, angles: float = 0.0) -> dict:
    """One edit of the uploaded picture. `angles` is the Multiple-Angles LoRA's strength (0.9 for a new camera angle)."""
    wf = {"1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": EDIT_UNET}},
          "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": EDIT_LIGHTNING, "strength_model": 1.0}},
          "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["2", 0], "shift": 3.1}},
          "5": {"class_type": "CFGNorm", "inputs": {"model": ["4", 0], "strength": 1.0}},
          "6": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image"}},
          "7": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
          "8": {"class_type": "LoadImage", "inputs": {"image": image}},
          "9": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["8", 0]}},
          "10": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["6", 0], "prompt": prompt, "vae": ["7", 0], "image1": ["9", 0]}},
          "11": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["6", 0], "prompt": "", "vae": ["7", 0], "image1": ["9", 0]}},
          "12": {"class_type": "VAEEncode", "inputs": {"pixels": ["9", 0], "vae": ["7", 0]}},
          "13": {"class_type": "KSampler", "inputs": {"model": ["5", 0], "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler",
                 "scheduler": "simple", "positive": ["10", 0], "negative": ["11", 0], "latent_image": ["12", 0], "denoise": 1.0}},
          "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["7", 0]}},
          "15": {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": "nightwire_edit"}}}
    if angles:
        wf["3"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": EDIT_ANGLES, "strength_model": angles}}
        wf["4"]["inputs"]["model"] = ["3", 0]
    return wf


# One-canvas turnaround (spec 2026-12-22-studio-departments): every view drawn in one picture, so the model keeps one
# character across them. Recipe from the add-on's own example sheets (tarn59/character_turnaround_sheet_qwen_edit_2511,
# Apache-2.0; workflow read from ComfyUI_00166_.png 2026-12-22): a ~600x1080 figure in, an empty 2608x1088 canvas, the bare
# trigger, 4 Lightning steps; widen the result to 3300 after (2511 draws the figures ~20% too narrow).
EDIT_TURNAROUND = "character-turnaround-sheet-qwen-edit-2511.safetensors"
CANVAS = (2608, 1088)
CANVAS_STRETCH = 3300


def canvas_workflow(image: str, seed: int, prompt: str = "Character turnaround sheet") -> dict:
    wf = edit_workflow(image, prompt, seed)
    wf["3"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": EDIT_TURNAROUND, "strength_model": 1.0}}
    wf["2"]["inputs"]["model"] = ["3", 0]
    wf["13"]["inputs"]["model"] = ["2", 0]  # no shift or CFG norm: the example runs the plain chain
    for k in ("4", "5", "9", "12"):
        del wf[k]
    for k in ("10", "11"):
        wf[k]["inputs"]["image1"] = ["8", 0]
    wf["12"] = {"class_type": "EmptySD3LatentImage", "inputs": {"width": CANVAS[0], "height": CANVAS[1], "batch_size": 1}}
    wf["13"]["inputs"]["latent_image"] = ["12", 0]
    return wf


# Head angles as edits of the kept front head (owner 2026-12-05; test on four): name, the add-on's view words, its strength.
# Looking up or down comes back as a copy of the front at 0.9, so those two run stronger. Plain words on top ("the camera
# looks up at the face from below") overshoot: a bird's-eye view, Old Hara's mask moved over his mouth.
HEAD_ANGLE_EDITS = (("three-quarter", "front-right quarter view eye-level shot", 0.9), ("profile", "right side view eye-level shot", 0.9),
                    ("from-below", "front view low-angle shot", 1.0), ("from-above", "front view high-angle shot", 1.2))


def head_angle_edit_prompt(view: str) -> str:
    if "low-angle" in view:  # the exact trigger alone, at the add-on's documented strength: the sentence below held these heads still (test 2026-12-06)
        return f"<sks> {view} close-up"
    return f"<sks> {view} close-up. Same character, same face, hair and colours, head and shoulders, plain grey background."


def nearly_same(a: bytes, b: bytes, limit: float = 33.0) -> bool:
    """An edited head that came back as a copy of the front: mean grey difference at 256 px under `limit`. Copies measured
    16 to 32 and real turns 35 to 85 on the first six outfits (2026-12-05), so a faint turn can read as a copy."""
    from PIL import Image, ImageChops, ImageStat
    small = [Image.open(io.BytesIO(x)).convert("L").resize((256, 256)) for x in (a, b)]
    return ImageStat.Stat(ImageChops.difference(*small)).mean[0] < limit


def corner_grey(png: bytes) -> int:
    """The ground's grey, read as the median of the two top corners (24 px at 256): the colour a from-below head is
    flattened onto, so a faint ceiling that passed plain_ground is painted out in the ground's own tone."""
    import numpy as np
    from PIL import Image
    g = np.asarray(Image.open(io.BytesIO(png)).convert("L").resize((256, 256)))
    return int(np.median(np.concatenate([g[:24, :24].ravel(), g[:24, -24:].ravel()])))


def plain_ground(png: bytes) -> bool:
    """False when an edited head came back with a place behind it (sky, ceiling) instead of the flat ground: the bare
    low-angle prompt does that for some heads. Read off the border (top strip, upper sides) at 256 px: share of edge
    pixels and mean colourfulness. Plain grounds measured up to 3.2% and 2.6, invented ones 10 to 16% or 27 (2026-12-06)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB").resize((256, 256))).astype(float)
    g, ring = a.mean(2), np.zeros((256, 256), bool)
    ring[:140, :16] = ring[:140, -16:] = ring[:12, :] = True
    edges = (np.abs(np.diff(g, axis=0, prepend=g[:1])) + np.abs(np.diff(g, axis=1, prepend=g[:, :1]))) > 12
    return edges[ring].mean() < 0.06 and (a.max(2) - a.min(2))[ring].mean() < 8


def angle_prompt(view: str) -> str:
    return f"<sks> {view} eye-level shot wide shot. Same character, same outfit and colours, full body standing, plain grey background."


_EDITED_FEATURES = {"lips", "lipstick", "eyebrows", "tooth", "teeth", "fang", "fangs", "eyeshadow", "eyeliner", "makeup"}


def edit_marks(required: list[str]) -> list[str]:
    """The required marks an expression edit redraws with the mouth and brows: lips, teeth, brows and make-up. Only
    these are named in the edit. Unnamed, Rin's black lips came back plain; but anything else is redrawn when named
    (pilots 2026-12-05: naming Old Hara's monocle moved it to the other eye, naming his eye colour cleared its dark
    lens to show the eye, naming Rin's sidecut added a shaved side her kept picture hides). Known limit: Shinji's grey
    mechanical eye is redrawn yellow like his other eye, and saying "two different eyes, each exactly as drawn" did not
    change that (batch 2026-12-05)."""
    return [t for t in required if _EDITED_FEATURES & set(t.split())]


def expression_edit_prompt(label: str, marks: list[str] | tuple[str, ...] = (), words: str | None = None) -> str:
    """Words the edit model reads are words it draws (pilots 2026-12-04/05): "sad", any mention of tears and lowered
    eyes brought tears and cleared Old Hara's dark lens, so Sad is described by brows and mouth alone. The same for a
    negative (batch 2026-12-05): "not angry" drew a scowl, "the head does not turn" turned it, "one-sided smirk" winked
    for five women, and "angry" turned Mama Sato's brown eyes red. Every added word costs somewhere: "both eyes open" in
    Smirk drew an eye inside Old Hara's dark lens, and "lip colour" in the keep list (it held Nagi's red lips) turned his
    white eyebrows black and cleared the lens, so neither is used. `marks`: see edit_marks."""
    named = f" Keep the {', '.join(marks)}." if marks else ""
    return (f"Change only the facial expression to {words or _EXPRESSION_EDITS[label]} (eyebrows, eyes, mouth). Keep the face shape, eye "
            f"shape and colour, hair, accessories, colours, line style and framing identical.{named} Add nothing: no marks, symbols or effects.")


def fit_panel(png: bytes, size: tuple[int, int] = EXPRESSION_SIZE) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").resize(size, Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


def edits(png: bytes) -> int:
    """How many image edits a picture has been through (its nw_edits PNG note; 0 for a straight render)."""
    from PIL import Image
    try:
        return int(Image.open(io.BytesIO(png)).info.get("nw_edits", 0))
    except ValueError:
        return 0


def mark_edit(out: bytes, src: bytes) -> bytes:
    """`out` (an edit of `src`) noted as one edit more than its source, so stacked edits can be caught (Ide 2026-12-26:
    a second edit on an edit darkened the shading and faded the goatee).
    ponytail: steps that re-save a picture without this note (sharpen, crop) reset the count; note them too if that bites."""
    from PIL import Image, PngImagePlugin
    info = PngImagePlugin.PngInfo()
    info.add_text("nw_edits", str(edits(src) + 1))
    buf = io.BytesIO()
    Image.open(io.BytesIO(out)).save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


KEEP_COLOUR_MOVE, KEEP_COLOUR_LIGHT = 14, 22  # nightwire-aa's chroma_fix.py, 2026-12-06 (decisions-2026-12-01)


def keep_colour(before: bytes, after: bytes) -> bytes:
    """`after` (a house-line panel) with `before`'s colour put back in the small patches where the line pass moved the
    colour toward the design words, mostly irises (Kaede's green dulled, Shinji's grey eye went yellow-brown). The pass
    keeps the drawing in register, so `after`'s lightness (the new line) stays and Lab a/b comes back where colour moved
    more than 14 while lightness moved less than 22: an iris changes colour, not lightness; an edge that shifted a pixel
    changes lightness, and colour restored there would fringe. It cannot save Hachi's cyan hair (blotches stay as
    mottled lightness): draw her sheets with --no-house-line."""
    import cv2
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(io.BytesIO(after)).convert("RGB"))
    b = np.array(Image.open(io.BytesIO(before)).convert("RGB").resize((a.shape[1], a.shape[0]), Image.LANCZOS))
    lb, la = (cv2.cvtColor(x, cv2.COLOR_RGB2LAB).astype(np.float32) for x in (b, a))
    moved = cv2.GaussianBlur(np.hypot(lb[..., 1] - la[..., 1], lb[..., 2] - la[..., 2]), (0, 0), 1.5) > KEEP_COLOUR_MOVE
    same_light = np.abs(cv2.GaussianBlur(lb[..., 0] - la[..., 0], (0, 0), 1.5)) < KEEP_COLOUR_LIGHT
    m = (moved & same_light).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    w = cv2.GaussianBlur(m, (0, 0), 2.5)[..., None] / 255.0
    la[..., 1:] = lb[..., 1:] * w + la[..., 1:] * (1 - w)
    # Specks: the pass also leaves tiny coloured dots inside black (green in ear shadows, dark hair, coats), too small and
    # too dark for the patch rule. Where the panel was dark and neutral and the lined pixel is dark and coloured, the
    # neutral comes back (nightwire-aa's despeck, 2026-12-06). Dark areas that were coloured (a navy coat) keep their colour.
    chroma = lambda lab: np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    speck = (lb[..., 0] < 90) & (chroma(lb) < 8) & (la[..., 0] < 110) & (chroma(la) > 12)
    la[speck, 1:] = lb[speck, 1:]
    out = io.BytesIO()
    Image.fromarray(cv2.cvtColor(la.round().clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)).save(out, "PNG")
    return out.getvalue()


def three_view_canvas(figures: list[bytes], pose: bytes, grey: int = 128, gap: int = 24) -> tuple[bytes, list[tuple[float, float]]]:
    """(canvas, each figure's x range) for a turnaround pasted from finished views: the kept front body view and the
    edit model's side and back, each on the flat grey (flatten_background). All get the height the skeleton's figures
    have, feet on one line, evenly spaced; wide coats and hair shrink the three together so they never touch."""
    import numpy as np
    from PIL import Image
    w, h = BASE_SIZE
    top, _, bottom = _pose_rows(pose)
    tall, feet = (bottom - top) * 1.13, min(h - 4, round(bottom + (bottom - top) * 0.045))
    cut = []
    for png in figures:
        im = Image.open(io.BytesIO(png)).convert("RGB")
        on = np.abs(np.array(im).astype(int) - grey).max(2) > 8
        ys, xs = np.where(on.any(1))[0], np.where(on.any(0))[0]
        cut.append(im.crop((xs[0], ys[0], xs[-1] + 1, ys[-1] + 1)))
    tall = min(tall, tall * (w - gap * (len(cut) + 1)) / sum(c.width * tall / c.height for c in cut))
    cut = [c.resize((max(1, round(c.width * tall / c.height)), round(tall)), Image.LANCZOS) for c in cut]
    space = (w - sum(c.width for c in cut)) / (len(cut) + 1)
    canvas, x, spans = Image.new("RGB", (w, h), (grey, grey, grey)), space, []
    for c in cut:
        canvas.paste(c, (round(x), feet - c.height))
        spans.append((round(x) / w, (round(x) + c.width) / w))
        x += c.width + space
    out = io.BytesIO()
    canvas.save(out, "PNG")
    return out.getvalue(), spans


def pasted_views_workflow(wf: dict, canvas: str) -> dict:
    """A sheet_workflow with no first pass: the uploaded canvas goes straight to the upscale and a light refine pass,
    which cleans the lines. Tests 2026-12-05: a first pass at 0.4 changed details (Daichi's chain and patch, Kaede's
    sleeve), and the usual 0.35 refine redrew the kept figure's face from the words (Old Hara's monocle became glasses,
    Goro's hair went grey); at 0.2 every view stays as kept."""
    wf["70"] = {"class_type": "LoadImage", "inputs": {"image": canvas}}
    wf["31"]["inputs"]["image"] = ["70", 0]
    wf["34"]["inputs"]["denoise"] = 0.2
    for node in ("3", "5", "8"):
        del wf[node]
    return wf


def colour_guide(turnaround: bytes, palette: list[str], head: tuple[int, int, int, int] | None = None, grey: int = 128) -> bytes:
    """The turnaround plus a close-up cropped from it and its palette. Built, not rendered: two separate renders of one
    character never fully agreed on hair and outfit (pilot, 2026-11-02), and the reference has to have one answer."""
    from PIL import Image, ImageDraw
    im = Image.open(io.BytesIO(turnaround)).convert("RGB")
    side = im.height // 2
    out = Image.new("RGB", (im.width + side, im.height), (grey, grey, grey))
    out.paste(im, (0, 0))
    if head:
        x0, y0, x1, y1 = head
        pad = (x1 - x0) // 3
        out.paste(im.crop((max(x0 - pad, 0), max(y0 - pad, 0), x1 + pad, y1 + pad)).resize((side, side), Image.LANCZOS), (im.width, 0))
    draw = ImageDraw.Draw(out)
    for i, colour in enumerate(palette):
        top = side + i * side // max(len(palette), 1)
        draw.rectangle((im.width, top, out.width, top + side // max(len(palette), 1)), fill=colour)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def join_strip(images: list[bytes]) -> bytes:
    from PIL import Image
    frames = [Image.open(io.BytesIO(b)).convert("RGB") for b in images]
    strip = Image.new("RGB", (sum(f.width for f in frames), max(f.height for f in frames)))
    x = 0
    for f in frames:
        strip.paste(f, (x, 0))
        x += f.width
    out = io.BytesIO()
    strip.save(out, "PNG")
    return out.getvalue()


def extract_palette(png: bytes, n: int = 6, skip_background: bool = True) -> list[str]:
    from PIL import Image
    img = Image.open(io.BytesIO(png)).convert("RGB")
    img.thumbnail((256, 256))
    quantized = img.quantize(colors=n + 18)
    flat = quantized.getpalette()
    counts = sorted(quantized.getcolors(), reverse=True)
    colors = [(c, tuple(flat[i * 3:i * 3 + 3])) for c, i in counts]
    if skip_background:  # body sheets sit on flat mid-grey
        colors = [(c, rgb) for c, rgb in colors if max(abs(v - 128) for v in rgb) > 12]
    kept = []
    for _c, rgb in colors:  # a dark outfit otherwise fills the palette with near-identical blacks
        if all(sum(abs(a - b) for a, b in zip(rgb, other)) > 36 for other in kept):
            kept.append(rgb)
    # Most of the area first, then the strongest accents: small details like coloured hair tips rarely win on area.
    main, rest = kept[:max(n - 2, 1)], kept[max(n - 2, 1):]
    rest.sort(key=lambda rgb: max(rgb) - min(rgb), reverse=True)
    return ["#%02x%02x%02x" % rgb for rgb in (main + rest)[:n]]
