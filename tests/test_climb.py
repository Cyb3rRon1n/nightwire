"""Start with nothing (narrator/climb.py)."""
import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import aims, cinema, climb, first_job, own
from narrator.movement import destination


@pytest.fixture
def s():
    s = Session(session_id="a", location="Ikebe Low")
    s.characters["p1"] = CharacterSheet("p1", "Emi Dray", "solo", "streetkid", aim="climb", portrait_path="x.png")
    aims.hello(s, "p1")
    return s


def _tap(s, *outcomes):
    """The Goal suggestion, as the server runs it."""
    action = first_job.next_move(s)
    s.location = destination(action) or s.location
    skill = climb.risky(s, "p1", action)
    told = climb.prepare(s, "p1")
    aims.tick(s, "p1", action, list(outcomes) if skill else [])
    return told


def test_from_the_shrine_to_the_table_by_taps_alone(s, tmp_path):
    beds = [climb.home(s, "p1")]
    for r in climb.ladder()[:-1]:
        assert _tap(s).who == r["test"]["who"]
        assert _tap(s, "success") is None
        beds.append(climb.home(s, "p1"))
    assert climb.view(s)[0]["rung"] == 5 and not s.active_objectives and len(set(beds)) == 5
    store = JSONFileSessionStore(tmp_path)
    store.save(s)
    assert store.load("a").climbs == s.climbs


def test_losing_shakes_it_and_somebody_speaks_up(s):
    _tap(s), _tap(s), _tap(s)
    _tap(s, "failure")
    assert climb.view(s)[0]["shaky"] and climb.view(s)[0]["rung"] == 2 and "whisper" in climb.line(s)
    _tap(s, "failure")
    assert climb.view(s)[0]["rung"] == 3 and climb.view(s)[0]["shaky"] and any("Not this one" in l for l in s.log)
    _tap(s), _tap(s, "success")
    assert not climb.view(s)[0]["shaky"]


def test_a_step_up_is_a_big_moment_and_the_city_treats_them_differently(s):
    before, street = cinema.mark(s, "p1"), climb.line(s)
    _tap(s), _tap(s)
    assert cinema.scene(s, "p1", before).title == "Somebody who eats at Mama Sato's" and climb.line(s) != street


def test_it_is_heard_in_play():
    s = Session(session_id="b", location="Ikebe Low")
    s.characters["p1"] = CharacterSheet("p1", "Noa", "solo", "nomad")
    aims.hear(s, "p1", "I want to work my way up from nothing.")
    assert s.characters["p1"].aim == "climb" and s.climbs["p1"]["rung"] == 0


def test_the_deciding_roll_fits_the_player_and_gets_easier(s):
    c = s.characters["p1"]
    c.attributes = {**c.attributes, "cool": 14, "presence": 10}
    c.skills = {"intimidation": 2}
    assert climb.roll(s, "p1", "I say no.", "persuasion")["skill"] == "intimidation"
    assert climb.roll(s, "p1", "I grab the page.", "athletics")["skill"] == "athletics"
    s.climbs["p1"]["fails"] = 1
    assert climb.roll(s, "p1", "I say no.", None)["stakes"] == "low"


def test_two_friends_who_want_different_things(s):
    s.characters["p2"] = CharacterSheet("p2", "Ben Oda", "techie", "nomad", aim="own", portrait_path="x.png")
    aims.hello(s, "p2")
    _tap(s)  # at Mama Sato's: "carry the crates in"
    crates = first_job.next_move(s, "p1")
    assert own.opens(s, "p2", "I open a repair stall in Ikebe Low.") and s.location != "Mama Sato's izakaya"
    assert aims.back_to(s, "p1", crates) == "Mama Sato's izakaya" and aims.back_to(s, "p2", crates) is None
    ladder = {r["test"].get(k) for r in climb.ladder()[:-1] for k in ("go", "do")}
    assert first_job.next_move(s, "p2") not in ladder
    from server.views import build_view
    assert not set(build_view(s, "p2")["active_objectives"]) & climb.goals()


def test_the_storyteller_is_told_what_the_game_decided(s):
    _tap(s), _tap(s), _tap(s)
    said = first_job.next_move(s)
    assert "leaves the page" in climb.decided(s, "p1", said, True) and "torn down" in climb.decided(s, "p1", said, False)
    _tap(s, "failure")
    assert "Not this one" in climb.decided(s, "p1", said, True) and climb.decided(s, "p1", "I wave.", True) == ""


def test_the_result_is_read_once():
    from types import SimpleNamespace as N
    from server.narration import _drop_decided
    text = "Somebody laughs behind a fan. Your glass is not filled again."
    r = N(narration=[N(speaker="narrator", text="The host waits. Your glass is not filled again.")])
    _drop_decided(r, text)
    assert r.narration[0].text == "The host waits."
