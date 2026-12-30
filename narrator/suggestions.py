"""Suggested actions (spec 2026-11-18-suggested-actions-design.md): up to 3 chips after each story turn, one plain,
the others tagged with the roll they would cause. The model writes them; the engine checks every tag."""

import re
import uuid
from typing import get_args

from narrator.movement import places_in
from narrator.tools import RequestRoll
from narrator.world import _mentions, _normalize, kuroshio
from ruleset.attributes import Attribute, modifier
from ruleset.difficulty import STAKES, difficulty_for
from ruleset.skills import SKILLS, roll_attribute

LOOK_AROUND = "I look around."
_SKILL_NAMES = get_args(RequestRoll.model_fields["skill"].annotation)
_ATTRIBUTES = get_args(RequestRoll.model_fields["attribute"].annotation)
_MAX_WORDS = 20  # the prompt asks for 12; this only drops runaways

# One plain move and two risky ones, split in the schema itself: when every chip could answer "none", a sheet with
# no skills yet got three plain chips (browser check 2026-11-19), so a risky move must name a real skill.
SCHEMA = {
    "type": "object",
    "properties": {
        "plain": {"type": "string"},
        "risky": {"type": "array", "minItems": 2, "maxItems": 2, "items": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "skill": {"type": "string", "enum": list(_SKILL_NAMES)},
                "attribute": {"type": "string", "enum": list(_ATTRIBUTES)},
                "stakes": {"type": "string", "enum": list(STAKES)},
            },
            "required": ["text", "skill", "attribute", "stakes"],
        }},
    },
    "required": ["plain", "risky"],
}

_SYSTEM = "You suggest what a player could do next in a cyberpunk tabletop game. Answer only from the scene."


async def suggest(client, story: list[str], place: str | None, character, present: list[str] | None = None) -> list:
    best = sorted(character.skills, key=character.skills.get, reverse=True)[:3]
    if present is None:  # no tracked cast: whoever the story names
        told = _normalize("\n".join(story))
        present = [npc.name for npc in kuroshio().npcs if _mentions(npc, told)]
    skills = f"; best skills: {', '.join(best)}" if best else ""
    prompt = (
        "Scene (latest last):\n" + "\n".join(story) + "\n\n"
        f"Place: {place or 'unknown'}. People here: {', '.join(present) or 'nobody named'}. "
        f"Player character: {character.name}, a {character.role}{skills}.\n\n"
        "Suggest what this character could do next:\n"
        "- plain: one move that needs no roll (talk, look, leave);\n"
        "- risky: two moves with different approaches (social, tech, stealth, force), each testing a different "
        "skill, with the attribute it tests and its stakes"
        + ("; use the character's best skills where the scene allows" if best else "") + ".\n"
        "Each move: starts with \"I\", at most 12 words, only the people listed and things the scene describes, "
        "and never say how it turns out."
    )
    answer = await client.judge([{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}], SCHEMA)
    if not isinstance(answer, dict) or not isinstance(answer.get("risky"), list):
        return None
    plain = {"text": answer.get("plain"), "skill": "none", "attribute": "none", "stakes": "none"}
    return [plain, *answer["risky"]]


def _plain(text: str) -> dict:
    return {"text": text, "skill": None, "attribute": None, "stakes": None, "difficulty": None}


def _invents(text: str, scene: str) -> bool:
    """Names a known place or person the scene never showed (chips soak 2026-11-18: "the clinic's back alley" from
    inside the izakaya). The prompt rule alone didn't hold, so the engine checks, as the referee does for leads."""
    if places_in(text) - places_in(scene):
        return True
    t, s = _normalize(text), _normalize(scene)
    return any(_mentions(npc, t) and not _mentions(npc, s) for npc in kuroshio().npcs)


def check_chips(raw, character, recent_stakes: list[str], scene: str = "") -> list[dict]:
    if not isinstance(raw, list):
        return []
    plain, tagged = [], []
    for item in raw:
        if not isinstance(item, dict):
            continue
        # First sentence only: later ones ran wide on a phone and told the outcome (phone check 2026-11-19).
        text = re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", str(item.get("text") or "").replace("_", " ").strip(), maxsplit=1)[0]
        if not text or len(text.split()) > _MAX_WORDS or (scene and _invents(text, scene)):
            continue
        skill, stakes = item.get("skill"), item.get("stakes")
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
        if stakes == "high" and character.skills.get(skill, 0) + modifier(character.attributes.get(attribute, 10)) < 4:
            stakes = "normal"  # "10% chance" is no suggestion (test game 2026-12-29); anybody may still type it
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
