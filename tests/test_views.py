from engine.character import CharacterSheet
from engine.session import Session
from server.views import build_view


def _character(player_id: str, name: str) -> CharacterSheet:
    return CharacterSheet(
        player_id=player_id,
        name=name,
        role="solo",
        lifepath="streetkid",
        attributes={"body": 14},
        health=7,
        max_health=10,
        armor=2,
        conditions=["bleeding"],
        inventory=["stim pack"],
    )


def test_viewer_sees_their_own_full_sheet():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")

    view = build_view(session, "p1")

    assert view["characters"]["p1"] == {
        "player_id": "p1",
        "name": "Rook",
        "role": "solo",
        "lifepath": "streetkid",
        "attributes": {"body": 14},
        "health": 7,
        "max_health": 10,
        "armor": 2,
        "conditions": ["bleeding"],
        "inventory": ["stim pack"],
        "portrait_path": None,
        "skills": {},
        "unspent_skill_points": 0,
        "unspent_attribute_points": 0,
        "humanity": 100,
        "chrome": [],
        "installments_owed": 0,
        "slipping_warned": False,
        "gone_too_far": False,
        "repo_clock": 0,
        "repo_actions": 0,
        "repo_strikes": 0,
        "throttled": None,
        "pending_repo": None,
        "bodiless": False,
        "awake_reached": False,
        "presentation": None, "aim": "",
        "look": {},
        "figure": {},
        "style": {},
        "looks": {},
        "portraits": [],
    }


def test_viewer_sees_a_redacted_view_of_other_players():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.characters["p2"] = _character("p2", "Ghost")

    view = build_view(session, "p1")

    assert view["characters"]["p2"] == {
        "name": "Ghost",
        "role": "solo",
        "health": 7,
        "max_health": 10,
        "armor": 2,
        "conditions": ["bleeding"],
    }
    assert "inventory" not in view["characters"]["p2"]
    assert "attributes" not in view["characters"]["p2"]
    assert "player_id" not in view["characters"]["p2"]


def test_view_includes_shared_session_state():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.characters["p2"] = _character("p2", "Ghost")
    session.turn_order = ["p2", "p1"]
    session.in_combat = True
    session.current_turn_index = 0
    session.log = ["Rook draws a pistol."]

    view = build_view(session, "p1")

    assert view["session_id"] == "s1"
    assert view["in_combat"] is True
    assert view["current_turn"] == "p2"
    assert view["is_your_turn"] is False
    assert view["log"] == ["Rook draws a pistol."]


def test_is_your_turn_true_outside_combat():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")

    view = build_view(session, "p1")

    assert view["current_turn"] is None
    assert view["is_your_turn"] is True


def test_view_includes_world_state():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.location = "Watson district"
    session.scene_mood = "tense"
    session.active_objectives = ["find the fixer"]

    view = build_view(session, "p1")

    assert view["location"] == "Watson district"
    assert view["scene_mood"] == "tense"
    assert view["active_objectives"] == ["find the fixer"]


def test_view_has_a_state_type_discriminator():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")

    view = build_view(session, "p1")

    assert view["type"] == "state"


def test_view_exposes_pending_rolls_to_every_viewer():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.characters["p2"] = _character("p2", "Vex")
    session.pending_rolls["p1"] = {"player_id": "p1", "skill": "stealth", "dc": 16}

    expected = {"p1": {"player_id": "p1", "skill": "stealth", "dc": 16, "overclocks": []}}
    assert build_view(session, "p1")["pending_rolls"] == expected
    assert build_view(session, "p2")["pending_rolls"] == expected


def test_overclocks_on_a_pending_roll_are_only_filled_for_its_owner():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.characters["p2"] = _character("p2", "Vex")
    session.characters["p1"].chrome = ["kagerou"]
    session.pending_rolls["p1"] = {"player_id": "p1", "skill": "stealth", "dc": 12}
    assert [o["id"] for o in build_view(session, "p1")["pending_rolls"]["p1"]["overclocks"]] == ["kagerou"]
    assert build_view(session, "p2")["pending_rolls"]["p1"]["overclocks"] == []


def test_view_exposes_pending_chrome_offers():
    session = Session(session_id="s1")
    session.characters["p1"] = _character("p1", "Rook")
    session.characters["p2"] = _character("p2", "Vex")
    session.pending_chrome_offers["p1"] = "kagerou"
    assert build_view(session, "p1")["pending_chrome_offers"] == {"p1": "kagerou"}
    assert build_view(session, "p2")["pending_chrome_offers"] == {}


def test_view_names_the_art_for_the_current_place():
    session = Session(session_id="s1")
    session.location = "Mama Sato's izakaya"
    assert build_view(session, "p1")["location_art"] == "place-art/mama-satos-izakaya.jpg"
    session.location = None
    assert build_view(session, "p1")["location_art"] is None


def _phone_session():
    from engine.phone import add_contact, post, phone_of
    s = Session(session_id="s1")
    s.characters["p1"] = _character("p1", "Rook")
    s.characters["p2"] = _character("p2", "Vex")
    add_contact(s, "p1", "Jun Arakawa", "fixer")
    add_contact(s, "p2", "Secret Friend", "friend")
    phone_of(s, "p1")["turn"] = 3
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", "hello", 2)
    post(s, "p1", "Jun Arakawa", "me", "hi", 2)
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", None, 3)
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", "later", 5)
    post(s, "p2", "Secret Friend", "Secret Friend", "psst", 0)
    return s


def test_viewer_sees_own_phone_only():
    view = build_view(_phone_session(), "p1")["phone"]
    assert [c["name"] for c in view["contacts"]] == ["Jun Arakawa"]
    assert "Secret Friend" not in view["threads"]
    jun = view["contacts"][0]
    assert jun["role"] == "fixer" and jun["trust"] == 2 and isinstance(jun["trust"], int) and jun["unread"] == 1
    assert jun["portrait"] == "character-art/jun-arakawa.jpg"


def test_undelivered_messages_are_hidden_but_typing_shows():
    view = build_view(_phone_session(), "p1")["phone"]
    assert view["threads"]["Jun Arakawa"] == [
        {"sender": "Jun Arakawa", "text": "hello", "turn": 3},
        {"sender": "me", "text": "hi", "turn": 3},
    ]
    assert view["typing"] == ["Jun Arakawa"]


def test_no_phone_gets_empty_phone_and_none_is_created():
    s = Session(session_id="s1")
    s.characters["p1"] = _character("p1", "Rook")
    assert build_view(s, "p1")["phone"] == {"contacts": [], "threads": {}, "typing": []}
    assert s.phone == {}


def test_portrait_null_for_unknown_npc():
    from engine.phone import add_contact
    s = Session(session_id="s1")
    add_contact(s, "p1", "Nobody Atall", "stranger")
    assert build_view(s, "p1")["phone"]["contacts"][0]["portrait"] is None


def test_thread_is_ordered_by_delivery_turn():
    from engine.phone import add_contact, post, phone_of
    s = Session(session_id="s1")
    s.characters["p1"] = _character("p1", "Rook")
    add_contact(s, "p1", "Jun Arakawa", "fixer")
    p = phone_of(s, "p1")
    p["turn"] = 1
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", "reply", 4)
    p["turn"] = 2
    post(s, "p1", "Jun Arakawa", "Jun Arakawa", "engine text", 2)
    p["turn"] = 4
    texts = [m["text"] for m in build_view(s, "p1")["phone"]["threads"]["Jun Arakawa"]]
    assert texts == ["engine text", "reply"]


def test_the_view_lists_every_image_in_the_session():
    # Playthrough 2026-11-07: the gallery showed 3 of 6 images, built from only the last 50 log lines.
    from engine.session import Session
    from server.views import build_view
    s = Session(session_id="s")
    s.log = ["[image: images/s/1.png]"] + ["filler"] * 60 + ["[image: images/s/2.png]"]
    assert build_view(s, "p1")["images"] == ["images/s/1.png", "images/s/2.png"]


def test_view_shows_shown_pressure_clocks_only():
    from tests.test_referee import _session
    s = _session()
    s.clocks = {"kuze-ikebe": {"filled": 3, "night": 1, "rest_until": 0}}
    pressure = build_view(s, "p1")["pressure"]
    assert [(c["name"], c["filled"], c["size"]) for c in pressure] == [
        ("Ōgane crackdown on the Docks", 0, 6), ("Kuze-gumi squeeze on Ikebe Low", 3, 6)]


def test_the_story_can_be_read_back_and_notes_stay_home():
    """Three to five turns were all a player could see (live, 2027-01-02)."""
    from server.views import story_lines
    log = [line for i in range(40) for line in (f"p1: > turn {i}", "Rain.", "[moment prompt: x]", "[remember_npc: {'facts': ['a secret']}]", "[referee: x]", "[moment: a.jpg]", "[felt: She trusts you more.]")]
    shown = story_lines(log)
    assert shown[0] == "p1: > turn 0" and len(shown) == 160 and not any("secret" in l or "prompt" in l for l in shown)
    lengths = [len(story_lines(["Rain."] * n)) for n in range(390, 410)]
    assert lengths[9] == 399 and lengths[10] == 300 and max(lengths) < 401
