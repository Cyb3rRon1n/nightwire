from dataclasses import fields

import pytest

from engine.character import CharacterSheet
from engine.session import Session
from server.dispatch import _JOIN_CHARACTER_FIELDS, handle_message


def test_join_allowlist_covers_every_client_settable_charactersheet_field():
    # If a new CharacterSheet field is added that should be client-settable at
    # join, it must be added to _JOIN_CHARACTER_FIELDS too - otherwise it's
    # silently dropped and reads as its default. Server-owned fields stay out.
    server_owned = {
        "health", "max_health", "armor", "conditions", "inventory",
        "portrait_path", "unspent_attribute_points",
        "humanity", "chrome", "installments_owed", "slipping_warned", "gone_too_far",
        "repo_clock", "repo_actions", "repo_strikes", "throttled", "pending_repo",
        "bodiless", "awake_reached", "look", "portraits", "figure", "style", "looks",
    }
    all_fields = {f.name for f in fields(CharacterSheet)}
    assert _JOIN_CHARACTER_FIELDS | server_owned == all_fields
    assert not (_JOIN_CHARACTER_FIELDS & server_owned)


def test_join_creates_a_character_and_adds_it_to_turn_order():
    session = Session(session_id="s1")
    message = {
        "type": "join",
        "character": {
            "player_id": "p1",
            "name": "Rook",
            "role": "solo",
            "lifepath": "streetkid",
        },
    }

    handle_message(session, message, "p1")

    assert session.characters["p1"].name == "Rook"
    assert "p1" in session.turn_order


def test_join_reconnect_does_not_reset_live_state():
    session = Session(session_id="s1")
    join_message = {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }
    handle_message(session, join_message, "p1")
    session.characters["p1"].health = 3

    handle_message(session, join_message, "p1")

    assert session.characters["p1"].health == 3


def test_roll_initiative_locks_combat_once_the_whole_roster_has_rolled():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p2", "name": "Ghost", "role": "netrunner", "lifepath": "corpo"},
    }, "p2")

    handle_message(session, {"type": "roll_initiative"}, "p1")
    assert session.in_combat is False  # p2 hasn't rolled yet

    handle_message(session, {"type": "roll_initiative"}, "p2")
    assert session.in_combat is True
    assert set(session.turn_order) == {"p1", "p2"}
    assert any(line.startswith("[initiative: Rook rolled") for line in session.log)
    assert any(line.startswith("[initiative: Ghost rolled") for line in session.log)


def test_roll_initiative_for_unjoined_player_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown player_id"):
        handle_message(session, {"type": "roll_initiative"}, "p1")


def test_advance_turn_cycles_the_order():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p2", "name": "Ghost", "role": "netrunner", "lifepath": "corpo"},
    }, "p2")
    handle_message(session, {"type": "roll_initiative"}, "p1")
    handle_message(session, {"type": "roll_initiative"}, "p2")

    handle_message(session, {"type": "advance_turn"}, "p1")

    assert session.current_turn_index == 1


def test_end_combat_restores_pre_combat_order():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    handle_message(session, {"type": "roll_initiative"}, "p1")

    handle_message(session, {"type": "end_combat"}, "p1")

    assert session.in_combat is False


def test_unknown_message_type_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown message type"):
        handle_message(session, {"type": "nonsense"}, "p1")


def test_missing_type_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="missing 'type'"):
        handle_message(session, {}, "p1")


def test_join_missing_character_field_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="missing 'character'"):
        handle_message(session, {"type": "join"}, "p1")


def test_join_with_no_attributes_field_uses_base_scores_and_role_bonus():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")

    assert session.characters["p1"].attributes == {
        "body": 10, "reflexes": 11, "tech": 10, "cool": 10, "intellect": 10, "presence": 10,
    }


def test_join_role_bonus_only_applies_to_the_selected_roles_primary_attribute():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Ghost", "role": "netrunner", "lifepath": "corpo"},
    }, "p1")

    attributes = session.characters["p1"].attributes
    assert attributes["tech"] == 11
    assert attributes["reflexes"] == 10


def test_join_refuses_an_unknown_role_or_lifepath_or_no_name():
    # Dry run 2026-11-06: an empty join form made a nameless character. New characters need the basics.
    for bad, message in (({"role": "diplomat"}, "role"), ({"lifepath": "spacer"}, "lifepath"), ({"name": " "}, "name")):
        session = Session(session_id="s1")
        character = {"player_id": "p1", "name": "Zeta", "role": "solo", "lifepath": "nomad", **bad}
        with pytest.raises(ValueError, match=message):
            handle_message(session, {"type": "join", "character": character}, "p1")


def test_join_accepts_a_valid_attribute_allocation():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "attributes": {"reflexes": 14, "tech": 12},  # (14-11) + (12-10) = 5 <= budget of 12
        },
    }, "p1")

    assert session.characters["p1"].attributes == {
        "body": 10, "reflexes": 14, "tech": 12, "cool": 10, "intellect": 10, "presence": 10,
    }


def test_join_rejects_an_attribute_allocation_over_budget():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="exceed the budget"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"reflexes": 14, "tech": 14, "cool": 14, "intellect": 14},  # 3+4+4+4 = 15 > 12
            },
        }, "p1")


def test_join_rejects_an_attribute_score_below_the_minimum():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="between 6 and 14"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"body": 5},
            },
        }, "p1")


def test_join_rejects_an_attribute_score_above_the_maximum():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="between 6 and 14"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"reflexes": 15},
            },
        }, "p1")


def test_join_rejects_an_unknown_attribute_name():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown attribute"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"luck": 10},
            },
        }, "p1")


def test_join_rejects_a_non_dict_attributes_value():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="attributes must be a dict"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": "not-a-dict",
            },
        }, "p1")


def test_join_rejects_a_float_attribute_score():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="must be an int"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"body": 12.5},
            },
        }, "p1")


def test_join_rejects_a_string_attribute_score():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="must be an int"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"body": "12"},
            },
        }, "p1")


def test_join_skill_cap_reflects_a_raised_attribute():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "attributes": {"body": 14},  # modifier(14) == 2, cap == min(5, 2+3) == 5
            "skills": {"melee": 5},  # governed by body - was uniformly capped at 3 before this feature
        },
    }, "p1")

    character = session.characters["p1"]
    assert character.attributes["body"] == 14
    assert character.skills == {"melee": 5}


def test_join_ignores_client_supplied_server_owned_fields():
    # A join payload only sets identity + the two finalized allocations.
    # Without the allowlist a client could bank 999 attribute points (or
    # 9999 HP) straight through CharacterSheet(**character_data).
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "unspent_attribute_points": 999,
            "unspent_skill_points": 999,
            "health": 9999,
            "armor": 500,
        },
    }, "p1")

    character = session.characters["p1"]
    assert character.unspent_attribute_points == 0
    assert character.unspent_skill_points == 8  # server-computed, full budget unspent
    assert character.health == 100
    assert character.armor == 0


def test_join_accepts_an_exact_budget_attribute_allocation():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            # solo primary is reflexes (starts 11): +3 +4 +3 +2 = 12, exactly the budget
            "attributes": {"reflexes": 14, "tech": 14, "cool": 13, "intellect": 12},
        },
    }, "p1")

    assert session.characters["p1"].attributes == {
        "body": 10, "reflexes": 14, "tech": 14, "cool": 13, "intellect": 12, "presence": 10,
    }


def test_join_attribute_allocation_refunds_budget_for_lowered_scores():
    # Flat-cost dump-stat: lowering an attribute below its starting value
    # refunds budget - the CP2077-style mechanic the whole design rests on.
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            # reflexes +3, tech +4, cool +4, intellect +2, body -4 refund => 9 net.
            # Without the refund the gross spend is 13, over the 12 budget - so this
            # payload only passes *because* lowering body refunds those 4 points.
            "attributes": {"reflexes": 14, "tech": 14, "cool": 14, "intellect": 12, "body": 6},
        },
    }, "p1")

    assert session.characters["p1"].attributes == {
        "body": 6, "reflexes": 14, "tech": 14, "cool": 14, "intellect": 12, "presence": 10,
    }


def test_join_rejects_a_boolean_attribute_score():
    # bool is an int subclass - True must not slip through as 1.
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="must be an int"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "attributes": {"body": True},
            },
        }, "p1")


def test_join_accepts_a_valid_starting_skill_allocation():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "skills": {"stealth": 2, "hacking": 1},
        },
    }, "p1")

    character = session.characters["p1"]
    assert character.skills == {"stealth": 2, "hacking": 1}
    assert character.unspent_skill_points == 5  # 8 - 3 spent


def test_join_rejects_a_starting_allocation_over_budget():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="exceed the starting budget"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"melee": 3, "athletics": 3, "stealth": 3},  # 9 > budget of 8
            },
        }, "p1")


def test_join_rejects_a_starting_allocation_over_the_governing_attribute_cap():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="exceeds cap"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"melee": 4},  # attribute defaults to 10 -> cap 3, 4 > 3
            },
        }, "p1")


def test_join_rejects_an_unknown_skill_name():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown skill"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"lockpicking": 1},
            },
        }, "p1")


def test_join_rejects_a_negative_skill_rank():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="cannot be negative"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"stealth": -1},
            },
        }, "p1")


def test_join_rejects_a_float_skill_rank():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="must be an int"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"stealth": 2.5},
            },
        }, "p1")


def test_join_rejects_a_string_skill_rank():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="must be an int"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": {"stealth": "2"},
            },
        }, "p1")


def test_join_rejects_a_non_dict_skills_value():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="skills must be a dict"):
        handle_message(session, {
            "type": "join",
            "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "skills": ["stealth"],
            },
        }, "p1")


def test_join_drops_zero_rank_skill_entries():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "skills": {"melee": 0, "hacking": 2},
        },
    }, "p1")

    assert session.characters["p1"].skills == {"hacking": 2}


def test_join_with_no_skills_field_leaves_the_full_budget_unspent():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")

    assert session.characters["p1"].skills == {}
    assert session.characters["p1"].unspent_skill_points == 8


def test_allocate_skill_points_increases_rank_and_decreases_unspent():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")

    handle_message(session, {"type": "allocate_skill_points", "skill": "hacking", "amount": 2}, "p1")

    character = session.characters["p1"]
    assert character.skills["hacking"] == 2
    assert character.unspent_skill_points == 6


def test_allocate_skill_points_rejects_insufficient_points():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "skills": {"hacking": 3, "engineering": 3, "melee": 2},
        },
    }, "p1")
    # all 8 points already spent, 0 unspent left

    with pytest.raises(ValueError, match="insufficient skill points"):
        handle_message(session, {"type": "allocate_skill_points", "skill": "stealth", "amount": 1}, "p1")


def test_allocate_skill_points_rejects_exceeding_the_governing_attribute_cap():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "skills": {"hacking": 3},
        },
    }, "p1")
    # hacking is already at its cap of 3 (attribute defaults to 10)

    with pytest.raises(ValueError, match="would exceed cap"):
        handle_message(session, {"type": "allocate_skill_points", "skill": "hacking", "amount": 1}, "p1")


def test_allocate_skill_points_rejects_an_unknown_skill():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")

    with pytest.raises(ValueError, match="unknown skill"):
        handle_message(session, {"type": "allocate_skill_points", "skill": "lockpicking", "amount": 1}, "p1")


def test_allocate_skill_points_for_unjoined_player_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown player_id"):
        handle_message(session, {"type": "allocate_skill_points", "skill": "hacking", "amount": 1}, "ghost")


def test_allocate_attribute_points_increases_score_and_decreases_unspent():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    session.characters["p1"].unspent_attribute_points = 3

    handle_message(session, {"type": "allocate_attribute_points", "attribute": "tech", "amount": 2}, "p1")

    character = session.characters["p1"]
    assert character.attributes["tech"] == 12
    assert character.unspent_attribute_points == 1


def test_allocate_attribute_points_rejects_insufficient_points():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    # unspent_attribute_points defaults to 0

    with pytest.raises(ValueError, match="insufficient attribute points"):
        handle_message(session, {"type": "allocate_attribute_points", "attribute": "tech", "amount": 1}, "p1")


def test_allocate_attribute_points_can_push_one_step_past_the_chargen_ceiling():
    # A milestone point on an attribute point-bought to the chargen max (14)
    # must not be dead currency - it can reach ATTRIBUTE_MILESTONE_MAX (16).
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "attributes": {"tech": 14},
        },
    }, "p1")
    session.characters["p1"].unspent_attribute_points = 2

    handle_message(session, {"type": "allocate_attribute_points", "attribute": "tech", "amount": 2}, "p1")

    assert session.characters["p1"].attributes["tech"] == 16


def test_allocate_attribute_points_rejects_exceeding_the_milestone_maximum():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "attributes": {"tech": 14},
        },
    }, "p1")
    session.characters["p1"].attributes["tech"] = 16  # already at the milestone ceiling
    session.characters["p1"].unspent_attribute_points = 1

    with pytest.raises(ValueError, match="would exceed the maximum"):
        handle_message(session, {"type": "allocate_attribute_points", "attribute": "tech", "amount": 1}, "p1")


def test_allocate_attribute_points_rejects_an_unknown_attribute():
    session = Session(session_id="s1")
    handle_message(session, {
        "type": "join",
        "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
    }, "p1")
    session.characters["p1"].unspent_attribute_points = 1

    with pytest.raises(ValueError, match="unknown attribute"):
        handle_message(session, {"type": "allocate_attribute_points", "attribute": "luck", "amount": 1}, "p1")


def test_allocate_attribute_points_for_unjoined_player_raises_value_error():
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="unknown player_id"):
        handle_message(session, {"type": "allocate_attribute_points", "attribute": "tech", "amount": 1}, "ghost")


def _chrome_session(humanity=100):
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}}, "p1")
    session.characters["p1"].humanity = humanity
    return session


def test_join_with_starting_chrome_installs_it():
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
        "starting_chrome": "hawkeye_optics"}}, "p1")
    c = session.characters["p1"]
    assert c.chrome == ["hawkeye_optics"]
    assert c.humanity == 97
    assert c.installments_owed == 2


def test_join_with_non_string_starting_chrome_raises():
    session = Session(session_id="s1")
    for bad in (["kagerou"], {"a": 1}, 5):
        with pytest.raises(ValueError):
            handle_message(session, {"type": "join", "character": {
                "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
                "starting_chrome": bad}}, "p1")
    assert "p1" not in session.characters


def test_join_twice_with_starting_chrome_installs_once():
    session = Session(session_id="s1")
    msg = {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
        "starting_chrome": "hawkeye_optics"}}
    handle_message(session, msg, "p1")
    handle_message(session, msg, "p1")
    assert session.characters["p1"].chrome == ["hawkeye_optics"]
    assert session.characters["p1"].humanity == 97


def test_join_with_unknown_starting_chrome_raises():
    session = Session(session_id="s1")
    with pytest.raises(ValueError):
        handle_message(session, {"type": "join", "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
            "starting_chrome": "nope"}}, "p1")
    assert "p1" not in session.characters


def test_join_ignores_client_sent_chrome_state():
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid",
        "humanity": 5, "chrome": ["kagerou"], "installments_owed": 9}}, "p1")
    c = session.characters["p1"]
    assert (c.humanity, c.chrome, c.installments_owed) == (100, [], 0)


def test_accept_chrome_installs_clears_offer_and_logs():
    session = _chrome_session()
    session.pending_chrome_offers["p1"] = "kagerou"
    handle_message(session, {"type": "accept_chrome"}, "p1")
    assert "kagerou" in session.characters["p1"].chrome
    assert session.pending_chrome_offers == {}
    assert "[chrome installed: Rook — Kagerou]" in session.log


def test_accept_chrome_without_offer_raises():
    with pytest.raises(ValueError, match="no chrome offer"):
        handle_message(_chrome_session(), {"type": "accept_chrome"}, "p1")


def test_decline_chrome_clears_offer():
    session = _chrome_session()
    session.pending_chrome_offers["p1"] = "kagerou"
    handle_message(session, {"type": "decline_chrome"}, "p1")
    assert session.pending_chrome_offers == {}
    with pytest.raises(ValueError, match="no chrome offer"):
        handle_message(session, {"type": "decline_chrome"}, "p1")


def test_remove_chrome_removes_and_logs():
    session = _chrome_session()
    session.pending_chrome_offers["p1"] = "hawkeye_optics"
    handle_message(session, {"type": "accept_chrome"}, "p1")
    handle_message(session, {"type": "remove_chrome", "item": "hawkeye_optics"}, "p1")
    assert session.characters["p1"].chrome == []
    assert "[chrome removed: Rook — Hawkeye optics]" in session.log


def test_remove_chrome_not_installed_raises():
    with pytest.raises(ValueError):
        handle_message(_chrome_session(), {"type": "remove_chrome", "item": "kagerou"}, "p1")


def test_accept_chrome_confrontation_events_go_to_pending_world_events():
    session = _chrome_session(humanity=45)
    session.pending_chrome_offers["p1"] = "kagerou"
    handle_message(session, {"type": "accept_chrome"}, "p1")
    assert session.pending_world_events


def test_tsukumogami_join_starts_at_20_selfhood_with_shell_lease():
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Hachi", "role": "fixer", "lifepath": "tsukumogami",
        "starting_chrome": "hawkeye_optics"}}, "p1")
    c = session.characters["p1"]
    assert c.humanity == 20
    assert c.installments_owed == 4 + 2
    assert c.chrome == ["hawkeye_optics"]
    assert session.pending_world_events == []


def test_tsukumogami_rejoin_does_not_reapply_the_lease():
    session = Session(session_id="s1")
    msg = {"type": "join", "character": {"player_id": "p1", "name": "Hachi", "role": "fixer", "lifepath": "tsukumogami"}}
    handle_message(session, msg, "p1")
    session.characters["p1"].humanity = 35
    handle_message(session, msg, "p1")
    assert session.characters["p1"].installments_owed == 4


def test_join_accepts_and_stores_presentation():
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid", "presentation": "feminine"}}, "p1")
    assert session.characters["p1"].presentation == "feminine"


def test_join_without_presentation_is_none():
    session = Session(session_id="s1")
    handle_message(session, {"type": "join", "character": {
        "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}}, "p1")
    assert session.characters["p1"].presentation is None


@pytest.mark.parametrize("bad", ["robot", 5, ["feminine"]])
def test_join_rejects_unknown_presentation(bad):
    session = Session(session_id="s1")
    with pytest.raises(ValueError, match="presentation must be"):
        handle_message(session, {"type": "join", "character": {
            "player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid", "presentation": bad}}, "p1")


def test_join_gives_a_new_character_saeko_and_jun_once():
    session = Session(session_id="s1")
    msg = {"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}}
    handle_message(session, msg, "p1")
    handle_message(session, msg, "p1")
    contacts = session.phone["p1"]["contacts"]
    assert contacts["Saeko Kirigaya"]["role"] == "creditor" and contacts["Saeko Kirigaya"]["pace"] == -1
    assert contacts["Jun Arakawa"]["role"] == "fixer"
    assert len(contacts) == 2


def test_read_marks_a_thread_read():
    from engine.phone import add_contact, phone_of, post, unread
    s = Session(session_id="s1")
    add_contact(s, "p1", "Jun Arakawa", "fixer")
    phone_of(s, "p1")["turn"] = 2
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", "hello", 1)
    assert unread(s, "p1") == {"Jun Arakawa": 1}
    handle_message(s, {"type": "read", "contact": "Jun Arakawa"}, "p1")
    assert unread(s, "p1") == {}


def test_read_unknown_contact_is_an_error():
    s = Session(session_id="s1")
    with pytest.raises(ValueError):
        handle_message(s, {"type": "read", "contact": "Ghost"}, "p1")


def test_join_backfills_starting_contacts_for_a_session_without_a_phone():
    from engine.phone import phone_of
    session = Session(session_id="s1")
    join_message = {"type": "join",
                    "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}}
    handle_message(session, join_message, "p1")
    session.phone.clear()  # a saved session from before the phone existed

    handle_message(session, join_message, "p1")

    assert {"Saeko Kirigaya", "Jun Arakawa"} <= set(phone_of(session, "p1")["contacts"])
