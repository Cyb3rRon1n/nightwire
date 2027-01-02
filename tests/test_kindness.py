"""Live, 2027-01-02: a sad stranger talked about the courier case, and one-word moves went nowhere."""
from narrator import hands, kindness, ooc, tongue
from tests.test_makeover import _game

FOUND = "I find somebody who looks sad and sit down next to them."


def test_a_sad_stranger_has_their_own_trouble_for_the_whole_scene(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.location, s.log = False, "Tenjō Heights", []
    first = kindness.note(s, "p1", FOUND)
    assert kindness.MARK in first
    s.log = [f"p1: > {FOUND}", "woman: Hm."]
    assert kindness.note(s, "p1", "I ask what happened.") == first and kindness.note(s, "p1", "I offer to walk them home.") == first
    assert kindness.note(s, "p1", "I ask Hachi about the case.") == ""
    s.log += ["p1: > I go to the Kuroshio Docks."]
    assert kindness.note(s, "p1", "I ask what happened.") == ""
    assert kindness.note(s, "p1", "I look sad.") == ""


def test_the_job_is_cut_from_their_words():
    assert kindness.only_theirs("You're asking the wrong question. You came for the case. I cooked for six.") == "You're asking the wrong question. I cooked for six."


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
