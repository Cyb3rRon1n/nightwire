"""Somebody of their own the player looks for (narrator/missing.py)."""
import pytest

from engine.persistence import JSONFileSessionStore
from narrator import aims, first_job, missing, promises
from tests.test_aims import _game


def _look(s, action, place=None):
    missing.hear(s, "p1", action)
    note = missing.step(s, "p1", action, place or s.location)
    missing.tick(s, "p1")
    return note


def test_a_search_leads_somewhere_and_ends(tmp_path):
    s = _game(location="Ikebe Low")
    _look(s, "I look for my little brother. His name is Sora and he is nineteen.")
    m = s.missing["p1"]
    assert (m["name"], m["kin"], m["young"]) == ("Sora", "brother", False) and m["step"] == 1  # somebody saw him
    first, second = m["trail"]
    assert s.active_objectives[0] == f"Find Sora. Try the {first}." and promises.held(s.active_objectives[0])
    assert aims.suggest(s, s.active_objectives[0], "p1") == f"I go to the {first}."
    assert _look(s, "I describe him: tall, yellow raincoat, always humming.") == "" and "yellow raincoat" in missing.line(s)
    JSONFileSessionStore(tmp_path).save(s)
    s = JSONFileSessionStore(tmp_path).load(s.session_id)
    s.location = first
    assert "Sora was here" in _look(s, "I look around.") and s.active_objectives[0] == f"Find Sora. Try the {second}."
    s.location = second
    assert "alive and well" in _look(s, "I call his name.")
    assert not any("Sora" in o for o in s.active_objectives) and "[felt: You found Sora.]" in s.log and "has been found" in missing.line(s)
    assert s.people["Sora"]["who"] == "Noa's brother, man" and "Sora" in s.present
    from narrator import people
    assert people.mind(s, "Sora") == m["why"] and "says yes and comes along" in missing.line(s)
    promises.add_lead(s, "See Sora at the shrine")
    assert "See Sora at the shrine" not in s.active_objectives
    assert _look(s, "I hug him.") == "" and not missing.no_picture(s)


@pytest.mark.parametrize("action", ["I look for my keys.", "I ask Jun about my brother's job.", "I look for a friend.", 'I say "I look for my brother."', "I find my friend's table."])
def test_no_search_begins(action):
    s = _game()
    assert not missing.hear(s, "p1", action)


def test_a_child_is_never_drawn():
    s = _game(location="Ikebe Low")
    _look(s, "I am looking for my daughter Yui.")
    assert s.missing["p1"]["name"] == "Yui" and s.missing["p1"]["young"]
    for _ in range(2):
        s.location = s.missing["p1"]["trail"][s.missing["p1"]["step"] - 1]
        _look(s, "I look for her.")
    assert s.missing["p1"]["step"] == 3 and missing.no_picture(s) and not s.people
