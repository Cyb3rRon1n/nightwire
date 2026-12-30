"""The team night: jobs shared between friends, everybody across the yard, and nobody sold out by one (2026-12-30)."""
import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import episode
from narrator.movement import destination
from server.narration import refresh_friends


def _game(n):
    s = Session(session_id="t", location="Ikebe Low")
    for i, (name, skills) in enumerate([("Noa", {"hacking": 3}), ("Bo", {"persuasion": 3}), ("Kit", {"stealth": 3})][:n]):
        s.characters[f"p{i}"] = CharacterSheet(f"p{i}", name, "solo", "nomad", skills=skills)
    episode.begin(s, "umeko")
    return s


def _play(s, who, action, *outcomes):
    s.location = destination(action) or s.location
    skill, told = episode.risky(s, action, who), episode.prepare(s, action, who)
    episode.tick(s, who, action, list(outcomes) if skill else [])
    return told


def _inside(n):
    s = _game(n)
    assert _play(s, "p0", episode.options(s)[0]).who == "Goro Bessho"
    assert _play(s, "p0", episode.options(s)[0]).who == "the desk sergeant"
    return s


def test_each_friend_is_offered_what_they_are_good_at_and_the_board_shows_who_did_it():
    s = _inside(3)
    assert [episode.options(s, p)[0] for p in s.characters] == ["I blind the precinct's cameras.", "I keep the desk sergeant busy.", "I open the loading gate at the back."]
    noa = episode.options(s, "p0")[0]
    assert episode.roll(s, s.characters["p0"], noa, None)["skill"] == "hacking"
    _play(s, "p0", noa, "success")
    refresh_friends(s, "p0")
    assert all(noa != c["text"] for c in s.suggestions["p1"]) and not episode.risky(s, noa)
    seen = episode.view(s)["plan"]
    assert {"name": "Noa", "room": "Camera room"} in seen["people"] and {"name": "Bo", "room": "Front desk"} in seen["people"]
    assert [x["done"] for x in seen["spots"]] == [True, False, False]
    assert episode.view(s)["parts"][0] == {"label": "Blind the cameras", "by": "Noa"}
    assert episode.roll(s, s.characters["p1"], episode.options(s, "p1")[0], None)["stakes"] == "low"


@pytest.mark.parametrize("n", [1, 2, 3])
@pytest.mark.parametrize("outcome,ending", [("success", "out"), ("failure", "out_seen")])
def test_taps_alone_reach_the_end_alone_or_together(n, outcome, ending):
    s, turn = _inside(n), 0
    while episode.on(s):
        who = f"p{turn % n}"
        _play(s, who, episode.options(s, who)[0], outcome)
        turn += 1
        assert turn < 20
    assert s.episode["ending"]["id"] == ending


def test_everybody_crosses_and_the_best_roll_counts_but_an_absent_friend_holds_nobody_up():
    s = _inside(3)
    for p in ("p0", "p1", "p0"):  # Kit never plays
        _play(s, p, episode.options(s, p)[0], "success")
    assert _play(s, "p0", episode.options(s)[0]).who == "Umeko"
    _play(s, "p0", episode.options(s)[0], "failure")
    assert s.episode["beat"] == 2 and "Noa" in s.log[-1]
    assert episode.options(s, "p0") == ["I keep still and wait for the others."] and not episode.risky(s, "I wait for the others.", "p0")
    assert episode.options(s, "p1")[0] != episode.options(s, "p0")[0]
    _play(s, "p1", episode.options(s, "p1")[0], "success")
    assert s.episode["beat"] == 3 and "seen" not in s.episode["marks"]


def test_one_friend_alone_cannot_sell_her():
    s = _inside(2)
    turn = 0
    while not episode._beat(s).get("choice"):
        _play(s, f"p{turn % 2}", episode.options(s, f"p{turn % 2}")[0], "success")
        turn += 1
    sell = episode.options(s)[2]
    assert _play(s, "p0", sell) is None and _play(s, "p0", sell) is None and episode.on(s)
    assert _play(s, "p1", sell).who == "Captain Ide" and s.episode["ending"]["id"] == "sold"


def test_a_friend_who_comes_late_hears_what_it_is_about():
    s = _inside(1)
    s.characters["late"] = CharacterSheet("late", "Lu", "solo", "nomad")
    episode.welcome(s, "late")
    assert "Umeko" in str(s.phone["late"])
