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


def test_whoever_comes_along_comes_home():
    from narrator import cast
    s = _game(location="Ikebe Low")
    _look(s, "I look for my mother. She is called Haruko.")
    for _ in range(2):
        s.location = s.missing["p1"]["trail"][s.missing["p1"]["step"] - 1]
        _look(s, "I look for her.")
    missing.hear(s, "p1", "I ask her to come home with me.")
    s.location = "Mama Sato's izakaya"
    cast.refresh(s, "I go to Mama Sato's izakaya.")
    assert "Haruko" in s.present and "goes where" in missing.line(s)
    missing.came_home(s, "p1")
    assert "[felt: Haruko is home.]" in s.log and missing.along(s) == []


def test_a_cat_has_no_words_and_no_picture_before_it_is_found():
    s = _game(location="Ikebe Low")
    _look(s, "I look for my cat. Her name is Kuro.")
    assert missing.pet_away(s) and missing.words_from_a_pet(s, "Kuro", "Mia! Wait!") and not missing.words_from_a_pet(s, "Kuro", "Mrrr... Meow.")
    assert missing.words_from_a_pet(s, "Kuro", "Mia") and "saucer" in missing._trace(s.missing["p1"], "Bike shop")


def test_the_same_man_is_found_again():
    from narrator import people
    s = _game()
    first = people.meet(s, "man", "was hit")
    assert people.meet(s, "man", "was hit again") == first and len(s.people) == 1
