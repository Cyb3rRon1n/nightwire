"""What a thief comes away with (narrator/loot.py)."""
from narrator import loot, possible, tongue
from tests.test_aims import _game


def test_a_thief_has_something_and_can_give_it_back():
    s = _game()
    bag = s.characters["p1"].inventory
    note = loot.take(s, "p1", "> I pick the pocket of somebody rich.")
    thing = next(i for i in bag if i.startswith("stolen "))
    assert thing[7:] in note and not possible.sort_out(s, "p1", "I look at what I got.", [{"quote": "what I got", "thing": "what I got", "kind": "carried"}]).missing
    loot.give_back(s, "p1", "> I feel bad and give it back.")
    assert thing not in bag and any("gave back" in l for l in s.log)
    assert thing[7:] in loot.note(s, "p1")
    s.log += ["p1: > I wait."] * 3
    assert loot.note(s, "p1") == ""


def test_the_thing_named_is_the_thing_taken():
    s = _game()
    assert "bottle of sake" in loot.take(s, "p1", "> I steal a bottle of sake while Mama Sato looks away.")
    for no in ("> I steal a glance at her.", "> I ask who stole the case.", "> I sneak past the guard.", '> I say "I steal a car."'):
        assert loot.take(s, "p1", no) == "", no


def test_sleep_alone_means_home():
    assert tongue.spell_out("> sleep") == "I go home and sleep."
