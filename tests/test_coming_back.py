"""Somebody back after days away has forgotten where they were (test 2027-01-02)."""
import pytest

from narrator import ooc
from tests.test_makeover import _game


def _back(tmp_path):
    s = _game(tmp_path)
    s.in_combat, s.location, s.present = False, "Low-city shrine", ["Daisuke"]
    s.active_objectives = ["Ask Mama Sato about the phone"]
    s.people = {"Daisuke": {"who": "man in a trench coat", "district": "Ikebe Low", "place": "Ikebe Low", "turn": 2}}
    s.log = ["p1: > I ring the shrine bell.", "Daisuke: She laughed. Then she was gone.", "[mood: sad]"]
    return s


@pytest.mark.parametrize("text", ["> Where was I?", "what was I doing?", "remind me", "recap", "what happened last time?", "I forgot what was going on", "I've forgotten everything", "I try to remember what happened"])
def test_a_reminder_comes_from_the_save(tmp_path, text):
    told = ooc.quick_answer(_back(tmp_path), "p1", text)
    assert all(x in told for x in ("Low-city shrine", "Daisuke", "I ring the shrine bell.", "Ask Mama Sato about the phone"))


def test_who_somebody_was(tmp_path):
    s = _back(tmp_path)
    assert "trench coat" in ooc.quick_answer(s, "p1", "who is daisuke?") and "She laughed." in ooc.quick_answer(s, "p1", "Who was Daisuke again?")
    assert ooc.quick_answer(s, "p1", "who is Hachi?") is None


@pytest.mark.parametrize("text", ["I forgot my umbrella", "what happened?", "who are you?", "I ask where he was", "I remember what happened to my brother"])
def test_words_for_the_story_stay_in_the_story(tmp_path, text):
    told = ooc.quick_answer(_back(tmp_path), "p1", text)
    assert told is None
