"""Live, 2027-01-02: a sad stranger talked about the courier case, and one-word moves went nowhere."""
from narrator import hands, kindness, ooc, tongue
from tests.test_makeover import _game

FOUND = "I find somebody who looks sad and sit down next to them."


def test_a_sad_stranger_has_their_own_trouble_for_the_whole_scene(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.location, s.log = False, "Tenjō Heights", []
    first = kindness.note(s, "p1", FOUND)
    who = s.present[0]
    assert kindness.MARK in first
    assert who in first and s.people[who]["trouble"] in first
    s.log = [f"p1: > {FOUND}", "woman: Hm."]
    assert kindness.note(s, "p1", "I ask what happened.") == first and kindness.note(s, "p1", "I offer to walk them home.") == first
    assert kindness.note(s, "p1", "I ask Hachi about the case.") == ""
    s.log += ["p1: > I go to the Kuroshio Docks."]
    assert kindness.note(s, "p1", "I ask what happened.") == ""
    assert kindness.note(s, "p1", "I look sad.") == ""


def test_the_job_is_cut_from_their_words():
    assert kindness.only_theirs("You're asking the wrong question. You came for the case. I cooked for six.") == "I cooked for six."
    assert kindness.only_theirs("You don't get to ask for more. Some things are enough.") == ""
    assert kindness.only_theirs("You want to know more? You don’t get to know more. Not unless you pay.") == ""  # live, 2027-01-02
    assert kindness.only_theirs("I'll be here. Same time. Same place. Unless you pay.") == "I'll be here. Same time. Same place."
    assert kindness.only_theirs("You don’t ask who else knows. You ask who else needs to know. No one else saw it.") == "No one else saw it."


def test_one_word_is_a_move(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.present, s.log = False, ["Hachi", "Daichi Tanabe"], ["Daichi Tanabe: You look new.", "[mood: smile]"]
    say = lambda w: tongue.bare(s, "p1", w)
    assert say("hi") == "I say hello to Daichi Tanabe." and say("what?") == "I ask Daichi Tanabe what they mean."
    assert say("yes") == 'I say to Daichi Tanabe: "Yes."' and say("No!") == 'I say to Daichi Tanabe: "No."' and say("ok") == 'I say to Daichi Tanabe: "Okay."'
    assert say("go") and say("go") != "go" and say("look") is None and say("I go home.") is None
    s.present, s.log = [], []
    assert say("hi") == "I say hello to the nearest person." and say("no") is None and say("ok")


def test_not_knowing_what_to_do_is_a_question_to_the_game(tmp_path):
    s = _game(tmp_path)
    for text in ("idk what to do", "idk", "I don't know what to do", "not sure what to do here"):
        assert "Your goal" in (ooc.quick_answer(s, "p1", text) or "") or "Say what" in (ooc.quick_answer(s, "p1", text) or ""), text
    assert ooc.quick_answer(s, "p1", "I don't know") is None


def test_a_gift_to_a_stranger_leaves_the_pocket(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.present = False, []
    c = s.characters["p1"]
    c.inventory = ["phone", "transit card"]
    assert "the stranger" in hands.gives(s, "p1", "I say goodnight and give them my transit card.") and c.inventory == ["phone"]


def test_nothing_from_the_street_breaks_in_on_them(tmp_path, monkeypatch):
    from narrator import director
    s = _game(tmp_path)
    s.in_combat, s.location, s.quiet_turns, s.active_objectives, s.breather = False, "Tenjō Heights", 9, [], 0
    fired = []
    monkeypatch.setattr(director, "pick", lambda *a: "event")
    monkeypatch.setattr(director, "fire", lambda _s, e: fired.append(e))
    monkeypatch.setattr(director, "_player_turns", lambda _s: 40)
    s.log = [f"p1: > {FOUND}", "woman: Hm.", "p1: > I ask if there is somebody they can call."]
    director.tick(s, "p1", 100)
    assert not fired
    s.log, s.quiet_turns = ["p1: > I look at the rain."], 9
    director.tick(s, "p1", 100)
    assert fired


def test_a_plain_yes_gets_a_reply(tmp_path):
    from types import SimpleNamespace as N
    from server.narration import _left_unsaid
    s = _game(tmp_path)
    s.present = ["Hachi"]
    quiet = N(narration=[N(speaker="narrator", text="Her eyes flick to the conveyor belt.")])
    assert _left_unsaid(s, 'I say to Hachi: "Yes."', quiet) == "Hachi"
    assert _left_unsaid(s, 'I say to Hachi: "Yes."', N(narration=[N(speaker="Hachi", text="Good.")])) is None
    assert _left_unsaid(s, "I look at Hachi.", quiet) is None


def test_the_scene_is_between_two_people(tmp_path):
    from narrator import people
    s = _game(tmp_path)
    s.people = {"Daisuke": {"who": "man on a bench", "turn": 1}, "Tomoe": {"who": "woman", "turn": 2}}
    s.present = ["Daisuke"]
    t = "their mother no longer knew their name today"
    assert kindness.whose(s, t, "Daisuke") == "Daisuke" == kindness.whose(s, t, "stranger")
    assert people.mind(s, "Daisuke") == t
    s.present = ["Daisuke", "Tomoe"]
    assert kindness.whose(s, t, "Tomoe") is None and kindness.whose(s, t, "Tomoe, stranger") is None and kindness.them(s, t) == "Daisuke"
    assert people.mind(s, "Tomoe") != t
    s.present = []
    assert kindness.whose(s, t, "stranger") == "stranger"
    assert kindness.only_theirs("You don't get to know. Not unless you're willing to pay the price.") == ""


def test_the_picture_of_them_is_a_person_on_a_bench():
    from narrator import shot
    sad = shot.pov(shot.Shot("looks", shot.SAD), "", "alley, rain", "woman", False)
    assert "low bench" in sad and "eyes on us" not in sad and "arm's length" not in sad
    assert "exhales" not in shot.pov(shot.Shot("looks", "exhales"), "", "alley", "man", False)
    assert "scar" not in shot.pov(shot.Shot("looks", "", ("ring of scar",)), "", "alley")


def test_taking_them_somewhere_warm_is_still_the_same_scene(tmp_path):
    s = _game(tmp_path)
    s.in_combat, move = False, "I take him to Mama Sato's izakaya and buy us both a hot drink."
    s.log = ["p1: > I see an old man crying outside the pachinko hall and sit beside him."]
    assert kindness.begun(s, "p1", move)
    s.log.append(f"p1: > {move}")
    assert kindness.begun(s, "p1", "I ask what he will do tomorrow.")
    assert kindness.begun(s, "p1", "I ask Mama Sato for the bill.") is None


def test_they_keep_one_name_and_come_along(tmp_path):
    from narrator.cast import refresh
    s = _game(tmp_path)
    s.in_combat, s.location, s.cast_location = False, "Kuroshio Docks", "Kuroshio Docks"
    s.people = {"Tetsu": {"who": "vending machine", "what": "", "district": "Kuroshio Docks", "place": "Kuroshio Docks", "turn": 0, "weight": 1, "returned": None}}
    s.present, s.log = ["Tetsu"], []
    found = "I see an old woman crying outside the pachinko hall and sit beside her."
    kindness.note(s, "p1", found)
    (who,) = s.present
    assert who != "Tetsu" and s.people[who]["who"] == "old woman in tears"
    s.log = [f"p1: > {found}"]
    assert kindness.whose(s, s.people[who]["trouble"], "Tetsu") is None
    move = "I take her to Mama Sato's izakaya and buy us both a hot drink."
    s.location = "Mama Sato's izakaya"
    assert who in kindness.note(s, "p1", move) and who in s.present
    refresh(s, move)
    assert who in s.present and "Mama Sato" in s.present


def test_the_players_own_words_are_no_answer(tmp_path):
    from types import SimpleNamespace as N
    from server.narration import _drop_echo, _left_unsaid
    s = _game(tmp_path)
    s.in_combat, s.present = False, ["Mama Sato"]
    said = N(narration=[N(speaker="narrator", text="You nod."), N(speaker="Mama Sato", text="Yes.")])
    _drop_echo(said, 'I say to Mama Sato: "Yes."')
    assert [seg.speaker for seg in said.narration] == ["narrator"] and _left_unsaid(s, 'I say to Mama Sato: "Yes."', said) == "Mama Sato"
    kept = N(narration=[N(speaker="Mama Sato", text="Yes. Then sit.")])
    _drop_echo(kept, 'I say to Mama Sato: "Yes."')
    assert kept.narration


def test_kindness_to_somebody_known_is_no_business(tmp_path):
    from narrator import kindness
    from tests.test_makeover import _game
    s = _game(tmp_path)
    s.in_combat, s.present = False, ["Mama Sato", "Saeko Kirigaya"]
    assert kindness.cares(s, "I ask Saeko how long it has been since somebody asked how they are.") == "Saeko Kirigaya"
    s.log.append("Saeko Kirigaya: Three weeks.")
    assert kindness.cares(s, "I don't want anything from you. I just think nobody should eat alone.") == "Saeko Kirigaya"
    assert kindness.CARE in kindness.note(s, "p1", "I ask Saeko if we can do this again next week.")
    assert kindness.cares(s, "I ask Saeko about the case.") is None
    assert kindness.no_business("Three weeks since someone asked. If you want the case, find Ryo. He's in the docks.") == "Three weeks since someone asked."


def test_a_text_typed_in_the_story_is_sent(tmp_path):
    from engine import phone
    from narrator import ooc
    from tests.test_makeover import _game
    s = _game(tmp_path)
    s.present = []
    phone.add_contact(s, "p1", "Saeko Kirigaya", "creditor", pace=-1)
    for typed, words in (("I text Saeko: want to get tea with me?", "want to get tea with me?"), ("I text Saeko that I'm on my way", "I'm on my way"), ("I send a message to Saeko Kirigaya saying hello", "hello")):
        assert ooc.texts(s, "p1", typed) == ("Saeko Kirigaya", words), typed
    for other in ("I text Saeko", "I read the text from Saeko.", "I text Ana: hi", "I call Saeko and tell her hi."):
        assert ooc.texts(s, "p1", other) is None, other


async def test_the_answer_stands_in_the_story(tmp_path):
    from engine import phone
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_makeover import _game

    class Writer:
        async def judge(self, messages, schema):
            return {"reply": "Tea? An hour, then."}
    s = _game(tmp_path)
    s.present = []
    phone.add_contact(s, "p1", "Saeko Kirigaya", "creditor", pace=-1)
    await handle_action(s, Writer(), JSONFileSessionStore(tmp_path), None, None, "p1", {"text": "> I text Saeko: want to get tea with me?"})
    assert s.log[-1] == "[phone: Saeko Kirigaya: Tea? An hour, then.]" and not phone.unread(s, "p1").get("Saeko Kirigaya")
    assert "want to get tea" in str(s.npc_memory["Saeko Kirigaya"])


def test_kindness_warms_once(tmp_path):
    from engine import phone
    from narrator import kindness
    from tests.test_makeover import _game
    s = _game(tmp_path)
    s.in_combat, s.present = False, ["Mama Sato", "Saeko Kirigaya"]
    who = phone.add_contact(s, "p1", "Saeko Kirigaya", "creditor", pace=-1)
    asked = kindness.note(s, "p1", "I ask Saeko how are you")
    for _ in range(2):
        kindness.warms(s, "p1", asked)
    assert who["trust"] == 2.5
    kindness.warms(s, "p1", "I walk on.")
