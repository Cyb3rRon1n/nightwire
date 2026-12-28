import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import first_job as job
from narrator import promises


def _game(place="Kuroshio Docks", present=()):
    s = Session(session_id="x", location=place)
    s.characters["p"] = CharacterSheet("p", "Mika", "solo", "nomad")
    s.active_objectives, s.present = [promises.FIRST_JOB], list(present)
    return s


@pytest.mark.parametrize("words", ["I ask Hachi for Jun's case.", "I tell Hachi that Jun sent me for the case.", "I pick up the sealed case.",
                                   "I take the package", "Hi, I'm here for the case"])
def test_hachi_hands_it_over(words):
    s = _game()
    assert "hands Mika" in job.step(s, "p", words, s.location)
    assert job.CASE in s.characters["p"].inventory and s.active_objectives == [promises.SECOND_STEP]
    assert job.step(s, "p", words, s.location) == ""  # only once


@pytest.mark.parametrize("words", ["I look around.", "I don't take the case.", "I ask what is going on.", "I leave the case there"])
def test_other_words_do_not(words):
    s = _game()
    assert job.step(s, "p", words, s.location) == "" and s.active_objectives == [promises.FIRST_JOB]


def test_nothing_away_from_hachi():
    s = _game("Mama Sato's izakaya")
    assert job.step(s, "p", "I ask for the case", s.location) == ""


@pytest.mark.parametrize("words, place", [("I take the case to Jun.", "Jun Arakawa's karaoke box"), ("I hand Jun the case and ask for my money.", None),
                                          ("I put the case on the table", None)])
def test_jun_takes_it_and_pays(words, place):
    s = _game()
    job.step(s, "p", "I take the case", s.location)
    s.location, s.present = ("Ikebe Low", []) if place else ("Hanabira-chō", ["Jun Arakawa"])
    assert "pays in cash" in job.step(s, "p", words, place or s.location)
    bag = s.characters["p"].inventory
    assert job.PAY in bag and job.CASE not in bag and s.active_objectives == []


def test_jun_is_wherever_he_is_at_this_hour(monkeypatch):
    s = _game()
    job.step(s, "p", "I take the case", s.location)
    monkeypatch.setattr(job.clock, "where", lambda session, name: "Pachinko back room" if name == "Jun Arakawa" else None)
    assert not job.speaks_of_case(s, "I scan the case.")
    assert "pays in cash" in job.step(s, "p", "I bring the case to Jun.", "Pachinko back room")
    assert job.speaks_of_case(s, "I scan the case.") and not job.speaks_of_case(s, "I ask about the crane.")


def test_not_handed_to_someone_else():
    s = _game()
    job.step(s, "p", "I take the case", s.location)
    s.location, s.present = "Hanabira-chō", ["Jun Arakawa", "Mei Lan"]
    assert job.step(s, "p", "I give the case to Mei Lan", s.location) == ""


def test_a_handover_the_story_wrote_counts():
    s = _game("Courier depot", ["Hachi"])
    job.after(s, "p", "She hands you a sealed package, its surface etched with a sigil.")
    assert job.CASE in s.characters["p"].inventory
    s = _game("Courier depot", ["Hachi"])
    job.after(s, "p", "Hachi: You have to take the case to Jun.")
    assert job.CASE not in s.characters["p"].inventory


def test_the_model_cannot_finish_the_job_on_its_own():
    s = _game()
    promises.finish(s, promises.FIRST_JOB)
    assert s.active_objectives == [promises.FIRST_JOB]


def test_copies_of_a_goal_are_not_added():
    s = _game()
    crane = "Find out who jammed the crane at Kuroshio Docks before Ōgane does"
    for lead in ("Look for Hachi at Kuroshio Docks", "Go to Kuroshio Docks to meet Hachi", "Find Hachi at courier depot", crane,
                 "Find who jammed the crane at Kuroshio Docks before Ōgane", "Take the case to Jun. Ask about the wine. Find Hachi.",
                 "Talk to Ayame at Kuroshio Docks", "Ask Jun about the wine"):
        promises.add_lead(s, lead)
    assert s.active_objectives == [promises.FIRST_JOB, crane, "Talk to Ayame at Kuroshio Docks", "Ask Jun about the wine"]
