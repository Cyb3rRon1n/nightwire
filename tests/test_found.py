"""Places the players discover, and the map that grows (2026-12-30)."""
import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import aims, citymap, found, own
from narrator.movement import destination, home_district


def _game():
    s = Session(session_id="f", location="Kuroshio Docks")
    s.characters["p1"] = CharacterSheet("p1", "Noa", "techie", "nomad")
    return s


NOT_SAVED = ["sketching", "drawing"]  # only what is being drawn right now
STORY = "The storm drain swallows the rain. Old lanterns hang from the pipes. Somebody has slept here.\nHachi: Mind the step."


def test_a_place_nobody_wrote_becomes_a_place(tmp_path):
    s = _game()
    at = found.discover(s, "> I climb down into the storm drain.", STORY, "the storm drain")
    assert at == "storm drain · Kuroshio Docks" and home_district(at) == "Kuroshio Docks"
    s.location = at
    assert "Old lanterns hang" in aims.line(s) and own.stays(s, "Kuroshio Docks")
    s.location = "Ikebe Low"
    assert found.going(s, "I go back to the storm drain.") == at and destination("I go back to the storm drain.") is None
    assert found.going(s, 'I say: "I went to the storm drain."') is None
    JSONFileSessionStore(tmp_path).save(s)
    assert JSONFileSessionStore(tmp_path).load("f").found == s.found


@pytest.mark.parametrize("action,moved", [
    ("I look at the storm drain.", "the storm drain"), ("I go outside.", "outside"), ("I go to the door.", "the door"), ("I go to Hachi.", "Hachi"),
    ("I walk away.", "an abandoned ferry"), ('I say: "Go to the old ferry."', "the old ferry")])
def test_what_is_no_new_place(action, moved):
    s = _game()
    assert found.discover(s, action, STORY, moved) is None and not s.found


def test_the_same_place_is_not_found_twice():
    s = _game()
    a = found.discover(s, "I climb down into the storm drain.", STORY, "the storm drain")
    assert found.discover(s, "I crawl into the storm drain again.", STORY, "storm drain under the pier") == a and len(s.found) == 1


def test_each_district_has_its_own_streets_with_blanks():
    s = _game()
    before = next(d for d in citymap.view(s)["districts"] if d["here"])
    s.location = found.discover(s, "I climb down into the storm drain.", STORY, "the storm drain")
    s.places["Harbor danchi"] = {"heat": 0, "warmth": 0, "marks": []}
    docks = next(d for d in citymap.view(s)["districts"] if d["here"])
    assert docks["name"] == "Kuroshio Docks" and docks["blanks"] == before["blanks"] - 1
    assert {(x["name"], x["kind"], x["here"]) for x in docks["spots"]} == {("Harbor danchi", "place", False), ("storm drain", "found", True)}
    assert destination(next(x["go"] for x in docks["spots"] if x["go"])) == "Harbor danchi"


def test_every_place_on_the_map_can_be_tapped():
    s = _game()
    for p in citymap.kuroshio().places:
        assert destination(citymap._to(p.name)) == p.name, p.name


def test_every_field_of_a_game_comes_back_from_a_save(tmp_path):
    """Found places and the last skill point were saved and never read back (2026-12-30)."""
    import dataclasses
    import inspect
    from engine import persistence
    source = inspect.getsource(persistence)
    skipped = [f.name for f in dataclasses.fields(Session) if f"{f.name}=" not in source and f'"{f.name}"' not in source]
    assert skipped == NOT_SAVED
