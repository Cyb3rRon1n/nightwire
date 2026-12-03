import json
import os

import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore, SessionStoreUnwritable
from engine.session import Session


def test_store_creates_the_directory_if_missing(tmp_path):
    store_dir = tmp_path / "sessions"
    JSONFileSessionStore(store_dir)
    assert store_dir.is_dir()


def test_save_then_load_round_trips_a_session_with_a_character(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="test-session")
    session.characters["p1"] = CharacterSheet(
        player_id="p1",
        name="Rook",
        role="solo",
        lifepath="streetkid",
        attributes={"body": 14, "reflexes": 12},
        health=7,
        max_health=10,
        armor=2,
        conditions=["bleeding"],
        inventory=["stim pack"],
        portrait_path="sessions/portraits/test-session/p1.png",
        skills={"stealth": 3, "hacking": 2},
        unspent_skill_points=1,
        unspent_attribute_points=2,
    )
    session.turn_order = ["p1"]
    session.current_turn_index = 0
    session.in_combat = True
    session.pre_combat_turn_order = ["p1"]
    session.log = ["Rook draws a pistol."]
    session.location = "Night City - Watson district"
    session.scene_mood = "tense"
    session.active_objectives = ["find the fixer", "avoid corpo patrols"]
    session.speaker_voices["Jax"] = "am_adam"
    session.pending_initiative["p2"] = 8
    session.last_turn_had_image = True
    session.narrative_summary = "The party met a fixer and agreed to a job."
    session.narrative_summary_line_count = 14
    session.npc_memory["Jax"] = ["offered the party a job", "runs a noodle stand in Watson"]

    store.save(session)
    loaded = store.load("test-session")

    assert loaded is not None
    assert loaded.session_id == "test-session"
    assert loaded.turn_order == ["p1"]
    assert loaded.in_combat is True
    assert loaded.pre_combat_turn_order == ["p1"]
    assert loaded.log == ["Rook draws a pistol."]
    assert loaded.location == "Night City - Watson district"
    assert loaded.scene_mood == "tense"
    assert loaded.active_objectives == ["find the fixer", "avoid corpo patrols"]
    assert loaded.speaker_voices == {"Jax": "am_adam"}
    assert loaded.pending_initiative == {"p2": 8}
    assert loaded.last_turn_had_image is True
    assert loaded.narrative_summary == "The party met a fixer and agreed to a job."
    assert loaded.narrative_summary_line_count == 14
    assert loaded.npc_memory == {"Jax": ["offered the party a job", "runs a noodle stand in Watson"]}
    loaded_character = loaded.characters["p1"]
    assert loaded_character.name == "Rook"
    assert loaded_character.role == "solo"
    assert loaded_character.lifepath == "streetkid"
    assert loaded_character.attributes == {"body": 14, "reflexes": 12}
    assert loaded_character.health == 7
    assert loaded_character.max_health == 10
    assert loaded_character.armor == 2
    assert loaded_character.conditions == ["bleeding"]
    assert loaded_character.portrait_path == "sessions/portraits/test-session/p1.png"
    assert loaded_character.inventory == ["stim pack"]
    assert loaded_character.skills == {"stealth": 3, "hacking": 2}
    assert loaded_character.unspent_skill_points == 1
    assert loaded_character.unspent_attribute_points == 2


def test_load_defaults_character_skills_when_missing_from_an_older_character_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid")
    from dataclasses import asdict

    session_data = asdict(session)
    del session_data["characters"]["p1"]["skills"]
    del session_data["characters"]["p1"]["unspent_skill_points"]
    del session_data["characters"]["p1"]["unspent_attribute_points"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(session_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.characters["p1"].skills == {}
    assert loaded.characters["p1"].unspent_skill_points == 0
    assert loaded.characters["p1"].unspent_attribute_points == 0


def test_load_returns_none_for_a_session_id_with_no_saved_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    assert store.load("never-saved") is None


def test_load_defaults_speaker_voices_when_missing_from_a_pre_phase6_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    # Simulate a session file saved before speaker_voices existed: write the
    # same shape save() would produce, minus that key.
    from dataclasses import asdict

    legacy_data = asdict(session)
    del legacy_data["speaker_voices"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(legacy_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.speaker_voices == {}


def test_load_defaults_pending_initiative_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    from dataclasses import asdict

    legacy_data = asdict(session)
    del legacy_data["pending_initiative"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(legacy_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.pending_initiative == {}


def test_load_defaults_last_turn_had_image_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    from dataclasses import asdict

    legacy_data = asdict(session)
    del legacy_data["last_turn_had_image"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(legacy_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.last_turn_had_image is False


def test_construction_raises_on_an_unwritable_existing_directory(tmp_path):
    readonly_dir = tmp_path / "readonly"
    readonly_dir.mkdir()
    readonly_dir.chmod(0o500)
    try:
        if os.access(readonly_dir, os.W_OK):
            pytest.skip("running as a user that can write read-only directories (e.g. root)")
        with pytest.raises(SessionStoreUnwritable):
            JSONFileSessionStore(readonly_dir)
    finally:
        readonly_dir.chmod(0o700)


def test_construction_raises_when_parent_directory_blocks_creation(tmp_path):
    readonly_parent = tmp_path / "readonly_parent"
    readonly_parent.mkdir()
    readonly_parent.chmod(0o500)
    try:
        if os.access(readonly_parent, os.W_OK):
            pytest.skip("running as a user that can write read-only directories (e.g. root)")
        with pytest.raises(SessionStoreUnwritable):
            JSONFileSessionStore(readonly_parent / "sessions")
    finally:
        readonly_parent.chmod(0o700)


def test_save_rejects_a_path_traversal_session_id(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="../../escaped")
    with pytest.raises(ValueError):
        store.save(session)


def test_load_rejects_a_path_traversal_session_id(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    with pytest.raises(ValueError):
        store.load("../../escaped")


def test_save_rejects_an_empty_session_id(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="")
    with pytest.raises(ValueError):
        store.save(session)


def test_load_defaults_narrative_summary_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    from dataclasses import asdict

    legacy_data = asdict(session)
    del legacy_data["narrative_summary"]
    del legacy_data["narrative_summary_line_count"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(legacy_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.narrative_summary == ""
    assert loaded.narrative_summary_line_count == 0


def test_load_defaults_npc_memory_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="legacy-session")
    from dataclasses import asdict

    legacy_data = asdict(session)
    del legacy_data["npc_memory"]
    store.directory.joinpath("legacy-session.json").write_text(json.dumps(legacy_data))

    loaded = store.load("legacy-session")

    assert loaded is not None
    assert loaded.npc_memory == {}


def test_pending_rolls_round_trip(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="s1")
    session.pending_rolls["p1"] = {"player_id": "p1", "skill": "stealth", "dc": 16}

    store.save(session)

    assert store.load("s1").pending_rolls == {"p1": {"player_id": "p1", "skill": "stealth", "dc": 16}}


def test_load_defaults_pending_rolls_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    store.save(Session(session_id="s1"))
    path = tmp_path / "s1.json"
    data = json.loads(path.read_text())
    del data["pending_rolls"]
    path.write_text(json.dumps(data))

    assert store.load("s1").pending_rolls == {}


def test_chrome_fields_round_trip(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(
        player_id="p1", name="Rook", role="solo", lifepath="streetkid",
        humanity=55, chrome=["kagerou"], installments_owed=5,
    )
    session.pending_chrome_offers = {"p1": "kagerou"}
    session.pending_world_events = ["x"]

    store.save(session)
    loaded = store.load("s1")

    rook = loaded.characters["p1"]
    assert (rook.humanity, rook.chrome, rook.installments_owed) == (55, ["kagerou"], 5)
    assert loaded.pending_chrome_offers == {"p1": "kagerou"}
    assert loaded.pending_world_events == ["x"]


def test_load_defaults_chrome_fields_when_missing_from_an_older_file(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid")
    store.save(session)
    path = tmp_path / "s1.json"
    data = json.loads(path.read_text())
    del data["pending_chrome_offers"], data["pending_world_events"]
    del data["characters"]["p1"]["humanity"], data["characters"]["p1"]["chrome"]
    path.write_text(json.dumps(data))

    loaded = store.load("s1")

    assert loaded.pending_chrome_offers == {} and loaded.pending_world_events == []
    assert loaded.characters["p1"].humanity == 100 and loaded.characters["p1"].chrome == []


def test_debt_fields_round_trip_and_default_for_old_files(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(
        player_id="p1", name="Rook", role="solo", lifepath="streetkid",
        repo_clock=3, repo_actions=4, repo_strikes=2, throttled="kagerou", pending_repo="kagerou",
    )
    store.save(session)
    r = store.load("s1").characters["p1"]
    assert (r.repo_clock, r.repo_actions, r.repo_strikes, r.throttled, r.pending_repo) == (3, 4, 2, "kagerou", "kagerou")
    path = tmp_path / "s1.json"
    data = json.loads(path.read_text())
    for k in ("repo_clock", "repo_actions", "repo_strikes", "throttled", "pending_repo"):
        del data["characters"]["p1"][k]
    path.write_text(json.dumps(data))
    r = store.load("s1").characters["p1"]
    assert (r.repo_clock, r.repo_actions, r.repo_strikes, r.throttled, r.pending_repo) == (0, 0, 0, None, None)


def test_tsukumogami_fields_round_trip_and_default_for_old_saves(tmp_path):
    from engine.character import CharacterSheet, is_tsukumogami
    store = JSONFileSessionStore(tmp_path)
    s = Session(session_id="s1")
    s.characters["p1"] = CharacterSheet(player_id="p1", name="Hachi", role="fixer", lifepath="tsukumogami",
                                        bodiless=True, awake_reached=True)
    store.save(s)
    c = store.load("s1").characters["p1"]
    assert c.bodiless and c.awake_reached and is_tsukumogami(c)
    data = json.loads((tmp_path / "s1.json").read_text())
    for key in ("bodiless", "awake_reached"):
        del data["characters"]["p1"][key]
    (tmp_path / "s1.json").write_text(json.dumps(data))
    old = store.load("s1").characters["p1"]
    assert old.bodiless is False and old.awake_reached is False


def test_is_tsukumogami_false_for_humans():
    from engine.character import CharacterSheet, is_tsukumogami
    assert not is_tsukumogami(CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid"))


def test_recent_stakes_round_trip_and_default(tmp_path):
    import json
    from engine.persistence import JSONFileSessionStore
    from engine.session import Session
    store = JSONFileSessionStore(tmp_path)
    s = Session(session_id="s1", recent_stakes=["high", "normal"])
    store.save(s)
    assert store.load("s1").recent_stakes == ["high", "normal"]
    data = json.loads((tmp_path / "s1.json").read_text())
    del data["recent_stakes"]
    (tmp_path / "s1.json").write_text(json.dumps(data))
    assert store.load("s1").recent_stakes == []


def test_presentation_round_trips_and_defaults(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    s = Session(session_id="s1")
    s.characters["p1"] = CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid", presentation="masculine")
    store.save(s)
    assert store.load("s1").characters["p1"].presentation == "masculine"
    data = json.loads((tmp_path / "s1.json").read_text())
    del data["characters"]["p1"]["presentation"]
    (tmp_path / "s1.json").write_text(json.dumps(data))
    assert store.load("s1").characters["p1"].presentation is None


def test_save_never_leaves_a_half_written_file(tmp_path, monkeypatch):
    store = JSONFileSessionStore(tmp_path)
    store.save(Session(session_id="s1"))
    before = (tmp_path / "s1.json").read_text()

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        store.save(Session(session_id="s1", location="somewhere new"))
    assert (tmp_path / "s1.json").read_text() == before
    assert [p.name for p in tmp_path.iterdir()] == ["s1.json"]
