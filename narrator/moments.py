"""Pictures of the player's own character in the story: asked for with a button, or taken at a moment worth keeping.
Owner 2026-12-28: "can you see if generated scenes or stills can be made, also maybe including the player's character".
The picture starts from the place's approved art (so it is that place, in the house style) and the person comes from what
their finished portrait shows. Tests that day: 0.8 keeps both; lower stood the player in the sea."""

import io
import re
import tomllib
from functools import cache
from pathlib import Path

from engine.character import CharacterSheet, is_tsukumogami
from engine.session import Session
from narrator import missing, pets
from narrator.cast import _player_turns
from narrator.face import _plain
from narrator.image_prompt import NEGATIVE, QUALITY
from narrator.place_art import ART_DIR, district_art, location_art
from narrator.world import kuroshio

EVERY = 5  # player turns between pictures the game takes by itself
FIRST, LONG = 3, 8  # turns without one before it takes one anyway: the first, and the ones after
STYLE = ("anime screenshot, anime coloring, soft cel shading, (thin lineart:1.2), soft edges, dim lighting, (dark:1.2), "
         "cyberpunk, night, cinematic composition, detailed background, faint rim light, (natural skin tone:1.1)")
MOMENT_NEGATIVE = ("(blue skin, cyan skin, teal skin:1.4), " + NEGATIVE.replace("flat color, simple background, ", "").replace(", limited palette", "")
                   + ", (thick outlines:1.3), glossy, overexposed, (photorealistic, realistic, 3d, photo:1.3), daylight, "
                     "letterboxed, black bars, border, looking at viewer, tattoo, multiple people, 2girls, 2boys, crowd, child, underwear, revealing clothes")
# What the player is doing -> how it is framed. Never straight at the camera (owner's angle rule 2026-11-06).
POSES = {
    "looking out": "leaning forward, arms resting, from side, three-quarter view, cowboy shot, looking away",
    "walking": "walking, from side, cowboy shot, looking ahead",
    "sitting": "sitting, straight back, from side, three-quarter view, cowboy shot, looking ahead",
    "examining something": "crouching, from side, looking down, reaching out",
    "talking": "standing, from side, three-quarter view, cowboy shot, looking to the side, open mouth",
    "on the phone": "standing, from side, upper body, holding smartphone, looking at phone, screen light on face",
    "running": "running, from side, dynamic angle, motion blur",
    "hiding": "leaning against wall, from side, cowboy shot, in shadow, looking back",
    "hurt": "sitting on floor, leaning back against wall, (head down:1.2), eyes closed, slumped, exhausted, (bandage on cheek:1.2), "
            "bandaged hand, from side, wide shot",
    "looking up": "standing, (from behind:1.3), looking up, wide shot",
    "fighting": "fighting stance, clenched hands, from side, dynamic angle",
}
_POSE_SCHEMA = {"type": "object", "properties": {"pose": {"type": "string", "enum": list(POSES)}}, "required": ["pose"],
                "additionalProperties": False}
_LOOK = {
    "person": {"type": "string", "enum": ["woman", "man", "unclear"]},
    "hair_length": {"type": "string", "enum": ["bald", "very short", "short", "medium", "long"]},
    "hair_texture": {"type": "string", "enum": ["straight", "wavy", "curly"]},
    "skin": {"type": "string", "enum": ["pale", "tan", "brown", "dark brown"]},
    **{k: {"type": "string", "maxLength": 40} for k in ("hair_colour", "eye_colour", "glasses", "facial_hair", "coat_or_jacket", "shirt")},
}
_LOOK_SCHEMA = {"type": "object", "properties": _LOOK, "required": list(_LOOK), "additionalProperties": False}
_LOOK_QUESTION = ("Describe the character in this drawing so another artist can draw them again, in short plain words. "
                  "coat_or_jacket and shirt: colour and kind (for example: brown trench coat). glasses: colour and shape. "
                  "none if there is none.")
_SKIN = {"pale": "pale skin", "tan": "(tan:1.1)", "brown": "(dark skin:1.2)", "dark brown": "(dark skin:1.3)"}


@cache
def shots() -> dict[str, str]:
    return tomllib.loads((ART_DIR.parent / "place_shots.toml").read_text(encoding="utf-8"))["shots"]


def look_tags(answer: dict, character: CharacterSheet) -> list[str]:
    person = {"feminine": "woman", "masculine": "man", "androgynous": "unclear"}.get(character.presentation or "", answer.get("person"))
    a = {k: _plain(answer.get(k)) for k in ("hair_colour", "eye_colour", "glasses", "facial_hair", "coat_or_jacket", "shirt")}
    out = [{"woman": "1girl", "man": "1boy"}.get(person, "1other"), "solo", "adult",
           *({"woman": ["mature female"], "man": ["mature male"]}.get(person, []))]
    if is_tsukumogami(character):
        out += ["android", "robot joints"]
    if answer.get("hair_length") == "bald":
        out.append("(bald:1.2)")
    else:
        colour = a["hair_colour"].removesuffix(" hair")
        if any(w in colour.split() for w in ("red", "ginger", "copper", "auburn", "orange")) and "red" not in character.style.get("hair", ""):  # as in face.py: not anime crimson
            colour = "copper orange"
        out += [f"{colour} hair"] if colour else []
        out += [f"{answer['hair_length']} hair"] if answer.get("hair_length") in _LOOK["hair_length"]["enum"] else []
        out += [f"({answer['hair_texture']} hair:1.2)"] if answer.get("hair_texture") in ("wavy", "curly") else []
    if a["eye_colour"]:
        out.append(f"{a['eye_colour'].removesuffix(' eyes')} eyes")
    if a["glasses"]:
        out += ["glasses", *(["round eyewear"] if "round" in a["glasses"] else [])]
    if person != "woman" and a["facial_hair"]:
        out.append(a["facial_hair"])
    out += [_SKIN[answer["skin"]]] if answer.get("skin") in _SKIN else []
    return out + [f"({a['coat_or_jacket']}:1.2)"] * bool(a["coat_or_jacket"]) + [a["shirt"]] * bool(a["shirt"])


async def look(client, character: CharacterSheet, portrait: bytes) -> list[str]:
    """What the finished portrait shows, read once for each portrait."""
    if character.look.get("path") != character.portrait_path:
        try:
            tags = look_tags(await client.look(portrait, _LOOK_QUESTION, _LOOK_SCHEMA), character)
        except ValueError:  # it had no words for a masked face, and the whole drawing stopped (live, 2026-12-30): the portrait itself is enough
            return look_tags({}, character)
        character.look = {"path": character.portrait_path, "tags": tags}
    return character.look["tags"]


_SAYS = re.compile(r"\b(?:say|ask|tell|promise|answer|reply|thank|confront|press|accuse|warn|question)\b", re.I)


async def pose(client, action: str, story: str) -> str:
    # Asking Hachi a question was drawn as hiding, and so without Hachi (live, 2026-12-29).
    if _SAYS.search(action) and not re.search(r"\b(?:sit|hid(?:e|ing)|crouch|sneak)", action, re.I):
        return "talking"
    try:
        answer = await client.judge([
            {"role": "system", "content": "Choose how an artist should draw the player at this moment."},
            {"role": "user", "content": f"Player: {action}\nStory: {story[-900:]}"}], _POSE_SCHEMA)
        chosen = answer["pose"] if answer.get("pose") in POSES else "looking up"
        # "I stand beside Hachi" was drawn sitting (live, 2026-12-28).
        return "looking out" if chosen == "sitting" and re.search(r"\bst(?:and|ood)", action, re.I) else chosen
    except Exception:  # noqa: BLE001 - any picture beats none
        return "looking up"


def place(location: str | None) -> tuple[str, bytes | None]:
    """(words for the place, its approved art to start from)."""
    art = location_art(location)
    path = ART_DIR / Path(art).name if art else district_art(location)
    if path is None or not path.is_file():
        return "street, wet ground, neon signs, rain", None
    return shots().get(path.stem, "street, wet ground, neon signs"), path.read_bytes()


def prompt(person: list[str], pose_name: str, place_words: str) -> str:
    if pose_name == "sitting" and "sea" in place_words:  # nothing to sit on: the player sat in the water
        pose_name = "looking out"
    posed = POSES[pose_name]
    if pose_name == "sitting" and "counter" in place_words:  # just "sitting" put the guest behind the bar
        posed = "sitting on stool, at counter, from side, cowboy shot, looking down, customer, (foreground:1.1)"
    return ", ".join([QUALITY, *person, posed, STYLE, place_words])


def pov_negative(place_words: str) -> str:
    """Through the player's own eyes the other person looks at us, and stands behind their own counter."""
    return negative(place_words).replace("looking at viewer, ", "").replace("(bartender, behind counter:1.4), ", "") + ", midriff, navel, from behind, over shoulder"


def negative(place_words: str) -> str:
    if "sea" in place_words or "water" in place_words:  # the player stood in the sea off Hachi's pier, twice
        return "(standing in water, wading, in water, submerged legs:1.4), " + MOMENT_NEGATIVE
    return "(bartender, behind counter:1.4), " + MOMENT_NEGATIVE if "counter" in place_words else MOMENT_NEGATIVE


def sheet(portrait: bytes, front: bytes) -> bytes:
    """Face and whole figure in one picture: the edit model takes three pictures at most."""
    from PIL import Image

    a, b = (Image.open(io.BytesIO(p)).convert("RGB") for p in (portrait, front))
    b = b.resize((round(b.width * a.height / b.height), a.height))
    out = Image.new("RGB", (a.width + b.width, a.height))
    out.paste(a, (0, 0))
    out.paste(b, (a.width, 0))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def small(png: bytes) -> bytes:
    """A phone downloads this: the 4 MB drawing as a 1600-wide JPG."""
    from PIL import Image  # only here: the picture tools must import without it

    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.thumbnail((1600, 1600))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    return out.getvalue()


def mark(session: Session) -> tuple:
    """Taken before a turn; due() compares."""
    return session.location, len([j for j in session.journal if j["kind"] == "done"]), session.journal[-1:]


def _in_own_room(session: Session, player_id: str, lifepath: str) -> bool:
    from narrator.movement import destination, home, outside  # lazy: it reads the world
    for line in reversed(session.log):
        if line.startswith(f"{player_id}: "):
            if home(line, lifepath) == session.location:
                return True
            if destination(line) or outside(line, session.location):
                return False
    return False


_PHOTO = re.compile(r"\b(?:I|and|to)\s+(?:\w+ly\s+)?(?:(?:take|snap|shoot)\s+(?:a |an |another |one |some |her |his |their )?(?:\w+ )?(?:photo|photograph|picture|pic|snapshot|polaroid|selfie)s?\b(?:\s+of\s+(?P<of>[^.!?,]+))?|photograph\s+(?P<it>[^.!?,]+))", re.I)
_SOMEBODY = re.compile(r"\b(?:me|us|myself|her|him|them|man|woman|lady|guy|person|people|stranger|singer|friends?|every(?:body|one)|vendor|customers?|guests?|regulars?|clients?|cook|driver|dancer|biker|worker)\b", re.I)
_CHILD = re.compile(r"\b(?:kids?|child(?:ren)?|boys?|girls?|bab(?:y|ies)|toddlers?|students?|schoolgirls?|schoolboys?)\b", re.I)


def photo(action: str) -> str | None:
    """What a photo the player takes is of, "" when they don't say. Five of six players who took one got none (counted 2027-01-01)."""
    m = _PHOTO.search(re.sub(r"[\"“][^\"”]*[\"”]", " ", action))
    if not m or _CHILD.search(action):
        return None
    of = re.split(r"\s+(?:while|when|before|as|for|from|with|and|to|outside|inside|in|on|at)\b", m["of"] or m["it"] or "")[0]
    return re.sub(r"^(?:my|the|this|that|our|an?)\s+", "", of.strip(), flags=re.I)


def of_us(action: str) -> bool:
    """"I take a picture of us together" got an empty pier and a big camera (live, 2027-01-02)."""
    m = _PHOTO.search(re.sub(r"[\"“][^\"”]*[\"”]", " ", action))
    return bool(m) and not _CHILD.search(action) and bool(re.search(
        r"\bselfie\b|\bof (?:us|(?:the )?(?:two|both) of us|me (?:and|with)\b|[^.!?]{2,40} (?:and|with) me\b|you and me\b)|\b(?:photo|picture|pic|snapshot|polaroid) (?:together )?with (?!my\b|the\b|an?\b)|\b(?:photo|picture|pic) together\b", action[m.start():], re.I))


def of_a_thing(session: Session, subject: str | None) -> bool:
    """A bowl or a street, nobody's face."""
    names = [*(n.name for n in kuroshio().npcs), *session.people]
    words = set(re.findall(r"[\w'’-]+", (subject or "").lower()))
    return bool(subject) and not _SOMEBODY.search(subject) and not any(w.lower() in words for n in names for w in n.split() if len(w) > 2) \
        and not any(w.lower() in words for c in session.characters.values() for w in c.name.split())


def last_action(session: Session, player_id: str) -> str:
    return next((l.split(": ", 1)[1] for l in reversed(session.log) if l.startswith(f"{player_id}: ")), "")


def due(session: Session, player_id: str, before: tuple) -> bool:
    """A moment worth keeping: a goal just finished, or a place this player has no picture of yet."""
    character = session.characters.get(player_id)
    if character is None or player_id in session.pending_rolls or session.in_combat or missing.no_picture(session):
        return False
    asked = (photo(last_action(session, player_id)) is not None or bool(pets.wishes(last_action(session, player_id)))) and not (session.moments and session.moments[-1]["turn"] == _player_turns(session))
    if not asked and session.moments and _player_turns(session) - session.moments[-1]["turn"] < EVERY:
        return False
    from narrator import calls  # lazy: it reads the help desk
    if calls.with_family(session, player_id):  # their flat has no picture either: Mom stood in the street, beside a kettle (live, 2027-01-02)
        return False
    if _in_own_room(session, player_id, character.lifepath):  # there is no picture of it: a bedroom came out as an alley (live, 2026-12-31)
        return False
    location, _, last = before
    finished = session.journal[-1:] != last and any(j["kind"] == "done" and j["turn"] >= _player_turns(session) - 1 for j in session.journal[-3:])
    arrived = session.location != location and all(m["place"] != session.location for m in session.moments if m["player"] == player_id)
    # Somebody who stays on one street got no picture in five turns, a fight among them (two games, live 2026-12-31).
    since = _player_turns(session) - (session.moments[-1]["turn"] if session.moments else 0)
    a_while = since >= (LONG if session.moments else FIRST)
    return bool(session.location and (asked or finished or arrived or a_while))
