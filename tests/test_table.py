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
    assert [c["text"] for c in s.suggestions["p2"]] == ["I look around.", "I say hello to Mama Sato.", "I go to the Courier depot to see Hachi."]


def test_what_the_game_says_itself_is_not_said_twice_in_short():
    r = Seg(narration=[Seg(speaker="narrator", text="Blind, but not quiet. The sergeant looks up.")])
    _drop_decided(r, "One of them beeps about it. Blind, but not quiet.")
    assert r.narration[0].text == "The sergeant looks up."


def test_a_note_about_a_face_is_not_read_out_but_a_greeting_is():
    from server.narration import _FACE_NOTE
    assert _FACE_NOTE.sub("", "Smirk, warm and knowing. Sit.") == "Sit."
    assert _FACE_NOTE.sub("", "Smile, stranger. No money.") == "Smile, stranger. No money."
