"""A new look during play (owner, 2027-01-01)."""

import pytest

from engine import phone
from engine.persistence import JSONFileSessionStore
from narrator import makeover
from server.portrait import handle_restyle
from tests.test_shot import _Composer, _Teller, _game


@pytest.mark.parametrize("action,hair,wear", [
    ("I get my hair cut short and dyed red.", "get their hair cut short and dyed red", None),
    ("I go to a hairdresser and cut my hair short at the back.", "cut their hair short", None),
    ("I get a haircut.", "cut their hair shorter, into a fresh clean cut", None),
    ("I get a green mohawk.", "give them a green mohawk", None),
    ("I put on a white silk suit.", None, "a white silk suit"),
    ("I buy a yellow raincoat and put it on.", None, "a yellow raincoat"),
    ("I shave my head and change into a long black coat.", "shave their head", "a long black coat"),
])
def test_what_changes(action, hair, wear):
    new = makeover.asked(action)
    assert (new.get("hair"), new.get("wear")) == (hair, wear)


@pytest.mark.parametrize("action", ["I put on the kettle.", "I run a hand through my hair.", "I put on some music.", "I wear a police uniform.", "I put on a bulletproof vest.",
                                    'I say: "I cut my hair."', "I ask the woman in the red coat about the case.", "I take the man's coat.", "I put on a see-through shirt.",
                                    "I shake my head.", "I look at my hair in the mirror.", "I turn my head.", "I have a drink."])
def test_what_is_no_new_look(action):
    assert makeover.asked(action) == {}


async def test_the_portrait_follows_and_one_friend_notices_once(tmp_path):
    s, store, painter = _game(tmp_path), JSONFileSessionStore(tmp_path), _Composer()
    c, before = s.characters["p1"], s.characters["p1"].portrait_path
    s.in_combat = False
    assert "dyed red" in makeover.hear(s, "p1", "I get my hair cut short and dyed red.") and makeover.waiting(s, "p1")
    await handle_restyle(s, store, _Teller(), painter, None, "p1")
    assert c.portrait_path != before and before in c.portraits and not makeover.waiting(s, "p1") and "same face" in painter.edits[0][0] and "dyed red" in painter.edits[0][0]
    s.present = []
    assert makeover.noticed(s, "p1") == ""
    phone.add_contact(s, "p1", "Mama Sato")
    s.present = ["Mama Sato"]
    assert "Mama Sato sees" in makeover.noticed(s, "p1") and makeover.noticed(s, "p1") == "" and "dyed red" in makeover.line(s)
    store.save(s)
    assert store.load(s.session_id).characters["p1"].style["hair"]


async def test_nobody_is_in_their_own_picture_twice(tmp_path):
    from server import moments as pictures

    class Counts(_Teller):
        heads = [3, 2]

        async def look(self, image, question, schema):
            if "heads" in question:
                return {"people": self.heads.pop(0)}
            return await super().look(image, question, schema)
    s, client, painter = _game(tmp_path), Counts(), _Composer()
    s.present, s.log = ["Mama Sato"], ["p1: I sit down.", "Mama Sato holds out a cup of tea."]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    assert len(painter.asked) == 2 and "the older way" not in painter.asked and s.moments[-1]["with"] == "Mama Sato"
