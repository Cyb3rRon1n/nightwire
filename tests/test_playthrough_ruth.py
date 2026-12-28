"""Bugs from the live playthrough of 2026-12-28 ("Ruth's first night")."""
import pytest

from narrator import first_job, promises
from narrator.movement import destination
from narrator.phone_reply import write_reply
from narrator.risk import asks


def test_carrying_something_to_a_place_goes_there():
    assert destination("> I text nobody and carry the case to Mama Sato's for a quick bowl of oden.") == destination("I go to Mama Sato's")
    assert destination("I bring the case to the docks") == "Kuroshio Docks"
    for stays in ('I tell Hachi: "Take it to the docks."', "I ask Hachi to bring the case to the docks", "I take a photo to show the docks"):
        assert destination(stays) is None, stays


def test_a_handover_the_story_skipped_is_said_in_plain_words():
    told = "Engine: Hachi is here and hands Ruth Jun's small sealed case now"
    assert "You take it" in first_job.missing(told, "Hachi's map is folded in her hand.")
    assert first_job.missing(told, "Hachi hands you the sealed case.") == ""
    assert "cash" in first_job.missing("Engine: Jun Arakawa is here.", "He nods.")
    assert first_job.missing("Engine: Jun Arakawa is here.", "He slides a wad of cash across the table.") == ""
    assert first_job.missing("", "Anything.") == ""


@pytest.mark.parametrize("text,yes", [("Who did you see at this crane?", True), ("> I ask Jun about work", True),
                                      ("I sit at the counter.", False), ("I take the task", False), ("I go to the yard and ask Goro about the wedge.", True)])
def test_a_plain_question_is_spotted(text, yes):
    assert asks(text) is yes


async def test_jun_knows_his_own_job_when_he_texts():
    seen = []

    class _C:
        async def judge(self, messages, schema):
            seen.append(messages[0]["content"])
            return {"reply": "Good work."}
    contact = {"name": "Jun Arakawa", "role": "fixer", "knows": []}
    await write_reply(_C(), contact, "curt", [], "Ruth", "That job is finished.")
    await write_reply(_C(), contact, "curt", [], "Ruth")
    assert "never contradict it: That job is finished." in seen[0] and "never contradict" not in seen[1]


def test_the_newest_goal_is_on_top_and_the_first_job_before_all():
    from engine.session import Session
    s = Session(session_id="x")
    s.active_objectives = ["Find Hachi's map location", "Ask Ayame about the crane's feed"]
    assert promises.goals(s)[0] == "Ask Ayame about the crane's feed"
    s.active_objectives = [promises.SECOND_STEP, *s.active_objectives]
    assert promises.goals(s)[0] == promises.SECOND_STEP
