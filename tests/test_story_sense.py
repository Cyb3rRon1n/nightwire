"""Beginner playtest 2026-12-27, findings 7-12 and 15: the story keeps to what the player did and where they are."""
import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import director, memory, people
from narrator.cast import absent_speakers, keep_away_keepers
from narrator.client import NarrationSegment
from narrator.movement import seek, wanders
from narrator.referee import ground


def _session(place="Ikebe Low", **kw):
    s = Session(session_id="s", location=place, **kw)
    s.characters["p1"] = CharacterSheet("p1", "Sam", "fixer", "streetkid")
    return s


@pytest.mark.parametrize("action, where", [
    ("> I go and find Jun.", "Jun Arakawa's karaoke box"), ("I look for Old Hara", "Old Hara's clinic"), ("I want to find Kenji Moro", "The Loop"),
    ("I ask Tomoe where to find Jun.", None), ("I try to find out who Jun is.", None), ("I find a quiet corner.", None),
    ("I look for Daichi", None),  # he lives in this district: no trip needed
    ("> I take the case to Jun.", "Jun Arakawa's karaoke box"), ("I bring the sealed case back to Jun Arakawa", "Jun Arakawa's karaoke box"),
    ("I take the case to Old Hara.", "Old Hara's clinic"), ("I bring up the case to Jun", None), ("I take a photo to remember Jun", None), ("I go to sleep", None),
    ("I wonder how to find Jun.", None), ("I find the door", None)])
def test_going_to_find_someone_goes_there(action, where):
    got = seek(action, _session())
    assert got is None if where is None else (got or "").lower() == where.lower()


def test_no_trip_to_someone_already_here_and_the_hour_counts():
    s = _session(present=["Jun Arakawa"])
    assert seek("I find Jun", s) is None
    s = _session(stretch=3)  # small hours: he counts the take at the pachinko
    assert seek("I find Jun", s) == "Pachinko back room"


def test_met_people_are_found_where_they_were():
    s = _session(people={"Fumi": {"who": "cook", "what": "x", "district": "Ikebe Low", "place": "Low-city shrine", "turn": 0, "weight": 1, "returned": None}})
    assert seek("I look for Fumi", s) == "Low-city shrine"


def test_a_question_does_not_cross_the_city():
    assert wanders("I want to earn some money. Who has work?", "Ikebe Low", "Kuroshio Docks")
    assert not wanders("I walk to the docks", "Ikebe Low", "Kuroshio Docks")
    assert not wanders("Who has work?", "Ikebe Low", "Old Hara's clinic")


def test_people_from_other_districts_do_not_answer():
    s = _session()
    assert absent_speakers(s, "Who has work?", ["narrator", "Jun Arakawa", "Hachi", "a stranger"]) == ["Hachi", "Jun Arakawa"]
    assert absent_speakers(s, "I call Jun", ["Jun Arakawa"]) == []
    assert keep_away_keepers(s, [("narrator", 1), ("Hachi", 2)]) == [("narrator", 1)]


@pytest.mark.parametrize("said, kept", [
    ("smirk You're not the first to ask.", "You're not the first to ask."), ("neutral: You're early.", "You're early."),
    ("smile “Sit.”", "“Sit.”"), ("Sad song, this one.", "Sad song, this one."), ("smile at me again and I'll hit you.", "smile at me again and I'll hit you.")])
def test_the_face_is_not_spoken(said, kept):
    from server.narration import _tidy
    class R: narration = [NarrationSegment(speaker="Jun Arakawa", text=said)]
    _tidy(R)
    assert R.narration[0].text == kept


def test_a_line_that_is_only_a_face_goes():
    from server.narration import _tidy
    class R: narration = [NarrationSegment(speaker="narrator", text="He waits."), NarrationSegment(speaker="Tomoe", text="smirk")]
    _tidy(R)
    assert [s.text for s in R.narration] == ["He waits."]


def test_the_engine_s_words_are_no_one_s_memory():
    s = _session()
    v = ground(s, {"new_person": "man in a hoodie"}, "Engine: opening scene. Sam is in Ikebe Low.", "A man in a hoodie grabs you.\nman in a hoodie: You got a minute?", "Sam")
    assert "Engine" not in v["new_person"] and v["new_person"].startswith("man in a hoodie: ")


def test_a_fact_said_in_full_replaces_the_shorter_one():
    s = _session()
    memory.remember(s, "Tomoe", "offered a job"); memory.remember(s, "Tomoe", "offered the party a job")
    memory.remember(s, "Tomoe", "paid"); memory.remember(s, "Tomoe", "offered a job")
    assert [f["text"] for f in s.npc_memory["Tomoe"]] == ["offered the party a job", "paid", "offered a job"]


def test_an_event_is_told_when_it_leaves_a_goal():
    s = _session("Kuroshio Docks")
    crane = next(e for e in director.events() if e["id"] == "crane-jam")
    director.fire(s, crane)
    assert crane["text"] in s.log and crane["lead"] in s.active_objectives


def test_a_man_gets_a_man_s_name():
    s = _session(people={"Goro": {"who": "x", "what": "", "district": "Ikebe Low", "place": None, "turn": 0, "weight": 1, "returned": None}})
    assert people._fresh_name(s, "Ikebe Low", "man in a hoodie") == "Daisuke"
    assert people._fresh_name(s, "Ikebe Low", "woman with a cane") == "Tomoe"


@pytest.mark.parametrize("said", ["Smirk, neutral", "smirk", "(smile)", "Neutral."])
def test_mood_words_alone_are_no_line(said):
    from server.narration import _FACE
    assert _FACE.sub("", said) == ""


def test_a_goal_is_done_only_when_the_scene_shows_it_and_leads_on():
    from narrator.promises import FIRST_JOB
    s = _session("Kuroshio Docks", active_objectives=[FIRST_JOB, "Find Fumi"])
    v = ground(s, {"objective_done": FIRST_JOB}, "I go and find Jun.", "You step onto the docks, the air thick with salt.")
    assert v["objective_done"] == ""
    v = ground(s, {"objective_done": FIRST_JOB}, "I take the case.", "Hachi hands you the sealed case.")
    assert v["objective_done"] == FIRST_JOB
    from narrator import first_job  # the case itself moves this goal on, not the referee
    first_job.after(s, "p1", "Hachi hands you the sealed case.")
    assert s.active_objectives == ["Bring the sealed case to Jun's karaoke box in Hanabira-chō", "Find Fumi"]


def test_old_hara_s_chrome_ya_is_his_clinic():
    from narrator.movement import known_place
    assert known_place("Old Hara’s chrome-ya") == "Old Hara's clinic"


def test_a_capital_smirk_before_speech_goes_and_ordinary_words_stay():
    from server.narration import _FACE
    assert _FACE.sub("", "Smirk. 'Who I talk to? Everybody.'") == "'Who I talk to? Everybody.'"
    assert _FACE.sub("", "Sad. But true.") == "Sad. But true."
    assert _FACE.sub("", "Smirking, he waits.") == "Smirking, he waits."


def test_the_example_lead_is_not_a_goal():
    s = _session("Hanabira-chō", present=["Jun Arakawa"])
    v = ground(s, {"new_lead": "Talk to Jun Arakawa about the Yomi Line data"}, "I go and find Jun.", "Jun Arakawa: Got a job for you.")
    assert v["new_lead"] == ""


def test_the_job_in_hand_outlives_new_leads():
    from narrator.promises import FIRST_JOB, add_lead
    s = _session(active_objectives=[FIRST_JOB])
    for i in range(6):
        add_lead(s, f"Lead {i}")
    add_lead(s, "Old Hara: patching chrome")
    assert s.active_objectives == [FIRST_JOB, "Lead 2", "Lead 3", "Lead 4", "Lead 5"]
    assert [j["text"] for j in s.journal] == ["Lead 0", "Lead 1"]
