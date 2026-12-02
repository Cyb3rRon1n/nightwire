import json

import pytest

from ruleset.chargen import PRESETS, finalize_attributes, finalize_skills, page_rules, starting_attributes
from ruleset.roles import ROLES
from ruleset.skills import STARTING_SKILL_POINTS

SOLO = {"body": 14, "reflexes": 14, "cool": 12, "intellect": 12, "tech": 9, "presence": 12}


def test_budget_and_bounds():
    assert finalize_attributes("solo", SOLO) == SOLO
    with pytest.raises(ValueError, match="exceed the budget"):
        finalize_attributes("solo", {**SOLO, "presence": 13})
    with pytest.raises(ValueError, match="between 6 and 14"):
        finalize_attributes("solo", {"body": 5})
    with pytest.raises(ValueError, match="unknown attribute"):
        finalize_attributes("solo", {"luck": 10})
    with pytest.raises(ValueError, match="must be an int"):
        finalize_attributes("solo", {"body": True})


def test_lowering_refunds():
    finalize_attributes("netrunner", {"body": 6, "tech": 14, "intellect": 14, "cool": 13})


def test_skills_capped_by_stat():
    assert finalize_skills({"hacking": 5}, {"tech": 14}) == ({"hacking": 5}, 3)
    with pytest.raises(ValueError, match="exceeds cap 4"):
        finalize_skills({"hacking": 5}, {"tech": 12})
    with pytest.raises(ValueError, match="exceed the starting budget"):
        finalize_skills({"melee": 5, "athletics": 4}, {"body": 14})
    assert finalize_skills({"melee": 0}, {"body": 10}) == ({}, 8)


def test_presets_spend_exactly_the_budgets():
    for role in ROLES:
        p = PRESETS[role]
        attrs = finalize_attributes(role, p["attributes"])
        base = starting_attributes(role)
        assert sum(attrs[a] - base[a] for a in attrs) == 12
        skills, unspent = finalize_skills(p["skills"], attrs)
        assert unspent == 0 and sum(skills.values()) == STARTING_SKILL_POINTS


def test_page_rules_is_json():
    json.dumps(page_rules())
    assert page_rules()["primary"]["fixer"] == "presence"
