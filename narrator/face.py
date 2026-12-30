"""A player's face photo, described in words for the portrait. The picture model then starts from the photo itself
(narrator/comfyui_backend.py), and these words keep hair, skin, glasses and beard true in the anime repaint.
Live test 2026-12-28: photos were accepted and thrown away. Everything here is the vision model's short answers mapped
by code; nothing it writes goes into the prompt unchecked."""

import io
import re

CHOICES = {
    "people": ["nobody", "one", "several"],
    "sex": ["woman", "man", "unclear"],
    "age": ["child", "teenager", "20s", "30s", "40s", "50s", "60s or older"],
    "skin": ["very pale", "pale", "tan", "brown", "dark brown"],
}
WORDS = ("hair_colour", "hair_style", "facial_hair", "eye_colour", "glasses", "marks")
SCHEMA = {"type": "object", "properties": {**{k: {"type": "string", "enum": v} for k, v in CHOICES.items()},
                                           **{k: {"type": "string", "maxLength": 60} for k in WORDS}},
          "required": [*CHOICES, *WORDS], "additionalProperties": False}
QUESTION = ("Describe the person in this photo for a portrait artist, in short plain words. people: how many people the "
            "photo is of. hair_style: length and texture, or bald. facial_hair, glasses (shape and colour) and marks "
            "(freckles, scars, moles): none if there are none. Only what is visible.")
_AGE = {"20s": ["adult"], "30s": ["adult", "mature"], "40s": ["mature", "middle-aged"], "50s": ["mature", "middle-aged", "wrinkled skin"],
        "60s or older": ["(old, wrinkled skin:1.2)"]}
_NONE = {"", "none", "no", "n a", "not visible", "unclear", "unknown", "clean shaven", "clean-shaven"}


class PhotoError(ValueError):
    """Shown to the player as it is."""


def _plain(value: object) -> str:
    text = " ".join(re.sub(r"[^a-z\s-]", " ", str(value).lower()).split())[:40]
    return "" if text in _NONE or text.startswith("no ") else text


_NOT_HAIR = {"and", "with", "hair", "closely", "close", "cropped", "neat", "neatly", "cut", "trimmed", "styled", "a", "the", "to", "on", "of", "top", "sides"}


def tags(answer: dict, presentation: str | None = None) -> list[str]:
    """The described face as tags for the anime model; the first says man or woman (the player's own choice wins)."""
    a = {k: _plain(answer.get(k)) for k in WORDS}
    sex = {"feminine": "woman", "masculine": "man", "androgynous": "unclear"}.get(presentation or "", answer.get("sex"))
    man, woman = sex == "man", sex == "woman"
    out = ["1boy" if man else "1girl" if woman else "1other", "solo", "upper body", "portrait", "looking at viewer"]
    kind = " male" if man else " female" if woman else ""
    out += [f"mature{kind}" if t == "mature" else t for t in _AGE.get(answer.get("age"), ["adult"])]
    if "bald" in a["hair_style"] or "shaved" in a["hair_style"]:
        out.append("(bald:1.2)")
    elif a["hair_style"] or a["hair_colour"]:
        colour, style = a["hair_colour"].removesuffix(" hair"), a["hair_style"].removesuffix(" hair")
        if colour in ("red", "ginger", "copper", "auburn"):  # a person's red, not anime crimson
            colour = "copper orange"
        if "buzz" in style:  # "closely hair, cropped hair, buzz hair, cut hair" (the owner's own photo, 2026-12-29)
            style = "very short"
            out.append("buzz cut")
        words = [w for w in style.replace("very short", "very-short").split() if w not in _NOT_HAIR]
        out += [f"({x} hair:1.2)" if x == "curly" else f"{x.replace('-', ' ')} hair" for x in (colour, *words) if x]
    if a["facial_hair"]:
        grey = re.search(r"\b(gr[ae]y|white|salt)", a["facial_hair"])  # "gray and black" alone came out black
        out.append(f"({'grey beard, ' if grey else ''}{a['facial_hair']}:1.1)")
    if a["eye_colour"]:
        out.append(f"{a['eye_colour'].removesuffix(' eyes')} eyes")
    out += {"very pale": ["pale skin"], "pale": ["pale skin"], "tan": ["(tan:1.1)"], "brown": ["(dark skin:1.2)"],
            "dark brown": [f"(dark skin, dark-skinned{kind or ' person'}:1.3)"]}.get(answer.get("skin"), [])
    if a["glasses"]:
        frame = re.search(r"\b(black|gold|silver|brown|red|blue|white|pink|purple|green)\b", a["glasses"])
        out += ["glasses", *(["round eyewear"] if "round" in a["glasses"] else []),
                *([f"({frame[1]}-framed eyewear:1.2)"] if frame else [])]
    if a["marks"] and "tattoo" not in a["marks"]:  # house rule: no tattoos on any character
        out.append(f"({a['marks']}:1.2)")
    return out


_WEARS = {"solo": "a dark tactical jacket with a high collar", "netrunner": "a sleek matte black jacket with a thin glowing seam at the collar",
          "techie": "dark work overalls with tool straps", "fixer": "a sharp dark tailored coat"}


def sketch_prompt(role: str, android: bool = False, seen: list[str] | None = None) -> str:
    """For the model that redraws the photo itself. It draws whatever is named: "the same glasses and facial hair" put glasses
    on everybody and stubble on a woman (three invented faces, 2026-12-29), so only what the photo shows is named."""
    seen = [re.sub(r"[()]|:[\d.]+", "", t).replace("dark-skinned", "deep brown skin") for t in seen or []]
    seen = ["warm tan skin" if t == "tan" else t for t in seen]
    # Hair is left to the photo: told "long hair, straight hair" it drew a doll with
    # straight hair over her own, told "waves" it gave a cropped man curls. So: colour and length, never texture.
    has = [t for t in seen if re.search(r"\b(?:bald|buzz cut|beard|stubble|m[ou]ustache|goatee|skin|freckle|mole|scar)", t)]
    hair = [t for t in seen if t.endswith(" hair") and not re.search(r"\b(?:straight|wavy|curly|loose|down|thick|thin|fine)\b", t)]
    if hair and "bald" not in has:
        long = next((h for h in hair if re.search(r"long|short|medium|shoulder|chin", h)), "")
        colour = next((h for h in hair if h != long), "")
        has.insert(0, f"{long.removesuffix(' hair')} {colour or 'hair'}, worn just as in the photo".strip())
    if glasses := [t for t in seen if "glasses" in t or "eyewear" in t]:
        has.append(glasses[-1].replace("eyewear", "glasses"))
    return ("Redraw this exact person as a hand-drawn Japanese anime film character, a still from a dark cyberpunk anime: soft cel "
            "shading, thin lines. This is a portrait of a real individual, not a typical anime face. Keep the likeness: their own face shape and width, "
            "cheeks, forehead, hairline, their own hair, eyebrows, eye shape and spacing, the size "
            "and shape of nose and lips, jaw, age lines, skin colour, the tilt of the head, and the same smile or expression as in the photo. "
            "A friend would know them at once. "
            + (f"What they look like: {', '.join(dict.fromkeys(has))}. " if has else "")
            + f"Head and shoulders, looking at the viewer. They wear {_WEARS.get(role, 'a dark street jacket')}. "
            + ("Fine seams of an android shell run along the jaw and neck. " if android else "")
            + "Behind them a night city, out of focus. Dim light, a soft cyan light from one side. Nothing written anywhere, bare clear skin.")


# How dark the owner's target picture is (Hachi at the pier): its light level at every 1/16 of its pixels.
_PIER = (0, 10, 10, 11, 12, 13, 15, 18, 22, 24, 28, 31, 36, 44, 54, 73, 248)


def flatten(photo: bytes) -> bytes:
    """The photo with its skin and hair texture smoothed away and its light moved halfway to the target picture's, so
    the anime model repaints it as a drawing. From the raw photo the portraits came out half photo (owner 2026-12-28)."""
    from PIL import Image, ImageFilter, ImageOps  # only here: the picture tools must import without it

    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(photo))).convert("RGB")
        im.thumbnail((832, 1216))
        for _ in range(3):
            im = im.filter(ImageFilter.MedianFilter(7))
        light, a, b = im.convert("LAB").split()
        counts, seen, table = light.histogram(), 0, []
        for level, n in enumerate(counts):
            seen += n
            at = 16 * seen / sum(counts)
            i = min(int(at), 15)
            table.append(round((level + _PIER[i] + (at - i) * (_PIER[i + 1] - _PIER[i])) / 2))
        out = io.BytesIO()
        Image.merge("LAB", (light.point(table), a, b)).convert("RGB").save(out, "PNG", icc_profile=None)
        return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise PhotoError("That file couldn't be opened as a picture. Try a JPG or PNG.") from e


async def describe(client, photo: bytes, presentation: str | None = None) -> list[str]:
    """Raises PhotoError when the photo can't be used, so it is never quietly ignored."""
    try:
        try:
            answer = await client.look(photo, QUESTION, SCHEMA)
        except Exception:  # once more: a new player was refused with a good photo (playthrough 2026-12-28)
            answer = await client.look(photo, QUESTION, SCHEMA)
        ok = isinstance(answer, dict) and all(answer.get(k) in v for k, v in CHOICES.items())
    except Exception as e:
        raise PhotoError("The game couldn't read that photo just now. Try again, or make the portrait without one.") from e
    if not ok or answer["people"] == "nobody":
        raise PhotoError("There's no clear face in that photo. Try one looking at the camera, or go on without one.")
    if answer["people"] == "several":
        raise PhotoError("There's more than one person in that photo. Use one with only you in it.")
    if answer["age"] in ("child", "teenager"):
        raise PhotoError("Face photos are for adults only. You can still make a portrait without one.")
    return tags(answer, presentation)


_FACE_WORDS = {"hair", "eyes", "eye", "beard", "skin", "bald", "glasses", "eyewear", "mustache", "face", "bangs", "ponytail"}


def not_the_face(content: list[str]) -> list[str]:
    """Clothes and place tags only: the photo decides the face."""
    return [t for t in content if not _FACE_WORDS & set(t.split())]
