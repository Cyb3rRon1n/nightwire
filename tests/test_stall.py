"""A place a player opened themselves, in pictures and with another player as its customer (owner's request 2027-01-01)."""

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from narrator import own, shot, stall
from server import moments as pictures
from tests.test_shot import _Composer, _Teller, _game, _png


def _stall(tmp_path, kind="ramen stall"):
    s = _game(tmp_path)
    s.characters["p2"] = CharacterSheet("p2", "Bo", "fixer", "streetkid")
    (tmp_path / "bo.png").write_bytes(_png())
    s.characters["p2"].portrait_path = "bo.png"
    s.present = []
    s.venues["p1"] = {"name": "Ruth's Ramen", "kind": kind, "district": "Ikebe Low", "guests": [], "served": False, "coming": None, "new": False}
    s.location = own.where(s.venues["p1"])
    return s


async def test_the_owner_cooks_and_the_customer_eats(tmp_path):
    s, client, painter, store = _stall(tmp_path), _Teller(), _Composer(), JSONFileSessionStore(tmp_path)
    s.log = ["p1: I light the lantern.", "Steam rises."]
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert len(painter.asked) == 1 and "ramen stall" in painter.asked[0][1] and s.moments[-1]["with"] == ""  # the place itself comes first
    s.log += ["p2: I eat the ramen.", "Bo eats."]
    await pictures.take(s, store, client, painter, client, "p2", eyes=True)
    assert "behind the counter" in painter.asked[-1][1] and "ladle" in painter.asked[-1][1] and s.moments[-1]["with"] == "Ruth"
    s.log += ["p1: I take a photo of Bo eating ramen.", "The paper crane's wings flutter."]
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert "across the counter from us" in painter.asked[-1][1] and "eats ramen" in painter.asked[-1][1]
    assert "no stools" in painter.asked[-2][1]  # an empty stool got a second Bo
    assert s.moments[-1]["with"] == "Bo" and "wings" not in painter.asked[-1][1]
    drawn = len(painter.asked)
    await pictures.take(s, store, client, painter, client, "p2")
    assert len(painter.asked) == drawn + 1 and len(painter.asked[-1][0]) == 3 and "Add two people" in painter.asked[-1][1]  # the stall is not drawn again
    from narrator import cinema
    await pictures.take(s, store, client, painter, client, "p1", cinema.Scene("First bowl", "It is yours.", "warm light", (255, 180, 90)))
    assert "Add two people" in painter.asked[-1][1]


def test_which_places_have_a_counter():
    k = lambda kind: stall.kit({"kind": kind})
    assert "pots" in k("ramen stall").behind and "bottles" in k("bar").behind and "tools" in k("repair shop").behind and k("barber shop") is None and k("gym") is None
    assert k("topless bar") is None and "takoyaki" in stall.scene({"kind": "takoyaki stall"}, k("takoyaki stall"), 0, None, ("man", None), True)


def test_short_names_and_wings():
    assert shot._unnamed("cook a bowl of ramen and serve it to Bo", "Bo") == "cook a bowl of ramen and serve it to the other person"
    assert shot._seen("wings flutter again", "The crane's wings flutter again.") == ""


def test_a_friend_is_the_customer(tmp_path):
    s = _stall(tmp_path)
    assert "Bo, another player, is the customer" in own.serves(s, "p1", "I cook a bowl of ramen and serve it to Bo.") and s.venues["p1"]["coming"] == "somebody"
    assert "a stranger from the street" in own.serves(s, "p1", "I serve the first customer.")


async def test_a_regular_is_in_the_photo_and_questions_need_nothing(tmp_path):
    from narrator import moments, possible, speakers
    s, client, painter, store = _stall(tmp_path, "repair shop"), _Teller(), _Composer(), JSONFileSessionStore(tmp_path)
    del s.characters["p2"]
    s.venues["p1"]["guests"], s.present = ["Captain Ide"], ["Captain Ide"]
    s.log = ["p1: I take a photo of my customer.", "The camera clicks."]
    assert not moments.of_a_thing(s, "customer")
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert s.moments[-1]["with"] == "Captain Ide" and "across the counter from us" in painter.asked[-1][1]
    s.present, s.people = ["Captain Ide", "Ayane"], {"Ayane": {"who": "woman in silk coat"}}
    s.log = ["p1: I take a photo of my customer.", "The camera clicks. Ayane smiles.", "Ayane: You are learning."]  # the one just served, not whoever talked (live, 2027-01-01)
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert s.moments[-1]["with"] == "Captain Ide" and "silk coat" not in painter.asked[-1][1]
    assert possible._ONLY_ASKS.match("I ask the customer what the broken thing means to them.") and not possible._ONLY_ASKS.match("I ask him and take the gun.")
    m = next(speakers._PERSON.finditer("The rain slows to a drizzle as a man in a soaked trench coat steps into your shop."))
    assert speakers._label(m).startswith("man in")


def test_the_last_drop_stays_open_and_has_a_door(tmp_path):
    s = _stall(tmp_path, "bar")
    s.venues["p1"]["name"] = "The Last Drop"
    s.location = own.where(s.venues["p1"])
    assert own.stays(s, "Last Drop · Ikebe Low") and own.stays(s, "the last drop") and own.stays(s, "Ikebe Low") and not own.stays(s, "Kuroshio Docks")
    assert "Bo is another player" in own.serves(s, "p1", "I throw Bo out of my bar.") and "stranger" not in own.serves(s, "p1", "I kick the loud man out.")
    assert "out on the wet street" not in own.serves(s, "p1", "I throw the trash out.")
