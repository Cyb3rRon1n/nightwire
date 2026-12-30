"""Phase 19a: turn narrator image text into the owner-approved NoobAI-XL prompt.
The engine decides the subject; a small tag-writer call supplies content tags,
cleaned, with the original sentence as the fallback.
See docs/superpowers/specs/2026-10-28-image-look-19a-design.md."""

import re

from engine.character import is_tsukumogami

QUALITY = "masterpiece, best quality, very awa, newest, year 2024, absurdres, highres, safe"
STYLE = ("anime screenshot, anime coloring, cel shading, thick outlines, detailed background, neon lights, "
         "pink neon rim light, cyan backlight, yellow accents, high contrast, bloom, depth of field, "
         "chromatic aberration, cyberpunk, night")
NEGATIVE = ("nsfw, worst quality, old, early, low quality, lowres, signature, username, logo, bad hands, "
            "mutated hands, mammal, anthro, furry, ambiguous form, feral, semi-anthro, text, watermark, "
            "jpeg artifacts, blurry, worst aesthetic, flat color, simple background, blue skin, colored skin, "
            "monochrome, limited palette")
# Player portraits must look drawn by the same artist as the cast (owner 2026-12-28): flat shadows, a quiet dark
# background, a cyan edge light. STYLE's neon signs and high contrast came out glossy and half photo.
PORTRAIT_STYLE = ("anime screenshot, anime coloring, soft cel shading, (thin lineart:1.2), soft edges, (low contrast:1.2), "
                  "dim lighting, muted colors, (cyan rim light:1.2), (dark background:1.3), dark teal ambient light, "
                  "faint distant lights, blurry background, cyberpunk, night, (dark:1.2)")
PORTRAIT_NEGATIVE = (NEGATIVE.replace("flat color, simple background, ", "").replace(", limited palette", "")
                     + ", full body, feet, shoes, boots, legs, lower body, (thick outlines:1.3), bold lineart, "
                       "(high contrast:1.3), glossy, shiny skin, bright highlights, overexposed, (photorealistic, realistic, 3d, "
                       "photo:1.3), daylight, (neon sign, signboard, bright background, yellow background:1.3), (ringed eyes, @_@, "
                       "glowing eyes:1.3), white hair streak, tattoo")
_UNMARKED = ", (scar, scratches, facial mark, crack, gem, facepaint:1.3)"
_BACKDROP_WORDS = {"neon", "sign", "signs", "city", "cityscape", "cyberpunk", "street", "streets", "alley", "rain", "rainy", "fog",
                   "foggy", "lighting", "lights", "background", "backdrop", "atmosphere", "pavement", "mood", "moody", "weather",
                   "urban", "skyline", "building", "buildings", "bloom", "glow", "glowing", "wet"}
TAGGER_PROMPT = ("Convert the image description into Danbooru-style tags for an anime image model. "
                 "Output 10-25 lowercase tags of one to three words with normal spaces between words: setting, objects, people's clothing and features, lighting, "
                 "weather, mood. Concrete nouns only; no subject-count tags, no style or quality tags, "
                 "no artist names, no sentences.")
_SCHEMA = {"type": "object", "properties": {"tags": {"type": "array", "items": {"type": "string"}}},
           "required": ["tags"], "additionalProperties": False}
_PRESENTATION = {"feminine": "1girl", "masculine": "1boy", "androgynous": "1other"}
_COUNT_TAG = re.compile(r"^\d+\w*$|^\d+\s*\w+$")
_BANNED_WORDS = {"masterpiece", "quality", "best", "absurdres", "highres", "aesthetic", "style", "artist",
                 "anime", "detailed"}
_LOWER_BODY_WORDS = {"boots", "boot", "shoes", "shoe", "sneakers", "feet", "foot", "legs", "leg", "pants",
                     "trousers", "skirt", "shorts", "stockings", "thighhighs", "socks", "standing", "knees"}
_LOWER_BODY_PHRASE = re.compile(r"\b(full body|waist down)\b")
_MAX_TAGS = 25
_MIN_TAGS = 5


def subject_tags(kind: str, character=None) -> list[str]:
    if kind == "scene":
        return ["scenery", "no humans"]
    if character is not None and is_tsukumogami(character):
        return ["1other", "solo", "upper body", "portrait", "android", "robot joints"]
    presentation = getattr(character, "presentation", None)
    return [_PRESENTATION.get(presentation, "1other"), "solo", "upper body", "portrait", "looking at viewer"]


def clean_tags(raw: list[str]) -> list[str]:
    out: list[str] = []
    for tag in raw:
        t = str(tag).strip().lower().replace("_", " ")
        t = " ".join(t.split())
        if not t or _COUNT_TAG.match(t.replace(" ", "")) or any(w in _BANNED_WORDS for w in t.split()):
            continue
        if t not in out:
            out.append(t)
    return out[:_MAX_TAGS]


def _below_chest(tag: str) -> bool:
    return any(w in _LOWER_BODY_WORDS for w in tag.split()) or bool(_LOWER_BODY_PHRASE.search(tag))


def build_prompt(subject: list[str], content: list[str] | str, style: str = STYLE) -> str:
    body = content if isinstance(content, str) else ", ".join(content)
    return ", ".join([QUALITY, *subject, style, body])


async def tagify(client, text: str) -> list[str]:
    messages = [{"role": "system", "content": TAGGER_PROMPT}, {"role": "user", "content": text}]
    answer = await client.judge(messages, _SCHEMA)
    return clean_tags(answer.get("tags", []) if isinstance(answer, dict) else [])


def character_design(character) -> tuple[list[str], str]:
    """Tags and negative of a character's approved design sheet, so a render matches the sheet."""
    name = getattr(character, "name", None)
    if not name:
        return [], ""
    from narrator.designs import load_designs, slugify

    design = load_designs().get(slugify(name))
    if design is None or design.status != "approved":
        return [], ""
    return [t.strip() for t in design.tags.split(",") if t.strip()], design.negative.strip()


async def resolve(client, kind: str, text: str, character=None, face: list[str] | None = None) -> tuple[str, str, str]:
    subject = subject_tags(kind, character)
    if face:  # the player's photo (narrator/face.py); a tsukumogami keeps its android look on that face
        subject = face + [t for t in subject if t in ("android", "robot joints")]
    if face and kind == "portrait":
        # No stock words on a real person's face: "battle-scarred" and "hand-me-down cyberware" cut the owner's (2026-12-30).
        from narrator.face import wears
        return build_prompt(subject, wears(getattr(character, "role", "")), PORTRAIT_STYLE), PORTRAIT_NEGATIVE + _UNMARKED, "photo"
    try:
        tags = await tagify(client, text)
    except Exception:  # any tag-writer failure falls back to the narrator's own words
        tags = []
    negative = PORTRAIT_NEGATIVE if kind == "portrait" else NEGATIVE
    if kind == "portrait":  # framing is bust-up: content tags below the chest would pull it to full body
        tags = [t for t in tags if not _below_chest(t) and t.split()[-1] not in _BACKDROP_WORDS]
        # Scenes are background-only by design, so only a portrait takes the sheet's identity tags.
        identity, identity_negative = character_design(character)
        identity = [t for t in identity if not _below_chest(t)]
        if identity:
            subject = list(dict.fromkeys(subject + identity))
            negative = ", ".join(x for x in (negative, identity_negative) if x)
    style = PORTRAIT_STYLE if kind == "portrait" else STYLE
    if len(tags) >= (2 if kind == "portrait" else _MIN_TAGS):  # a portrait needs only the clothes
        return build_prompt(subject, tags, style), negative, "tags"
    return build_prompt(subject, text, style), negative, "sentence"


def weight(text: str, w: float) -> str:
    """A ComfyUI weight group; parens and colons in the text would break the weighting syntax."""
    text = " ".join(text.translate({ord(c): " " for c in "():"}).split())
    return f"({text}:{w})" if text else ""
