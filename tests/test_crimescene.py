"""A room to look around in, and two things the second group night showed (2026-12-30)."""
import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import crimescene, found, mysteries
from narrator.referee import _caught
from server.narration import refresh_friends


def _game(n=3):
    s = Session(session_id="c", location="Kuroshio Docks")
    for i, name in enumerate(("Noa", "Bo", "Kit")[:n]):
        s.characters[f"p{i}"] = CharacterSheet(f"p{i}", name, "solo", "nomad")
    s.active_objectives = [mysteries._lead("three-horns")]
    return s


def _look(s, who, action):
    told = crimescene.prepare(s, action)
    crimescene.tick(s, who, action)
    return told


def test_friends_split_up_and_put_it_together():
    s = _game()
    first = [crimescene.options(s, p)[0] for p in s.characters]
    assert len(set(first)) == 3
    for p, do in zip(s.characters, first):
        told = _look(s, p, do)
        assert told.line and told.who == ""
    assert any(l.startswith("[felt: Put together") for l in s.log) and any("Goro Bessho" in o for o in s.active_objectives)
    seen = crimescene.view(s)
    assert len(seen["found"]) == 3 and {p["room"] for p in seen["people"]} == {"Water's edge", "Pier", "Fish shed"}
    refresh_friends(s, "p0")
    assert [c["text"] for c in s.suggestions["p1"]] == ["I look at the gate to the yard."]


def test_own_words_work_and_a_find_is_found_once():
    s = _game(1)
    assert "ticket" in _look(s, "p0", "I search between the ice boxes in the shed").line
    assert _look(s, "p0", "I search between the ice boxes in the shed") is None
    assert crimescene.prepare(s, 'I say: "Look at that body!"') is None and crimescene.prepare(s, "I wait on the pier.") is None


def test_it_opens_only_there_and_only_until_it_is_solved():
    s = _game(1)
    s.location = "Ikebe Low"
    assert crimescene.view(s) is None and crimescene.options(s, "p0") == []
    s.location = "Kuroshio Docks"
    s.clues = {"three-horns": ["Goro Bessho"]}
    assert crimescene.view(s) is None
    assert crimescene.view(Session(session_id="n", location="Kuroshio Docks")) is None


@pytest.mark.parametrize("action,name", [
    ("I follow the back alley down into the old storm drain.", "old storm drain"), ("I sneak into an abandoned warehouse.", "abandoned warehouse"),
    ("I explore the flooded basement.", "flooded basement"), ("I look at the old storm drain.", None), ("I go to the warehouse door.", None),
    ('I say: "I go to the old ferry."', None), ("I walk past the hotel.", None), ("I go to the Capsule tower.", None)])
def test_the_player_is_there_before_a_word_is_told(action, name):
    s = _game(1)
    at = found.heads(s, action)
    assert (at and at.split(" · ")[0]) == name
    if at:
        s.location = at
        found.describe(s, "It is dark. Water drips.")
        assert s.found[name]["note"] == "It is dark. Water drips." and found.heads(s, action) is None and found.going(s, action) == at


@pytest.mark.parametrize("action,said,caught", [
    ("I tell Bo a secret: I used to work for Hoshikawa.", "Mama Sato: Don't think I won't know if you're lying.", False),
    ("I say I already paid.", "Wataru: You're lying. I have the book here.", True), ("I bluff the guard.", "He laughs.", True), ("I order noodles.", "She smiles.", False)])
def test_the_truth_is_no_lie(action, said, caught):
    assert _caught(action, said) is caught
