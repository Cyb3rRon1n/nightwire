"""The player and the person they are with, in one picture. Asked for both at once, the picture tool draws one of them
(tests 2026-12-28), so: the player first, then the other person into the empty side, from a rough sketch, with that
character's own model. Seen from behind: both stay recognisable by hair and coat, and no face can come out wrong."""

import io
import re
from statistics import correlation
from types import SimpleNamespace

from engine.character import CharacterSheet
from engine.session import Session
from narrator import moments
from narrator.designs import Design, load_designs, slugify
from narrator.image_prompt import QUALITY

POSES = {"looking out", "looking up", "talking"}
PLAYER_X, _X = .30, .70  # where the two stand, across the picture
STRENGTHS = (0.72, 0.64)  # a third try made the next turn wait 87 s (live, 2026-12-29)  # the higher the finer drawn, but the likelier the person vanishes; the next when they did
MODEL_STRENGTH = 0.55
SURE, MAYBE = 0.075, 0.03  # presence(): good at once; after the last try, still better than the player alone
_POSED = "standing, (from behind:1.3), looking at the view, cowboy shot"
_NOT_FROM_BEHIND = re.compile(r"\b(eyes|smile|smirk|grin|face|lips|breasts|waist|legs|abs|idol|seductive|midriff|fang|toned|tsurime|expression|"
                              r"stern|goatee|mustache|stubble|tooth|scowl|cigarette)", re.I)
# Beside the player everyone is dressed for the street, whatever they wear on stage (Mitsu turned round in fishnets, 2026-12-28).
_REVEALING = re.compile(r"bodysuit|latex|neckline|cleavage|fishnet|garter|backless|slit|low-cut|unzipped|bare |thighhighs|sheer|thigh boots", re.I)
# Hachi hides that she is an android, so a picture may not tell (live, 2026-12-28: robot knees over her boots).
_ANDROID = re.compile(r"android|robot", re.I)
_COLOURS = {"black": (62, 67, 84), "white": (196, 200, 206), "platinum": (206, 196, 170), "grey": (112, 118, 126), "silver": (150, 156, 166),
            "blonde": (190, 156, 96), "light blue": (84, 134, 156), "blue": (48, 74, 114), "teal": (30, 92, 98), "green": (52, 76, 62),
            "pink": (176, 92, 130), "purple": (92, 66, 116), "red": (124, 36, 36), "orange": (130, 66, 34), "brown": (84, 60, 44), "yellow": (170, 140, 60)}
_COAT = re.compile(r"\b(coat|jacket|suit|haori|gown|qipao|uniform|kimono|apron|scrubs|dress|hoodie|cardigan|vest|robe)\b")


def company(session: Session, pose: str, place_words: str, action: str = "", who: str = "") -> Design | None:
    """Who stands beside the player, or None when the picture should be of the player alone."""
    if "counter" in place_words:
        return None
    # Doing something with the person counts, whatever the pose, unless it is one the picture would contradict.
    named = [n for n in session.present if any(len(w) > 3 and re.search(rf"\b{re.escape(w)}\b", action, re.I) for w in n.split())]
    if pose not in POSES and not (named and pose in ("sitting", "walking") and not re.search(r"\bsit", action, re.I)):
        return None
    designs = load_designs()
    found = (designs.get(slugify(name)) for name in ([who] if who else named or session.present))
    return next((d for d in found if d and d.presentation and d.status == "approved"), None)


def beside(session: Session, action: str, story: str, who: str = "") -> Design | SimpleNamespace | None:
    """Who the story has with the player, for a picture that can show anything they do: somebody of the city with an approved
    look, or a stranger, who is only words ("vendor in a neon vest")."""
    said = f"{action}\n{story}".lower()

    def last(name: str, text: str) -> int:
        called = f"{name} {session.people.get(name, {}).get('who', '')}".lower()
        return max((text.rfind(w) for w in re.findall(r"[a-zà-ž]{4,}|^\w+", called)), default=-1)

    designs = {n: d for n in session.present if (d := load_designs().get(slugify(n))) and d.presentation and d.status == "approved"}
    here = [who] if who else sorted((n for n in session.present if last(n, said) >= 0), key=lambda n: (bool(re.search(rf"^{re.escape(n)}: ", story, re.M)), last(n, action.lower()) >= 0, n in designs, last(n, said)), reverse=True)
    for name in here:
        if d := designs.get(name) or (load_designs().get(slugify(name)) if who else None):
            return d
        if p := session.people.get(name):
            return SimpleNamespace(name=name, slug="", who=str(p["who"]), presentation=None)
    return None


def in_the_photo(session: Session, action: str) -> str:
    """Who "us" is: whoever the move names, or whoever spoke last and is still here."""
    here = session.present
    named = next((n for n in here if re.search(rf"\b{re.escape(n.split()[0] if n.split()[0] not in ('Mama', 'Old', 'Captain') else n)}\b", action, re.I)), None)
    if pal := next((c.name for c in session.characters.values() if re.search(rf"\b{re.escape(c.name)}\b", action, re.I)), None):
        return pal  # a friend who plays too: friend() has their portrait
    last = next((n for line in reversed(session.log) if (n := line.partition(": ")[0]) in here), None)
    return named or last or (here[0] if here else "")


def friend(session: Session, player_id: str) -> CharacterSheet | None:
    """Another player with a finished portrait: friends who play together share the picture."""
    return next((c for pid, c in session.characters.items() if pid != player_id and c.portrait_path), None)


def player_as_design(character: CharacterSheet, tags: list[str]) -> Design:
    """What prompt() and add() need, from what the friend's portrait shows. No model of their own: the slug matches none."""
    return SimpleNamespace(name=character.name, slug="", soul_secret=[], tags=", ".join(tags), presentation={"1girl": "feminine", "1boy": "masculine"}.get(tags[0]),
                           height_cm=None)


def _colour(tags: list[str], what: re.Pattern, default: str) -> tuple:
    for tag in tags:
        if what.search(tag):
            for name, rgb in _COLOURS.items():
                if re.search(rf"\b{name}\b", tag):
                    return rgb
    return _COLOURS[default]


def _tags(design: Design) -> list[str]:
    return [t.strip() for t in design.tags.split(",") if t.strip()]


# "Dark" and "dim" belong to the place: with them, black clothes sank into a dark alley (Jun, Wataru; 2026-12-28).
_LIT = moments.STYLE.replace("detailed background, ", "")


def _hides(design: Design) -> bool:
    return any(_ANDROID.search(s) for s in design.soul_secret)  # who they are, not how they are drawn: her newest look shows no joints


_EYES = re.compile(r"(?:(?:light|dark|pale) )?(?:blue|brown|green|orange|purple|red|aqua|teal|amber|yellow|golden|gray|grey|black|violet|pink|silver) eyes")


def _eye_colour(design: Design) -> list[str]:
    """Mei Lan's blue is only in what her card requires: hers came out teal (live, 2026-12-31)."""
    for where in (_tags(design), design.required, (getattr(design, "appearance", "") or "").split(",")):
        if found := [t.strip() for t in where if _EYES.fullmatch(t.strip())]:
            return found[:1]
    return []


def face_to_face(design: Design) -> list[str]:
    """on_the_street leaves eyes out (their back was to us then). Seen from the front nobody said Mama Sato's are brown: red, blue and teal in
    four pictures, and her "techwear" apron was armour in every one (live, 2026-12-31)."""
    street = ["black cloth apron" if t == "techwear apron" else t for t in on_the_street(design)]
    return [*street[:2], *_eye_colour(design), *street[2:]]


def on_the_street(design: Design) -> list[str]:
    """What they wear beside the player, as tags."""
    tags = [t for t in _tags(design) if not _NOT_FROM_BEHIND.search(t) and not _REVEALING.search(t) and not _ANDROID.search(t) and t not in ("1girl", "1boy", "1other")]
    tags = [t.replace("pencil skirt", "(long pencil skirt:1.2)") for t in tags]
    if _hides(design):
        tags = [t for t in tags if "skirt" not in t] + ["(black long skirt, ankle-length skirt:1.3)", "(bob cut, short hair:1.2)", "black boots"]
    if not any(_COAT.search(t) for t in tags):
        tags.append("(long dark coat:1.2)")
    return tags


def prompt(design: Design) -> str:
    person = {"feminine": "1girl", "masculine": "1boy"}.get(design.presentation, "1other")
    tags = on_the_street(design)
    # No words for the place: with "grand piano" in them, a dark figure on the stage was painted as a piano.
    return ", ".join([QUALITY, f"({person}:1.4)", "solo", "adult", *(["(mature woman, feminine, slim shoulders:1.2)"] if person == "1girl" else []), *tags, _POSED, _LIT])


def negative(words: str, design: Design) -> str:
    return ("(no humans, scenery, empty:1.4), (front view, facing viewer:1.4), (cleavage, leotard, bodysuit, fishnets, bare legs, "
            "bare back, miniskirt:1.3), " + {"feminine": "(1boy, male, broad shoulders:1.3), ", "masculine": "(1girl, female:1.2), "}.get(design.presentation, "")
            + ("(robot joints, mechanical legs:1.4), (ponytail, hood, midriff, green trim:1.2), " if _hides(design) else "") + words)


def player_prompt(person: list[str], place_words: str) -> str:
    return ", ".join([QUALITY, *person, _POSED, moments.STYLE, place_words])


def _sketch(png: bytes, size: tuple[int, int], tags: list[str], x: float, height: float) -> tuple[bytes, bytes, bytes]:
    """(the picture with a rough figure at x, a mask around it, its exact shape)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps  # only here: the picture tools must import without it

    w, h = size
    im = ImageOps.fit(Image.open(io.BytesIO(png)).convert("RGB"), size)
    clean, d = im.copy(), ImageDraw.Draw(im)
    hair, coat = _colour(tags, re.compile(r"hair\b"), "black"), _colour(tags, _COAT, "black")
    r, cx = h * 0.058 * height, w * x
    top = h - r * 11.1
    d.polygon([(cx - r * 1.7, top + r * 2.7), (cx + r * 1.7, top + r * 2.7), (cx + r * 1.5, h), (cx - r * 1.5, h)], fill=coat)
    for s in (-1, 1):
        d.rounded_rectangle([cx + s * r * 1.75 - r * .4, top + r * 2.9, cx + s * r * 1.75 + r * .4, top + r * 8.4], r * .4, fill=coat)
    d.rectangle([cx - r * .4, top + r * 1.8, cx + r * .4, top + r * 2.8], fill=(140, 116, 108))
    bald = any("bald" in t for t in tags)
    d.ellipse([cx - r * 1.1, top, cx + r * 1.1, top + r * 2.4], fill=(140, 116, 108) if bald else hair)
    if any(t.strip("()").startswith("long hair") for t in tags):
        d.rounded_rectangle([cx - r * 1.3, top + r * .9, cx + r * 1.3, top + r * 4.6], r * .8, fill=hair)
    # A lit edge: dark clothes in a dark alley were painted over (Daichi in Ikebe Low, 2026-12-28).
    d.line([(cx - r * .6, top + r * 2.75), (cx - r * 1.75, top + r * 3), (cx - r * 2.15, top + r * 8.2)], fill=(150, 190, 200), width=max(2, h // 200))
    d.arc([cx - r * 1.1, top, cx + r * 1.1, top + r * 2.4], 150, 280, fill=(150, 190, 200), width=max(2, h // 200))
    # Shade and grain on the figure: from flat colour, Nagi and Yuki came out as paper cut-outs (all 24 drawn, 2026-12-28).
    shade = Image.linear_gradient("L").rotate(90).resize(size)  # dark on the right
    shade = Image.blend(shade.point(lambda v: 255 - v), Image.effect_noise(size, 70), .5).point(lambda v: 70 + v * 2 // 3)
    shaded = ImageChops.multiply(im, Image.merge("RGB", [shade] * 3))
    figure = ImageChops.difference(im, clean).convert("L").point(lambda v: 255 if v > 4 else 0)
    # A light behind them, as on a film set: a near-black alley swallowed everyone in dark clothes.
    halo = figure.filter(ImageFilter.GaussianBlur(h // 26)).point(lambda v: v * 5 // 10)
    lit = Image.composite(Image.new("RGB", size, (150, 175, 185)), clean, halo)
    im = Image.composite(shaded, lit, figure).filter(ImageFilter.GaussianBlur(.8))
    mask = Image.new("RGB", size)
    ImageDraw.Draw(mask).rounded_rectangle([cx - r * 2.6, top - r, cx + r * 2.6, h], r, fill=(255, 255, 255))
    out = io.BytesIO(), io.BytesIO(), io.BytesIO()
    figure.filter(ImageFilter.MedianFilter(5)).save(out[2], "PNG")
    im.save(out[0], "PNG")
    mask.filter(ImageFilter.GaussianBlur(8)).save(out[1], "PNG")
    return tuple(o.getvalue() for o in out)


# OpenPose's own colours; a person seen from behind has ears but no nose or eyes, and their left is on our left.
_POINTS = {"neck": (0, 2.75, (255, 85, 0)), "rsho": (1.55, 2.95, (255, 170, 0)), "relb": (1.95, 5.6, (255, 255, 0)), "rwri": (1.85, 8.1, (170, 255, 0)),
           "lsho": (-1.55, 2.95, (85, 255, 0)), "lelb": (-1.95, 5.6, (0, 255, 0)), "lwri": (-1.85, 8.1, (0, 255, 85)),
           "rhip": (.85, 8.3, (0, 255, 170)), "lhip": (-.85, 8.3, (0, 85, 255)), "rkne": (.85, 13, (0, 255, 255)), "lkne": (-.85, 13, (0, 0, 255)),
           "rear": (.85, 1.35, (255, 0, 170)), "lear": (-.85, 1.35, (255, 0, 85))}
_BONES = (("neck", "rsho", (255, 0, 0)), ("neck", "lsho", (255, 85, 0)), ("rsho", "relb", (255, 170, 0)), ("relb", "rwri", (255, 255, 0)),
          ("lsho", "lelb", (170, 255, 0)), ("lelb", "lwri", (85, 255, 0)), ("neck", "rhip", (0, 255, 0)), ("rhip", "rkne", (0, 255, 85)),
          ("neck", "lhip", (0, 255, 255)), ("lhip", "lkne", (0, 170, 255)))


def skeleton(size: tuple[int, int], design: Design, x: float = _X) -> bytes:
    """Where the person stands, for the pose guide: sketches alone became boxes and pianos (Mei Lan, 2026-12-29)."""
    from PIL import Image, ImageDraw

    w, h = size
    r = h * 0.058 * _tall(design)
    narrow = .78 if design.presentation == "feminine" else 1  # with broad shoulders Mei Lan was drawn as a man
    at = {k: (w * x + dx * r * (1 if "ear" in k else narrow), h - r * 11.1 + y * r) for k, (dx, y, _) in _POINTS.items()}
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for a, b, colour in _BONES:
        d.line([at[a], at[b]], fill=tuple(c * 6 // 10 for c in colour), width=8)
    for k, (_, _, colour) in _POINTS.items():
        d.ellipse([at[k][0] - 5, at[k][1] - 5, at[k][0] + 5, at[k][1] + 5], fill=colour)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def presence(alone: bytes, outline: bytes, result: bytes) -> float:
    """How clearly somebody stands there: new outlines where the figure's edge was sketched. Low means the place was
    painted over them. On 54 labelled drawings, 11 of 13 missing people score below SURE and 37 of 41 others above it."""
    from PIL import Image, ImageChops, ImageFilter

    before, after = (Image.open(io.BytesIO(b)).convert("RGB").resize((608, 416)).filter(ImageFilter.BoxBlur(1)) for b in (alone, result))
    figure = Image.open(io.BytesIO(outline)).convert("L").resize((608, 416)).point(lambda v: 255 if v > 127 else 0)
    box = figure.getbbox()
    box = (max(0, box[0] - 25), box[1], min(608, box[2] + 25), box[3])
    ring = ImageChops.difference(figure.filter(ImageFilter.MaxFilter(7)), figure.filter(ImageFilter.MinFilter(7))).crop(box)

    def edges(im):
        g = im.convert("L")
        return ImageChops.add(ImageChops.difference(g, ImageChops.offset(g, 1, 0)), ImageChops.difference(g, ImageChops.offset(g, 0, 1))).crop(box)

    new = [a - b for a, b in zip(edges(after).tobytes(), edges(before).tobytes())]
    on = [1 if v else 0 for v in ring.tobytes()]
    return correlation(new, on) if any(on) and len(set(new)) > 1 else 0.0


def tint(art: bytes, rgb: tuple[int, int, int]) -> bytes:
    """The scene's light, on the place before anything is drawn: words alone barely changed it."""
    from PIL import Image, ImageChops

    im = Image.open(io.BytesIO(art)).convert("RGB")
    glow = Image.new("RGB", im.size, rgb)
    out = io.BytesIO()
    Image.blend(im, ImageChops.screen(ImageChops.multiply(im, glow), Image.new("RGB", im.size, tuple(c // 5 for c in rgb))), .65).save(out, "PNG")
    return out.getvalue()


def start(art: bytes, size: tuple[int, int], person: list[str]) -> bytes:
    """The place's art with the player roughed in on the left, so the right stays free."""
    return _sketch(art, size, person, PLAYER_X, 1.0)[0]


def player_skeleton(size: tuple[int, int], person: list[str]) -> bytes:
    """The player too: without it they came out tiny in one alley and huge on one stage."""
    return skeleton(size, player_as_design(SimpleNamespace(name=""), person), PLAYER_X)




def _tall(design: Design) -> float:
    return min(1.1, max(.92, (design.height_cm or 170) / 170))


def add(picture: bytes, size: tuple[int, int], design: Design) -> tuple[bytes, bytes, bytes]:
    return _sketch(picture, size, _tags(design), _X, _tall(design))


_COUNT = {"type": "object", "properties": {"people": {"type": "integer", "minimum": 0, "maximum": 9}}, "required": ["people"],
          "additionalProperties": False}


_STANDING = "How many people are standing in this picture? Count people seen from behind too."
HEADS = ("How many different people's heads are in this picture? Count heads seen from behind too. "
         "Hands alone are not a person.")  # through the player's eyes: their own two hands were counted as somebody (2026-12-31)


async def people(client, picture: bytes, question: str = _STANDING) -> int | None:
    """How many the game's own eyes count, or None when they can't say."""
    try:
        from PIL import Image
        small = io.BytesIO()
        im = Image.open(io.BytesIO(picture)).convert("RGB")
        im.thumbnail((768, 768))
        im.save(small, "JPEG", quality=88)
        answer = await client.look(small.getvalue(), question, _COUNT)
        return int(answer["people"])
    except Exception:  # noqa: BLE001 - only a check
        return None


async def both_there(client, picture: bytes) -> bool:
    """The game's own eyes have the last word: outlines alone took a red wall for Mama Sato. Unsure counts as yes."""
    seen = await people(client, picture)
    return seen is None or seen >= 2
