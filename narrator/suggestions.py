"""Suggested actions (spec 2026-11-18-suggested-actions-design.md): up to 3 chips after each story turn, one plain,
the others tagged with the roll they would cause. The model writes them; the engine checks every tag."""

import re
import uuid
from typing import get_args

from narrator import craft
from narrator.movement import places_in
from narrator.tools import RequestRoll
from narrator.world import _mentions, _normalize, kuroshio
from ruleset.attributes import Attribute, modifier
from ruleset.difficulty import STAKES, difficulty_for
from ruleset.skills import SKILLS, roll_attribute

LOOK_AROUND = "I look around."
_SKILL_NAMES = get_args(RequestRoll.model_fields["skill"].annotation)
_ENDS = re.compile(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+")
_MAX_WORDS = 20  # the prompt asks for 12; this only drops runaways

_SYSTEM = "You suggest what a player could do next in a cyberpunk tabletop game. Answer only from the scene."


# Skills that belong only where the scene has something for them. The owner at a quiet tea house, a woman answering his
# question, was offered athletics: climb on the roof and scan for movement (2026-12-29).
_NEEDS = {
    "athletics": r"climb|jump|leap|chas|fence|ledge|scaffold|ladder|gap|fall(?:s|ing)\b|heavy|swim",
    "melee": r"blade|knife|fist|punch|swing|lunge|grab|bat\b|attack|fight",
    "ranged_combat": r"\bgun|pistol|rifle|\bshot|shoot|sniper|aims?\b|muzzle",
    "demolitions": r"bomb|explos|charge|grenade|blast|\bfuel|gas\b",
    "piloting": r"\bbike|\bcar\b|\bvan\b|truck|\bboat|engine|wheel|drone|motorcycle",
    "hacking": r"terminal|camera|\block\b|locked|network|screen|console|server|\bdata\b|panel|system|drone|scanner|signal",
    "engineering": r"machine|engine|broken|repair|wire|wiring|panel|generator|motor|shell|chrome|device|drone|circuit",
    "stealth": r"guard|patrol|watch(?:es|ing)\b|follow|hid(?:e|ing|den)|sneak|camera|crowd|shadow|locked|alarm|tail(?:s|ed|ing)\b",
}
_BY_HAND = re.compile(r"\b(?:wrist|arm|elbow|hand|knee|jaw|throat|ankle|punch|kick|shove|tackle|grab|catch)\b", re.I)
_DANGER = re.compile(r"\b(?:blade|knife|gun|pistol|rifle|weapon|lunges?|swings?|attack(?:s|ing)?|punch(?:es)?|shots?|shoot(?:s|ing)?|"
                     r"fight(?:s|ing)?|chas(?:e|es|ing)|ambush|corner(?:s|ed) you|surround(?:s|ed)?)\b", re.I)
# The same rule as SPEAKER_LINE in feed.ts. "Your phone lights up. Jun: …" was somebody of that name, and a player alone at home got
# lines to say to them; "One thing will not leave you alone: …" stood on the page as a speaker (live, 2027-01-02).
_SPEAKS = re.compile(r"^(?!You )(?![^:]* (?:is|has|will|sweeps) )((?:(?:Mr|Ms|Mrs|Dr)\. )?[A-Za-zÀ-ž][\wÀ-ž'’ -]{0,40}): \S")


_AS_IF = re.compile(r'[“"][^”"]*[”"]|\b(?:as|like) (?:a|an|the) (?:\w+ )?\w+', re.I)  # quoted, or only compared: "a voice sharp as a blade"


def in_danger(story: list[str], character) -> bool:
    """What happens decides, not what somebody says: "the last payment is blood" at a quiet bar offered to strike the
    man's cables (playbook games, 2026-12-30)."""
    mine = (f"{character.player_id}: ", f"{character.name}: ")
    return any(_DANGER.search(_AS_IF.sub("", line)) for line in story if line.startswith(mine) or not _SPEAKS.match(line))


def allowed_skills(story: list[str], fighting: bool = False) -> list[str]:
    """What this scene has room for: talk and a sharp eye always, the rest when the scene shows something to use it on."""
    told = "\n".join(story)
    if fighting:
        return [s for s in _SKILL_NAMES if s != "performance"]
    return [s for s in _SKILL_NAMES if s not in _NEEDS or re.search(rf"\b(?:{_NEEDS[s]})", told, re.I)]


def _talking_to(story: list[str], character) -> str | None:
    """Who spoke to the player since the player's own last move."""
    for line in reversed(story):
        if line.startswith((f"{character.player_id}: ", f"{character.name}: ")):
            return None
        if m := _SPEAKS.match(line):
            return m[1]
    return None


def _move(skills: list[str], key: str = "text") -> dict:
    return {"type": "object", "properties": {key: {"type": "string"}, "skill": {"type": "string", "enum": skills},
                                             "stakes": {"type": "string", "enum": ["low", "normal", "high"]}},
            "required": [key, "skill", "stakes"]}


def _object(**fields) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields)}


_TALK = ("persuasion", "intimidation", "streetwise", "performance")
_READ = ("perception", "deduction", "streetwise")


async def suggest(client, story: list[str], place: str | None, character, present: list[str] | None = None,
                  fighting: bool = False) -> list:
    if present is None:  # no tracked cast: whoever the story names
        told = _normalize("\n".join(story))
        present = [npc.name for npc in kuroshio().npcs if _mentions(npc, told)]
    now = story[-6:]
    fighting = fighting or in_danger(now, character)
    skills = allowed_skills(now, fighting)
    trained = "".join(f"\n- {s.replace('_', ' ')}: {craft.EYE[s]}" for s in craft.best(character) if s in skills)
    who = _talking_to(story, character)
    first = character.name.split()[0]
    text = {"type": "string"}
    if who and not fighting:
        # One field for each kind of move: asked for "two different moves", the storyteller sent the player onto the roof.
        schema = _object(answer=text, press=_move([s for s in _TALK if s in skills], "words"), notice=_move([s for s in _READ if s in skills]))
        ask = (f"{who} just spoke to {first} and waits for an answer.\n"
               f"- answer: what {first} says back, the spoken words only. It picks up one thing {who} just said and asks or answers it.\n"
               f"- press: {first} says something bolder to get more out of {who}, the spoken words only: an offer, a dare, a guess, a warning.\n"
               f"- notice: one action, starting with \"I look at\", \"I study\" or \"I check\": {first} looks closely at one thing the last lines show about {who} or this room.\n"
               "Spoken words sound like a person talking: short, plain, a little edge. Never repeat a sentence from the scene.")
    elif fighting:
        schema = _object(plain=text, strike=_move([s for s in skills if s in ("melee", "ranged_combat", "intimidation", "hacking", "demolitions")]),
                         escape=_move([s for s in skills if s in ("athletics", "stealth", "perception", "persuasion", "piloting")]))
        ask = (f"{first} is in danger. Each move is the next two seconds.\n"
               "- plain: (starts with \"I\" and a verb) a safe move, no roll: back off, get behind something, call out.\n"
               "- strike: (starts with \"I\" and a verb) go for the exact opening the scene shows: a wrist, a foot, a bad grip.\n"
               "- escape: (starts with \"I\" and a verb) use the exact thing or gap the scene shows to dodge, get past or get away.")
    else:
        bold = sorted({*(s for s in skills if s not in (*_TALK, "deduction")), "stealth"} - {"performance"})
        schema = _object(plain=text, person=_move([s for s in (*_TALK, "perception") if s in skills]), bold=_move(bold))
        ask = ("- plain: (starts with \"I\" and a verb) an easy step into the scene: go up to somebody, sit down, look closer at one thing.\n"
               "- person: (starts with \"I\" and a verb) get something out of one person the last lines show: win them over, sound them out, ask what they would "
               "rather not say. With nobody there: find out who was.\n"
               "- bold: (starts with \"I\" and a verb) what a careful guest would not do here, and worth it: follow somebody, slip in where guests don't go, "
               "see what somebody hides. Never something trivial like reading a sign or drinking.")
    prompt = (
        "Scene (latest last):\n" + "\n".join(story) + "\n\n"
        f"Place: {place or 'unknown'}. People here: {', '.join(present) or 'nobody named'}. "
        f"Player character: {character.name}, a {character.role}.\n"
        + (f"How {first}, who is trained, sees things:{trained}\nA move with one of these is written the way somebody that good would do it.\n" if trained else "")
        + f"\nSuggest what {first} could do next.\n{ask}\n"
        "Every move grows out of the last lines. Name the exact person or thing. At most 14 words each, only people listed and things "
        "the scene describes, and never how it turns out. The skill is the one the move really tests. "
        "Stakes: low when little can go wrong, high only when it could end badly."
    )
    answer = await client.judge([{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}], schema)
    return _moves(answer, character.name)


def _spoken(words) -> str:
    words = re.sub(r"^\W*(?:You|I) [^\"“”]{2,60}[.,:]\s*[\"“](?=\w)", "", str(words or ""))  # "You nod. "You're not my dog." (live, 2027-01-02)
    words = re.sub(r"^\W*(?:I (?:say|ask|tell \w+)[,:]?\s*)?[\"“'‘]*|[\"”'’\s]*$", "", str(words or "").strip())
    return f"“{words}”" if words else ""


def _moves(answer, name: str) -> list | None:
    if not isinstance(answer, dict):
        return None
    if any(k in answer for k in ("press", "strike", "person")):
        said = "press" in answer
        first = _spoken(answer.get("answer")) if said else answer.get("plain")
        risky = [answer.get(k) for k in (("press", "notice") if said else ("strike", "escape") if "strike" in answer else ("person", "bold"))]
        risky = [{**m, "text": _spoken(m.get("words"))} if isinstance(m, dict) and "words" in m else m for m in risky]
    elif isinstance(answer.get("risky"), list):
        first, risky = answer.get("plain"), answer["risky"]
    else:
        return None
    for m in risky:
        if isinstance(m, dict) and m.get("skill") in SKILLS:
            m.setdefault("attribute", SKILLS[m["skill"]].governing_attribute.value)
    return [{"text": first, "skill": "none", "attribute": "none", "stakes": "none"}, *risky]


def _plain(text: str) -> dict:
    return {"text": text, "skill": None, "attribute": None, "stakes": None, "difficulty": None}


def _plain_words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower().replace("’", "'").replace("'", "")))


def _invents(text: str, scene: str) -> bool:
    """Names a known place or person the scene never showed (chips soak 2026-11-18: "the clinic's back alley" from
    inside the izakaya). The prompt rule alone didn't hold, so the engine checks, as the referee does for leads."""
    if places_in(text) - places_in(scene):
        return True
    t, s = _normalize(text), _normalize(scene)
    return any(_mentions(npc, t) and not _mentions(npc, s) for npc in kuroshio().npcs)


_GUN = re.compile(r"\b(?:gun|pistol|rifle|shotgun|revolver|weapon|shots?|shoot|fire|aim|draw|trigger|muzzle|bullets?|round|barrel|cover|bow|throw|hurl)\w*", re.I)


def check_chips(raw, character, recent_stakes: list[str], scene: str = "") -> list[dict]:
    if not isinstance(raw, list):
        return []
    plain, tagged = [], []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if any(item.get("text") == c["text"] for c in (*plain, *tagged)):
            continue  # the same button twice (live, 2026-12-30)
        text = re.sub(r"^I\s*(?:\.{2,}|…)\s*", "I ", str(item.get("text") or "").replace("_", " ").strip())
        text = re.sub(r"^I I\b", "I", text)  # "I I see the phone." (live, 2026-12-30)
        if text.startswith("“"):  # spoken words stay whole when they are short
            parts = _ENDS.split(text[1:-1].strip())
            text = f"“{' '.join(parts[:2]) if len(' '.join(parts[:2]).split()) <= _MAX_WORDS else parts[0]}”" if parts[0] else ""
        else:  # First sentence only: later ones ran wide on a phone and told the outcome (phone check 2026-11-19).
            text = _ENDS.split(text, maxsplit=1)[0]
        if len(text.split()) < 2 or re.match(r"I (?:the|an?|his|her|their|my|your)\b", text) or len(text.split()) > _MAX_WORDS or (scene and _invents(text, scene)):
            continue
        if text.startswith("“") and any(len(s.split()) >= 4 and _plain_words(s) in _plain_words(scene) for s in _ENDS.split(text[1:-1])):
            continue  # the fisherman's own "You're the first new face in weeks", offered back to him (live, 2026-12-29)
        skill, stakes = item.get("skill"), item.get("stakes")
        if (skill == "ranged_combat" and not _GUN.search(text)) or (skill == "demolitions" and _BY_HAND.search(text) and not re.search(_NEEDS["demolitions"], text, re.I)):
            skill, item = "melee", {**item, "attribute": None}  # "I catch his wrist mid-swing", as a shot (live, 2026-12-29)
        if skill not in SKILLS or stakes not in STAKES:
            plain.append(_plain(text))
            continue
        if character.bodiless and SKILLS[skill].governing_attribute in (Attribute.BODY, Attribute.REFLEXES):
            continue  # no body to climb, fight or dodge with: no physical chips for a bodiless character
        if any(t["skill"] == skill for t in tagged):
            continue  # two risky chips, two different skills (chips soak 2026-11-18: hacking and stealth every turn)
        # Chips are fair bets the player picks (chips soak 2026-11-18: 4 of 9 were Extreme): no Extreme, one Hard.
        stakes = "high" if stakes == "extreme" else stakes
        if stakes == "high" and any(t["stakes"] == "high" for t in tagged):
            stakes = "normal"
        attribute = roll_attribute(skill, str(item.get("attribute"))).value
        good = character.skills.get(skill, 0) + modifier(character.attributes.get(attribute, 10))
        if stakes == "high" and good < 4:
            stakes = "normal"  # "10% chance" is no suggestion (test game 2026-12-29); anybody may still type it
        if stakes == "normal" and good < 1:
            stakes = "low"  # nor is 20%: what they are bad at is offered as something small
        effective, difficulty = difficulty_for(stakes, recent_stakes)
        level = difficulty.name.lower()
        tagged.append({"text": text, "skill": skill, "attribute": attribute, "stakes": effective,
                       "difficulty": level})
    if not plain and not tagged:
        return []
    chips = [plain[0] if plain else _plain(LOOK_AROUND), *tagged[:2]]
    chips += plain[1:1 + 3 - len(chips)]
    for chip in chips:
        chip["id"] = uuid.uuid4().hex[:8]
    return chips
