"""Character-creation point-buy rules, shared by the server and the creator tool.

Standard library only (the creator page imports this without pydantic/numpy).
"""

from ruleset.attributes import Attribute, modifier
from ruleset.roles import ROLES
from ruleset.skills import SKILLS, STARTING_SKILL_POINTS, skill_cap

ATTRIBUTE_BASE_SCORE = 10
ATTRIBUTE_BUDGET = 12
ATTRIBUTE_MIN = 6
ATTRIBUTE_MAX = 14
# Post-creation (milestone) growth may push one step past the chargen
# ceiling - otherwise an attribute point-bought to 14 is dead currency a
# milestone point can never be spent on. See the attribute point-buy
# design spec's "Post-creation growth" section.
ATTRIBUTE_MILESTONE_MAX = 16

bonus = modifier

PRESETS: dict[str, dict] = {
    "solo": {
        "attributes": {"body": 14, "reflexes": 14, "cool": 12, "intellect": 12, "tech": 9, "presence": 12},
        "skills": {"ranged_combat": 3, "melee": 2, "athletics": 1, "perception": 2},
    },
    "netrunner": {
        "attributes": {"tech": 14, "intellect": 14, "reflexes": 12, "cool": 12, "body": 9, "presence": 12},
        "skills": {"hacking": 4, "deduction": 2, "stealth": 2},
    },
    "techie": {
        "attributes": {"tech": 14, "intellect": 14, "body": 12, "reflexes": 12, "cool": 12, "presence": 9},
        "skills": {"engineering": 4, "demolitions": 2, "perception": 2},
    },
    "fixer": {
        "attributes": {"presence": 14, "cool": 14, "intellect": 12, "reflexes": 12, "tech": 12, "body": 9},
        "skills": {"persuasion": 4, "streetwise": 2, "intimidation": 2},
    },
}


def starting_attributes(role: str | None) -> dict[str, int]:
    starting = {attr.value: ATTRIBUTE_BASE_SCORE for attr in Attribute}
    if role in ROLES:
        starting[ROLES[role].primary_attribute.value] = ATTRIBUTE_BASE_SCORE + 1
    return starting


def finalize_attributes(role: str | None, attributes) -> dict[str, int]:
    if not isinstance(attributes, dict):
        raise ValueError(f"attributes must be a dict, got {type(attributes).__name__}")
    starting = starting_attributes(role)

    finalized = dict(starting)
    spent = 0
    for name, score in attributes.items():
        if name not in starting:
            raise ValueError(f"unknown attribute: {name!r}")
        if not isinstance(score, int) or isinstance(score, bool):
            raise ValueError(f"attribute {name!r} score {score!r} must be an int")
        if score < ATTRIBUTE_MIN or score > ATTRIBUTE_MAX:
            raise ValueError(
                f"attribute {name!r} score {score} must be between {ATTRIBUTE_MIN} and {ATTRIBUTE_MAX}"
            )
        finalized[name] = score
        spent += score - starting[name]

    if spent > ATTRIBUTE_BUDGET:
        raise ValueError(f"attribute points spent ({spent}) exceed the budget ({ATTRIBUTE_BUDGET})")
    return finalized


def skill_rank_cap(skill_name: str, attributes: dict[str, int]) -> int:
    governing = SKILLS[skill_name].governing_attribute.value
    return skill_cap(attributes.get(governing, 10))


def finalize_skills(skills, attributes: dict[str, int]) -> tuple[dict[str, int], int]:
    """Return (ranks > 0 only, unspent points)."""
    if not isinstance(skills, dict):
        raise ValueError(f"skills must be a dict, got {type(skills).__name__}")
    # Type-check every rank before summing - sum() itself throws an
    # unhandled TypeError on a string/list rank, which would bypass this
    # function's ValueError-at-the-boundary convention entirely.
    for skill_name, rank in skills.items():
        if skill_name not in SKILLS:
            raise ValueError(f"unknown skill: {skill_name!r}")
        # bool is a subclass of int (isinstance(True, int) is True) - excluded
        # explicitly so True/False can't slip through as 1/0.
        if not isinstance(rank, int) or isinstance(rank, bool):
            raise ValueError(f"skill {skill_name!r} rank {rank!r} must be an int")
    spent = sum(skills.values())
    if spent > STARTING_SKILL_POINTS:
        raise ValueError(
            f"skill points spent ({spent}) exceed the starting budget ({STARTING_SKILL_POINTS})"
        )
    for skill_name, rank in skills.items():
        if rank < 0:
            raise ValueError(f"skill {skill_name!r} rank {rank} cannot be negative")
        cap = skill_rank_cap(skill_name, attributes)
        if rank > cap:
            raise ValueError(f"skill {skill_name!r} rank {rank} exceeds cap {cap}")
    # Never trust the client to report its own leftover budget - the server
    # is the one place total spent is actually verified, so it's also the
    # only place that gets to decide what's left over.
    # Drop dead 0-rank entries (e.g. a pre-join +/- that nets back to 0) so
    # they don't persist forever - CharacterSheetOverlay's "None trained."
    # fallback checks len(character.skills) == 0 and would never see it again.
    return {name: rank for name, rank in skills.items() if rank > 0}, STARTING_SKILL_POINTS - spent


def page_rules() -> dict:
    return {
        "attributes": [a.value for a in Attribute],
        "skills": [
            {"id": k, "name": s.name, "attribute": s.governing_attribute.value} for k, s in SKILLS.items()
        ],
        "budget": ATTRIBUTE_BUDGET,
        "skill_budget": STARTING_SKILL_POINTS,
        "base": ATTRIBUTE_BASE_SCORE,
        "min": ATTRIBUTE_MIN,
        "max": ATTRIBUTE_MAX,
        "growth_max": ATTRIBUTE_MILESTONE_MAX,
        "presets": PRESETS,
        "primary": {k: r.primary_attribute.value for k, r in ROLES.items()},
    }
