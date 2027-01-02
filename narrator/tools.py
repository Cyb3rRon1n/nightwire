import random
from difflib import get_close_matches
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from engine.debt import active_chrome
from engine.session import Session
from narrator import memory, own, promises
from narrator.cast import _player_turns
from narrator.movement import known_place
from ruleset.attributes import modifier
from ruleset.cyberware import CHROME, SOCIAL_SKILLS, chrome_roll_bonus, overclock_tier_bonus, slot_capacity, social_penalty
from ruleset.difficulty import STAKES, Difficulty
from ruleset.resolution import Outcome, resolve_roll



class RequestRoll(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: str
    attribute: Literal["body", "reflexes", "tech", "cool", "intellect", "presence"]
    skill: Literal[
        "melee", "athletics", "ranged_combat", "stealth", "piloting",
        "hacking", "engineering", "demolitions", "intimidation", "streetwise",
        "perception", "deduction", "persuasion", "performance",
    ]
    stakes: Literal["low", "normal", "high", "extreme"]
    reason: str


class ApplyCharacterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: str
    health_delta: int = 0
    armor_delta: int = 0
    add_conditions: list[str] = []
    remove_conditions: list[str] = []
    add_inventory: list[str] = []
    remove_inventory: list[str] = []
    # Milestone grants from an 8B model - bounded at the schema so one
    # hallucinated large value can't permanently max a character in a
    # single turn. A whole campaign hands out only a handful of points.
    skill_points_delta: int = Field(0, ge=0, le=3)
    attribute_points_delta: int = Field(0, ge=0, le=1)


ChromeId = Literal[
    "hawkeye_optics", "reflex_wires", "kagerou", "kama_blades", "oni_arms", "lacquer_skin",
    "yomi_jack", "pain_editor", "silk_tongue", "kumo_hand", "neon_ink",
]


class OfferChrome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: str
    item: ChromeId


class UpdateWorld(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: str | None = None
    scene_mood: str | None = None
    add_objectives: list[str] = []
    remove_objectives: list[str] = []


class RememberNPC(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Schema-bounded so one verbose value from an 8B model can't consume a
    # large fraction of the already-small NPC memory context budget on its
    # own - same precedent ApplyCharacterUpdate's skill_points_delta/
    # attribute_points_delta already establishes in this file.
    name: str = Field(..., max_length=100)
    fact: str = Field(..., max_length=200)


def _roll_mods(character, attribute: str, skill: str) -> tuple[int, int]:
    """Attribute and skill modifiers exactly as a roll uses them: chrome bonus and the social penalty included."""
    attribute_mod = modifier(character.attributes.get(attribute, 10))
    skill_mod = character.skills.get(skill, 0) + chrome_roll_bonus(active_chrome(character), skill)
    if skill in SOCIAL_SKILLS:
        skill_mod += social_penalty(character.humanity)
    return attribute_mod, skill_mod


def roll_check(character, attribute: str, skill: str, difficulty: str, overclock_id: str | None = None) -> dict:
    attribute_mod, skill_mod = _roll_mods(character, attribute, skill)
    dc = Difficulty[difficulty.upper()].value
    die = random.randint(1, 10)
    result = {"attribute_mod": attribute_mod, "skill_mod": skill_mod, "dc": dc}
    bonus = 0
    if overclock_id is not None:
        oc = CHROME[overclock_id].overclock
        bonus = oc.bonus + overclock_tier_bonus(character.humanity)
        result.update(overclock=overclock_id, overclock_bonus=bonus)
        if oc.second_die:
            second = random.randint(1, 10)
            result.update(first_die=die, second_die=second)
            die = max(die, second)
    result["die_result"] = die
    result["outcome"] = resolve_roll(die, attribute_mod, skill_mod + bonus, dc).value
    return result


def roll_chance(character, attribute: str, skill: str, difficulty: str) -> int:
    """Percent chance of not failing (a complication counts), from the same maths as roll_check, no overclock."""
    attribute_mod, skill_mod = _roll_mods(character, attribute, skill)
    dc = Difficulty[difficulty.upper()].value
    return 10 * sum(resolve_roll(face, attribute_mod, skill_mod, dc) != Outcome.FAILURE for face in range(1, 11))


def _execute_request_roll(session: Session, tool: RequestRoll) -> dict:
    if tool.player_id not in session.characters:
        raise ValueError(f"unknown player_id: {tool.player_id!r}")
    difficulty = STAKES[tool.stakes].name.lower()
    return roll_check(session.characters[tool.player_id], tool.attribute, tool.skill, difficulty)


POINT_EVERY = 10  # turns


def _execute_apply_character_update(session: Session, tool: ApplyCharacterUpdate) -> dict:
    # "oonna" for oona, "Ada" for ada (test games 2026-12-29): what happened to them was lost.
    if tool.player_id not in session.characters:
        meant = [p for p, c in session.characters.items() if get_close_matches(tool.player_id.lower(), (p.lower(), c.name.lower()), cutoff=0.75)]
        tool = tool.model_copy(update={"player_id": meant[0]}) if len(meant) == 1 else tool
    if tool.player_id not in session.characters:
        raise ValueError(f"unknown player_id: {tool.player_id!r}")
    character = session.characters[tool.player_id]

    character.health = max(0, min(character.max_health, character.health + tool.health_delta))
    character.armor = max(0, character.armor + tool.armor_delta)
    # "Advancement is rare", yet a medic had three points after four turns (test game 2026-12-30): one at a time, with work in between.
    if tool.skill_points_delta and _player_turns(session) - session.last_point >= POINT_EVERY:
        character.unspent_skill_points += 1
        session.last_point = _player_turns(session)
    character.unspent_attribute_points = max(0, character.unspent_attribute_points + tool.attribute_points_delta)

    for condition in tool.add_conditions:
        if condition not in character.conditions:
            character.conditions.append(condition)
    for condition in tool.remove_conditions:
        if condition in character.conditions:
            character.conditions.remove(condition)

    for item in tool.add_inventory:
        character.inventory.append(item)
    for item in tool.remove_inventory:
        if item in character.inventory:
            character.inventory.remove(item)

    return {
        "player_id": tool.player_id,
        "health": character.health,
        "armor": character.armor,
        "unspent_skill_points": character.unspent_skill_points,
        "unspent_attribute_points": character.unspent_attribute_points,
    }


def _execute_update_world(session: Session, tool: UpdateWorld) -> dict:
    # Only a known place, by its own name (soak run 7: "Ikebe Low - Mama Sato's izakaya" after the player walked away).
    place = known_place(tool.location) if tool.location is not None else None
    if place and not own.stays(session, place):
        session.location = place
    if tool.scene_mood is not None:
        session.scene_mood = tool.scene_mood
    from narrator import missing, mysteries  # lazy: it reads the director, which reads this
    for objective in tool.add_objectives:
        if promises._THREAT.search(objective) or promises.HER_SECRET.search(objective) or mysteries.echoes(session, objective) or missing.about(session, objective):
            continue  # "She leans back in her chair" was a goal (test game 2026-12-29)
        if objective not in session.active_objectives and not promises.already(session, objective):
            session.active_objectives.append(objective)
    for objective in tool.remove_objectives:
        if objective in session.active_objectives:
            promises.finish(session, objective)

    return {
        "location": session.location,
        "scene_mood": session.scene_mood,
        "active_objectives": list(session.active_objectives),
    }


def _execute_remember_npc(session: Session, tool: RememberNPC) -> dict:
    if memory.gives_away(session, tool.name, tool.fact):  # 2026-12-28: "is an android in a rented shell", said by nobody
        return {"name": tool.name, "facts": [], "ignored": "a secret nobody told"}
    facts = memory.remember(session, tool.name, memory.own_family(session, tool.name, tool.fact))
    return {"name": tool.name, "facts": [f["text"] for f in facts]}


def _execute_offer_chrome(session: Session, tool: OfferChrome) -> dict:
    if tool.player_id not in session.characters:
        raise ValueError(f"unknown player_id: {tool.player_id!r}")
    character = session.characters[tool.player_id]
    if tool.item in character.chrome:
        raise ValueError(f"{tool.item!r} is already installed")
    if len(character.chrome) >= slot_capacity(character.attributes):
        raise ValueError("no free chrome slot")
    session.pending_chrome_offers[tool.player_id] = tool.item
    return {"offered": tool.item}


# start_combat/end_combat are deliberately absent: real combat state only
# ever starts via a player-sent message (server/dispatch.py -> engine/turns.py,
# with real initiative rolls) - the narrator's own copy of these tools was a
# no-op stub that fired on nearly every turn regardless of instruction
# (a temperature-resistant model bias, not a fixable prompt-wording bug -
# see ROADMAP.md's Phase 3 entry). Removing it from the tool surface it can
# call closes the bug at the root instead of continuing to prompt-tune it.
TOOL_REGISTRY: dict[str, tuple[type[BaseModel], Callable[[Session, BaseModel], dict]]] = {
    "request_roll": (RequestRoll, _execute_request_roll),
    "apply_character_update": (ApplyCharacterUpdate, _execute_apply_character_update),
    "update_world": (UpdateWorld, _execute_update_world),
    "remember_npc": (RememberNPC, _execute_remember_npc),
    "offer_chrome": (OfferChrome, _execute_offer_chrome),
}


def execute_tool(session: Session, tool_name: str, tool_args: dict) -> dict:
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"unknown tool: {tool_name!r}")
    model_cls, executor = TOOL_REGISTRY[tool_name]
    tool = model_cls(**tool_args)
    return executor(session, tool)
