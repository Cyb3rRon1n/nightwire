import json

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from tools.train.game import (GamePractice, add_coverage, game_units, invariant_breaks, pick_personas,
                              verified_contradictions)


def _new(sid):
    s = Session(session_id=sid)
    s.characters["kaito"] = CharacterSheet(player_id="kaito", name="Kaito", role="netrunner", lifepath="streetkid")
    return s


def test_least_played_personas_go_first_and_a_focus_narrows_them():
    order = pick_personas({"personas": {"rules-lawyer": 5, "terse": 1}}, sessions=3)
    assert "rules-lawyer" not in order and len(order) == 3
    assert set(pick_personas({}, focus="terse,abuser", sessions=4)) == {"terse", "abuser"}


def test_each_session_is_turns_then_a_judge():
    units = game_units(["terse", "abuser"], turns=2)
    assert [u["id"] for u in units] == ["s0-t1", "s0-t2", "s0-judge", "s1-t1", "s1-t2", "s1-judge"]


def test_impossible_state_is_a_problem():
    s = _new("x")
    s.characters["kaito"].health = 130
    assert invariant_breaks(s) == ["Kaito's health is 130 of 100"]


def test_a_judges_invented_quote_is_dropped():
    t = "Sato: the eel is fresh.\nSato: we never serve eel."
    pairs = [{"earlier": "the eel is fresh", "later": "we never serve eel"}, {"earlier": "made up", "later": "we never serve eel"}]
    assert verified_contradictions(pairs, t) == pairs[:1]


def test_coverage_counts_personas_areas_and_places():
    cov = add_coverage({}, {"persona": "terse", "area": "terse input", "location": "Ikebe Low"})
    assert cov == {"personas": {"terse": 1}, "areas": {"terse input": 1}, "locations": {"Ikebe Low": 1}}


async def test_a_practice_turn_plays_in_the_runs_own_store_and_a_crash_becomes_a_finding(tmp_path):
    store = JSONFileSessionStore(tmp_path / "run" / "sessions")
    async def chat(messages, seed):
        return "I steal the noodles."
    async def play(session, client, store_, images, tts, player, action, row):
        session.log += [f"kaito: {action}", "Mama Sato slaps your hand away."]
        row["error"] = "KeyError: 'eddies'"
    g = GamePractice(tmp_path / "run", store=store, client=None, images=None, tts=None, chat=chat, play_turn=play,
                     new_session=_new, coverage_path=tmp_path / "coverage.json")
    r = await g.do({"id": "s0-t1", "session": 0, "persona": "abuser", "turn": 1, "kind": "turn"})
    assert r["finding"]["flags"] == ["the turn crashed: KeyError: 'eddies'"] and r["finding"]["area"] == "money and items"
    assert store.load("practice-run-s0").log[-1] == "Mama Sato slaps your hand away."
    assert json.loads((tmp_path / "coverage.json").read_text())["personas"] == {"abuser": 1}
    r2 = await g.do({"id": "s0-t2", "session": 0, "persona": "abuser", "turn": 2, "kind": "turn"})
    assert r2["row"]["action"] == "I look around and take stock."  # the model only repeated itself
    j = await g.do({"id": "s0-judge", "session": 0, "persona": "abuser", "kind": "judge"})
    assert j["judge"] == "not installed" and j["finding"] is None


async def test_a_replayed_regression_that_breaks_again_is_a_finding(tmp_path):
    store = JSONFileSessionStore(tmp_path / "run" / "sessions")
    async def play(session, client, store_, images, tts, player, action, row):
        session.log.append(f"kaito: {action}")
        if action == "I steal it.":
            row["error"] = "KeyError: 'eddies'"
    g = GamePractice(tmp_path / "run", store=store, client=None, images=None, tts=None, chat=None, play_turn=play,
                     new_session=_new)
    r = await g.do({"id": "regression-r0", "kind": "replay", "session": "r0", "persona": "abuser",
                    "actions": ["I haggle.", "I steal it."], "regression": "train--2"})
    assert r["finding"]["flags"] == ["regression: the turn crashed: KeyError: 'eddies'"]
