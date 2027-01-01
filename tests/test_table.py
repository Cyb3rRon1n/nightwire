"""Three players in one scene (live test 2026-12-30)."""
from types import SimpleNamespace as Seg

import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import table
from server.narration import _drop_decided, refresh_friends


def _game():
    s = Session(session_id="t", location="Ikebe Low")
    for p, n in (("p0", "Noa"), ("p1", "Bo"), ("p2", "Kit")):
        s.characters[p] = CharacterSheet(p, n, "solo", "nomad")
    return s


@pytest.mark.parametrize("who,action,told,right", [
    ("p2", "I punch the pipe to see if it rings.", "Noa punches the pipe, the sound echoing through the drain. A dull thud.", "Kit punches the pipe, the sound echoing through the drain. A dull thud."),
    ("p2", "I climb up onto the roof.", "Noa climbs onto the roof. Noa holds their breath.", "Kit climbs onto the roof. Kit holds their breath."),
    ("p0", "I look around.", "Noa looks up. Kit moves silently, their boots barely making a sound. They spot an alcove. Rain falls.", "Noa looks up. Rain falls."),
    ("p1", "I go to the izakaya.", "Noa, Bo, and Kit step inside. Kit’s eyes narrow. The eel is hot.", "Noa, Bo, and Kit step inside. The eel is hot."),
    ("p1", "I follow Noa.", "Noa follows the alley.", "Noa follows the alley."),
    ("p0", "I hide.", "Rain. Bo watches from the shadows. If they run, they fall. He waits. A man turns. He smokes.", "Rain. If they run, they fall. A man turns. He smokes."),
    ("p0", "I look around.", "Noa scans the roof. Kit, below, crouches low. They wait.", "Noa scans the roof."),
    ("p1", "I wait.", "Kit waits too.", "Bo waits too.")])
def test_the_turn_is_told_as_the_turn_of_who_took_it(who, action, told, right):
    text = [Seg(speaker="narrator", text=told)]
    table.keep_to_turn(_game(), who, action, text)
    assert text[0].text == right


def test_somebody_who_plays_alone_reads_everything():
    s = _game()
    del s.characters["p1"], s.characters["p2"]
    text = [Seg(speaker="narrator", text="Kit waves.")]
    table.keep_to_turn(s, "p0", "I wave.", text)
    assert text[0].text == "Kit waves." and table.note(s, "p0") == ""


def test_friends_get_buttons_for_the_place_they_are_in_now():
    s = _game()
    s.suggestions = {"p2": [{"text": "I approach the vendor."}, {"text": "I go to the Courier depot to see Hachi.", "goal": True}]}
    refresh_friends(s, "p0")
    assert s.suggestions["p2"][0]["text"] == "I approach the vendor."
    s.present = ["Mama Sato"]
    refresh_friends(s, "p0", moved=True)
    assert [c["text"] for c in s.suggestions["p2"]] == ["I go to the Courier depot to see Hachi.", "I look around.", "I say hello to Mama Sato."]


def test_what_the_game_says_itself_is_not_said_twice_in_short():
    r = Seg(narration=[Seg(speaker="narrator", text="Blind, but not quiet. The sergeant looks up.")])
    _drop_decided(r, "One of them beeps about it. Blind, but not quiet.")
    assert r.narration[0].text == "The sergeant looks up."


def test_a_note_about_a_face_is_not_read_out_but_a_greeting_is():
    from server.narration import _FACE_NOTE
    assert _FACE_NOTE.sub("", "Smirk, warm and knowing. Sit.") == "Sit."
    assert _FACE_NOTE.sub("", "Smile, stranger. No money.") == "Smile, stranger. No money."


def test_somebody_who_wants_to_be_alone_is_left_alone():
    s = _game()
    assert table.alone(s, "p0", "I don't want to talk to anybody. I find a quiet corner and watch the rain.")
    s.log = ["p0: > I don't want to talk to anybody. I find a quiet corner.", "Rain.", "p0: > I write a poem about the rain."]
    assert table.alone(s, "p0", "I feed a stray cat.") and not table.alone(s, "p1", "I feed a stray cat.")
    assert not table.alone(s, "p0", "I ask the vendor for skewers.") and not table.alone(s, "p0", "I go to Mama Sato's izakaya.")
    s.log.append('p0: > I say hello to the vendor.')
    assert not table.alone(s, "p0", "I sit down.")
    assert not table.alone(_game(), "p0", "I don't want to talk to Jun Arakawa about it.") and not table.alone(_game(), "p0", "I don't see anybody.")


def test_the_one_who_walks_up_anyway_is_cut():
    s = _game()
    s.present = ["Tomoe"]
    text = [Seg(speaker="narrator", text="The rain falls in slow lines. Tomoe watches, eyes narrowing."), Seg(speaker="Tomoe", text="You're feeding me.")]
    table.leave_be(s, text)
    assert [(t.speaker, t.text) for t in text] == [("narrator", "The rain falls in slow lines.")]
    only = [Seg(speaker="Tomoe", text="Skewers!")]
    table.leave_be(s, only)
    assert only


def test_a_misspelled_known_name_is_not_a_new_person_and_a_promise_is_no_goal():
    from narrator import people, promises
    s = _game()
    assert people.has_a_name(s, "Watar, the shrine keeper") and not people.has_a_name(s, "Quiet vendor with a cart")
    assert promises._THREAT.search("Tomoe will show where it's hiding")


def test_whoever_gave_the_job_hears_the_answer():
    from narrator import mysteries
    s = _game()
    s.location, s.present, s.events_used = "Mama Sato's izakaya", ["Mama Sato"], {"ikebe-blackout": 1}
    tell = "I go back and tell Mama Sato what I found out."
    assert mysteries.report(s, tell) is None
    s.clues = {"ikebe-blackout": ["Wataru Ono", "Nagi Sumida"]}
    told = mysteries.telling(s, tell, going=True)
    assert told.who == "Mama Sato" and "welded" in told.note and not told.line
    assert mysteries.echoes(s, "Tell Mama Sato about the hatch")


def test_a_walk_on_stays_behind_and_quiet_text_stays_quiet():
    s = _game()
    s.log = ["street vendor: You want a drink?", "p0: > I go."]
    text = [Seg(speaker="narrator", text="Lanterns."), Seg(speaker="Mama Sato", text="Sit."), Seg(speaker="street vendor", text="Now you got a drink.")]
    table.left_behind(s, "I go to Mama Sato's izakaya.", text)
    assert [t.speaker for t in text] == ["narrator", "Mama Sato"]
    s.present = ["Daisuke"]
    text = [Seg(speaker="narrator", text="The cat eats. Daisuke watches a screen. He doesn't look up. No one follows. Rain falls.")]
    table.leave_be(s, text)
    assert text[0].text == "The cat eats. Rain falls."


def test_a_case_is_not_done_before_anybody_answered_and_tea_is_no_order():
    from narrator import aims, mysteries, promises
    s, lead = _game(), mysteries._lead("ringing-phone")
    s.active_objectives = [lead]
    promises.finish(s, lead)
    assert s.active_objectives == [lead]
    s.clues = {"ringing-phone": ["Old Hara"]}
    promises.finish(s, lead)
    assert s.active_objectives == []
    assert not aims.wants_orders("I go to Mama Sato's izakaya and order a tea.") and aims.wants_orders("I ask Captain Ide for my orders.")


def test_no_button_with_only_i():
    from narrator.suggestions import check_chips
    assert [c["text"] for c in check_chips([{"text": "I ..."}, {"text": "I look up."}], _game().characters["p0"], [])] == ["I look up."]


@pytest.mark.parametrize("action, friend", [
    ("I ask Kit why they came to this city.", "Kit"), ('I tell Noa: "I owe somebody a life."', "Noa"), ("I quietly explain it to Kit.", "Kit"),
    ("I ask Mama Sato about Kit.", None), ('I shout "ask Kit" at the wall.', None), ("I follow Kit.", None)])
def test_players_answer_for_themselves(action, friend):  # Mama Sato answered for Kit (live, 2026-12-31)
    s = _game()
    assert table.spoken_to(s, "p1", action) == friend
    if friend:
        told = [Seg(speaker="narrator", text="Bo leans in. Rain ticks on the roof."), Seg(speaker="Mama Sato", text="You came here because you’re running, child.")]
        table.only_the_room(s, "p1", friend, told)
        assert [x.speaker for x in told] == ["narrator"]
        told = [Seg(speaker="Mama Sato", text="You are running, child.")]
        table.only_the_room(s, "p1", friend, told)
        assert told[0].speaker == "narrator" and "running" not in told[0].text


def test_a_failed_climb_stays_failed():
    s = _game()
    s.log = ["p0: > I climb the fire escape to the roofs.", "The rung groans.", "Noa rolls Athletics (Body) vs Moderate: a failure (8 +0 +0 = 8 vs 9).", "You fall."]
    assert "climb the fire escape" in table.still_failed(s, "p0") and table.still_failed(s, "p1") == ""
    s.log += ["p0: > I stand up.", "It hurts."]
    assert table.still_failed(s, "p0") == ""


def test_nobody_guesses_what_a_player_is():
    s = _game()
    s.present = ["Wataru Ono"]
    text = [Seg(speaker="narrator", text="Kit leans close, her voice low. She points at the lanterns. The keeper bows. She waits. His cables hum.")]
    table.no_guessed_gender(s, text)
    assert text[0].text == "Kit leans close, their voice low. Kit points at the lanterns. The keeper bows. She waits. His cables hum."
    s.present = ["Hachi"]
    text[0].text = "Kit looks at Hachi, her coat dark."
    table.no_guessed_gender(s, text)
    assert text[0].text == "Kit looks at Hachi, her coat dark."
    text[0].text = "Noa hands Bo the knife. It’s a thing that belongs to him now."
    table.no_guessed_gender(s, text)
    assert text[0].text == "Noa hands Bo the knife. It’s a thing that belongs to them now."
