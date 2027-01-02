"""A new look during play (owner, 2027-01-01)."""

import pytest

from engine import phone
from engine.persistence import JSONFileSessionStore
from narrator import makeover
from server.dispatch import handle_message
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


async def test_picked_on_the_page_from_the_same_face_and_back_at_once(tmp_path):
    s, store, painter = _game(tmp_path), JSONFileSessionStore(tmp_path), _Composer()
    c, face = s.characters["p1"], s.characters["p1"].portrait_path
    s.in_combat, s.log = False, []
    c.figure = {"of": face, "outfit": "a grey coat", "front": face}

    async def ask(**what):
        handle_message(s, {"type": "restyle", **what}, "p1")
        if makeover.waiting(s, "p1"):
            await handle_restyle(s, store, _Teller(), painter, None, "p1")
    await ask(hair="long silver hair")
    silver = c.portrait_path
    assert silver != face and c.figure["of"] == silver and c.figure["outfit"] == "a grey coat" and "new" not in c.style and not s.moments  # nobody knew the old hair yet
    await ask(wear="a yellow raincoat")
    both = c.portrait_path
    assert c.looks[both] == {"of": face, "hair": "long silver hair", "wear": "a yellow raincoat"} and "silver" in painter.edits[-2][0] and "raincoat" in painter.edits[-2][0]
    drawn = len(painter.edits)
    await ask(wear="")
    assert c.portrait_path == silver and c.figure["of"] == silver
    await ask(hair="")
    assert c.portrait_path == face and c.figure["of"] == face and not c.style.get("hair") and makeover.line(s) == ""
    handle_message(s, {"type": "choose_portrait", "path": both}, "p1")
    assert c.figure["of"] == both and "raincoat" in makeover.line(s) and len(painter.edits) == drawn and not makeover.waiting(s, "p1")
    store.save(s)
    assert store.load(s.session_id).characters["p1"].looks == c.looks


async def test_picked_during_the_story_a_friend_notices_and_silly_things_are_refused(tmp_path):
    s = _game(tmp_path)
    c = s.characters["p1"]
    s.in_combat, s.log = False, ["p1: I sit down."]
    for bad in ({"wear": "a bulletproof vest"}, {"wear": "a see-through shirt"}, {}):
        with pytest.raises(ValueError):
            handle_message(s, {"type": "restyle", **bad}, "p1")
    handle_message(s, {"type": "restyle", "hair": "short red hair"}, "p1")
    assert c.style["new"] == {"hair": "short red hair"} and makeover.waiting(s, "p1")
    s.in_combat = True
    with pytest.raises(ValueError):
        handle_message(s, {"type": "restyle", "hair": "blue"}, "p1")


async def test_the_face_is_kept_however_many_looks(tmp_path):
    s, store, painter = _game(tmp_path), JSONFileSessionStore(tmp_path), _Composer()
    c, face = s.characters["p1"], s.characters["p1"].portrait_path
    s.in_combat = False
    for n in range(12):
        handle_message(s, {"type": "restyle", "hair": f"colour number {n}"}, "p1")
        await handle_restyle(s, store, _Teller(), painter, None, "p1")
    assert len(c.portraits) == 9 and face in c.portraits and all(look["of"] == face for look in c.looks.values()) and set(c.looks) <= {face, *c.portraits}


def test_over_the_wire_a_failed_drawing_says_so_and_the_old_look_stays(tmp_path):
    from fastapi.testclient import TestClient
    from server.app import create_app

    class Breaks(_Composer):
        async def edit(self, images, prompt, size=None, angles=0.0):
            if "green" in prompt:
                raise RuntimeError("out of memory")
            return await super().edit(images, prompt, size, angles)
    s, store = _game(tmp_path), JSONFileSessionStore(tmp_path)
    s.in_combat = False
    store.save(s)
    face = s.characters["p1"].portrait_path
    with TestClient(create_app(store, _Teller(), Breaks(), _Teller(), opening_scene=False)) as web, web.websocket_connect(f"/ws/{s.session_id}/p1") as ws:
        def until(done):
            for _ in range(8):
                if done(got := ws.receive_json()):
                    return got
            raise AssertionError("never came")
        until(lambda m: m["type"] == "state")
        ws.send_json({"type": "restyle", "hair": "long hair, dyed green"})
        assert "couldn't be drawn" in until(lambda m: m["type"] == "error")["message"]
        ws.send_json({"type": "restyle", "hair": "short hair, dyed blue"})
        me = until(lambda m: m["type"] == "state" and m["characters"]["p1"]["portrait_path"] != face and not m["characters"]["p1"]["style"]["draw"])["characters"]["p1"]
    assert me["style"]["hair"] == "short hair, dyed blue" and me["looks"][me["portrait_path"]]["of"] == face


def test_in_the_clothes_shop_buying_is_wearing(tmp_path):
    from narrator.movement import destination
    assert destination("I go to the clothes shop.") == makeover.SHOP == destination("I walk to Second Sleeve in Hanabira-chō.")
    assert makeover.asked("I buy the long red coat.") == {} and makeover.asked("I buy the long red coat.", True) == {"wear": "the long red coat"}
    assert makeover.asked("I take a look at the jackets.", True) == {} and makeover.asked("I buy a bulletproof vest.", True) == {}
    s = _game(tmp_path)
    s.in_combat = False
    assert "tailor says" in makeover.hear(s, "p1", "I buy the long red coat.", makeover.SHOP)


def test_whoever_is_asked_about_clothes_names_the_shop(tmp_path):
    s = _game(tmp_path)
    s.location = "Mama Sato's izakaya"
    assert makeover.SHOP in makeover.where(s, "I ask Mama Sato where a person buys a really good jacket in this city.")
    assert makeover.SHOP in makeover.where(s, "Who sells good coats around here?")
    assert makeover.where(s, "I ask where Hachi is.") == "" and makeover.where(s, "I ask who the woman in the red coat is.") == ""


def test_trying_on_a_few_is_still_looking():
    assert makeover.asked("I try on a few coats in front of the mirror.", True) == {}
    assert makeover.asked("I put on some old sunglasses.") == {"wear": "some old sunglasses"} or makeover.asked("I put on some old sunglasses.") == {}


def test_a_goal_to_go_somewhere_ends_on_arrival():
    from engine.session import Session
    from narrator import promises
    s = Session(session_id="arrive")
    s.active_objectives = ["Go to Second Sleeve in Hanabira-chō", "Go to Second Sleeve to ask about the letter", "Find Hachi"]
    promises.arrived(s, "Second Sleeve")
    assert s.active_objectives == ["Go to Second Sleeve to ask about the letter", "Find Hachi"]


def test_the_tailor_is_nobody_from_the_streets_outside(tmp_path):
    from narrator.world import kuroshio, locals_line, select_cards
    s = _game(tmp_path)
    s.location, s.present, s.log = makeover.SHOP, [], []
    told = " ".join(select_cards(kuroshio(), s, "I look at the coats.", 3000))
    assert "The tailor" in told and "Mitsu" not in told and locals_line(kuroshio(), s) == ""
    s.location = "Hanabira-chō"
    assert locals_line(kuroshio(), s)


def test_the_tailor_helps_and_the_same_clothes_are_one_tap_away(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.location, s.log = False, makeover.SHOP, ["p1: > I go to the clothes shop."]
    assert makeover.advice(s, "p1", "I look at the lamp.") == ""
    note = makeover.advice(s, "p1", "I ask the tailor what would suit me.")
    s.log.append("p1: > I ask the tailor what would suit me.")  # the buttons come after the move is in the log
    taps = makeover.options(s, "p1")
    assert len(set(taps)) == 2 and all(t.removeprefix("I buy ").rstrip(".") in note and makeover.asked(t, True).get("wear") for t in taps)
    assert "plain black suit" in makeover.advice(s, "p1", "I tell the tailor I have a funeral tomorrow and nothing to wear.")
    s.log.append("p1: > I tell the tailor I have a funeral tomorrow.")
    assert makeover.options(s, "p1")[0] == "I buy the plain black suit."
    s.characters["p1"].style["wear"] = "the plain black suit"
    assert not any("plain black suit" in t for t in makeover.options(s, "p1"))
    for g in (*makeover._RAILS, *makeover._SOLEMN):
        assert makeover.asked(f"I buy {g}.", True) == {"wear": g}
    s.location = "Hanabira-chō"
    assert makeover.options(s, "p1") == []


async def test_the_tailor_answers_when_the_story_forgets(tmp_path):
    from narrator.answers import answer
    s = _game(tmp_path)
    s.location = makeover.SHOP

    class _Says:
        async def judge(self, messages, schema):
            assert "Second Sleeve" in messages[0]["content"]
            return {"answer": "The black suit. It forgives a bad night."}
    assert await answer(_Says(), s, makeover.TAILOR, "what would suit me") == "The black suit. It forgives a bad night."
    s.location = "Hanabira-chō"
    assert await answer(_Says(), s, makeover.TAILOR, "what would suit me") == ""


def test_the_buttons_follow_what_she_said(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.location = False, makeover.SHOP
    s.log = ["Rika: The brown suede jacket.", "p1: > I ask the tailor what suits me for a date.", "Rika: That's not for a date, the cream linen.", "[mood: smile]", "Rika: The date? That’s for the green bomber."]
    assert makeover.options(s, "p1") == ["I buy the green bomber jacket.", "I buy the cream linen suit."]
    s.log[2:] = ["Rika: The grey coat? The black wool coat is better."]
    assert makeover.options(s, "p1") == ["I buy the long black wool coat.", "I buy the grey coat with a high collar."]
    s.log[2:] = ["Rika: Sit down, it's raining."]
    assert len(makeover.options(s, "p1")) == 2
    assert "On her table" in makeover.advice(s, "p1", "I thank the tailor and ask what she mends tonight.")
    assert makeover.advice(s, "p1", "I look at the lamp.") == ""
