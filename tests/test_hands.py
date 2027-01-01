"""Things that change hands (owner, 2027-01-01)."""

import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import hands
from narrator.first_job import CASE


def _game(*others):
    s = Session(session_id="t", location="Ikebe Low", present=["Mama Sato"])
    for p, n in (("p0", "Mia"), *others):
        s.characters[p] = CharacterSheet(p, n, "fixer", "streetkid", inventory=["phone", "a little cash", "burner phone", "folding knife", "pack of cigarettes", CASE])
    return s


@pytest.mark.parametrize("action,gone", [
    ("I give Mama Sato my folding knife.", "folding knife"),
    ("I give Sato the knife.", "folding knife"),
    ("I hand my burner phone to Mama Sato.", "burner phone"),
    ("I give her my pack of cigarettes.", "pack of cigarettes"),
    ("I give Mama Sato a little cash.", "a little cash"),
])
def test_given_to_somebody_here(action, gone):
    s = _game()
    assert "Mama Sato takes it" in hands.gives(s, "p0", action) and gone not in s.characters["p0"].inventory and len(s.characters["p0"].inventory) == 5


@pytest.mark.parametrize("action", ["I give Jun the knife.", "I give Mama Sato a smile.", "I give Mama Sato the case.", "I show Mama Sato my folding knife.", "I don't give Mama Sato my knife.", "I want to give Mama Sato my knife.",
                                    "I give Mama Sato my knife if she talks.", 'I say: "I give Mama Sato my knife."', "I give Mama Sato 20 yen for the tea.", "I give Mama Sato a knife made of ice.", "I slip past Mama Sato."])
def test_nothing_changes_hands(action):
    s = _game()
    assert hands.gives(s, "p0", action) == "" and len(s.characters["p0"].inventory) == 6


def test_a_friend_at_the_table_really_has_it():
    s = _game(("p1", "Bo"))
    s.characters["p1"].inventory = []
    assert hands.around(s, "p0") == ["Bo", "Mama Sato"] and hands.gives(s, "p0", "I give Bo my folding knife.")
    assert s.characters["p1"].inventory == ["folding knife"] and "folding knife" not in s.characters["p0"].inventory and "Mia gave Bo the folding knife" in s.log[-1]


def test_what_was_given_away_is_gone_until_it_comes_back():
    s = _game(("p1", "Bo"))
    s.characters["p1"].inventory = []
    hands.gives(s, "p0", "I give Bo my folding knife.")
    for action in ("I carve my name into the counter with my folding knife.", "I take out my knife."):
        assert hands.gone(s, "p0", action).startswith("You gave Bo the folding knife")
    assert hands.gone(s, "p0", "I ask Bo for the knife.") == "" and hands.gone(s, "p1", "I take out my folding knife.") == "" and hands.gone(s, "p0", "I light my cigarettes.") == ""
    hands.gives(s, "p1", "I give Mia my folding knife.")
    assert hands.gone(s, "p0", "I take out my knife.") == "" and hands.gone(s, "p1", "I take out my knife.").startswith("You gave Mia")


def test_satos_noodle_bar_is_her_izakaya_and_a_pocket_says_nothing():
    from narrator.movement import known_place
    from narrator.speakers import _PERSON, _label
    for said in ("Mama Sato's noodle bar · Ikebe Low", "Mama Sato’s ramen shop", "Sato's place"):
        assert known_place(said.split(" · ")[0]) == "Mama Sato's izakaya"
    assert known_place("Mama Sato's izakaya") == "Mama Sato's izakaya" and known_place("the noodle bar") is None
    assert _label(_PERSON.search("still in the pocket of a man who died")) == "man" and _label(_PERSON.search("a man of the street")) == "man"
