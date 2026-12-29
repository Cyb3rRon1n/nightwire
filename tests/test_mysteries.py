import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import director, mysteries
from narrator.world import kuroshio

CRANE = next(e for e in director.events() if e["id"] == "crane-jam")


def _game(location="Kuroshio Docks", present=("Hachi",), event="crane-jam"):
    s = Session(session_id="m", location=location)
    s.characters["p1"] = CharacterSheet("p1", "Ruth", "fixer", "streetkid")
    s.present = list(present)
    s.events_used = {event: 1}
    s.active_objectives = [CRANE["lead"]]
    return s


def test_every_mystery_has_an_answer_somebody_can_give():
    state_tied = {"asking-after", "billing-ping", "comeback", "lockdown"}
    assert set(mysteries.truths()) == {e["id"] for e in director.events()} - state_tied | {"container"}  # a clock's mystery
    names = {n.name for n in kuroshio().npcs}
    for t in mysteries.truths().values():
        others = {s["who"] for s in t["says"]} - {mysteries.STRANGER}
        assert others and others <= names


@pytest.mark.parametrize("action", ['I ask Hachi: "Who was at the crane tonight?"', 'I say to Hachi: "You were here. Who did you see at this crane?"',
                                    'I ask Hachi: "Where should I look next?"', "Who jammed it, the crane?"])
def test_the_witness_says_what_she_saw(action):
    told = mysteries.telling(_game(), action)
    assert told.who == "Hachi" and "Teppei" in told.line and not told.solves


def test_a_dodge_is_not_counted_and_the_answer_is():
    s = _game()
    told = mysteries.telling(s, "I ask Hachi who jammed the crane")
    assert not mysteries.spoken(s, told, [("Hachi", "The signal is not a person. It is a place.")]) and s.clues == {}
    assert mysteries.spoken(s, told, [("Hachi", "His badge said Teppei.")]) and s.clues == {"crane-jam": ["Hachi"]}
    again = mysteries.telling(s, "I ask Hachi who jammed the crane")
    assert "Goro Bessho" in again.line and "told you" in again.line


def test_the_one_who_knows_it_all_ends_the_search():
    s = _game(present=("Goro Bessho",))
    told = mysteries.telling(s, "I ask Goro about the crane")
    mysteries.record(s, told)
    assert told.solves and CRANE["lead"] not in s.active_objectives
    assert mysteries.telling(s, "I ask Goro about the crane").line == ""  # already said: no second telling forced


def test_someone_who_does_not_know_points_to_someone_who_does():
    told = mysteries.telling(_game("Hanabira-chō", ("Jun Arakawa",)), "I ask Jun: who wants that crane jammed?")
    assert told.who == "Jun Arakawa" and "Hachi" in told.line


def test_nothing_is_told_when_it_should_not_be():
    assert mysteries.telling(_game(event="lockdown"), "I ask Hachi who jammed the crane") is None  # hasn't happened
    assert mysteries.telling(_game(), "I sit down by the crane.") is None
    assert mysteries.telling(_game(), 'I ask Hachi: "Do you like the sea?"') is None
    assert mysteries.telling(_game("Hanabira-chō", ("Jun Arakawa",)), "I ask Hachi about the crane") is None  # across the city


def test_looking_closely_finds_something():
    told = mysteries.telling(_game(), "I look closely at the jammed crane's control box.")
    assert "iron wedge" in told.note and told.line == ""


def test_clues_are_saved(tmp_path):
    s = _game()
    s.clues = {"crane-jam": ["Hachi"]}
    store = JSONFileSessionStore(tmp_path)
    store.save(s)
    assert store.load("m").clues == {"crane-jam": ["Hachi"]}


def test_asking_about_what_you_just_heard_works():
    # Replay 2026-12-28: Hachi named a wedge from Goro's yard, and "I ask Goro about the wedge" was not understood.
    from narrator.world import _normalize
    for t in mysteries.truths().values():
        for s in t["says"]:
            if not s.get("solves"):
                assert any(_normalize(w) in _normalize(s["line"]) for w in t["about"]), (t["event"], s["who"])
    s = _game("Junkyard workshop", ("Goro Bessho",))
    s.clues = {"crane-jam": ["Hachi"]}
    assert mysteries.telling(s, "I go to the junkyard workshop and ask Goro Bessho about the wedge from the crane.", going=True).solves
    assert mysteries.telling(s, "I ask Goro about the wedge").solves
