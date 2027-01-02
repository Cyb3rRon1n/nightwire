import pytest

from engine import phone
from engine.character import CharacterSheet as Character
from engine.session import Session
from server.phone_turns import deliver_due, handle_text


class Judge:
    def __init__(self, exc=None):
        self.exc, self.calls = exc, 0

    async def judge(self, messages, schema):
        self.calls += 1
        if self.exc:
            raise self.exc
        return {"reply": "ok then"}


def _session(role, trust=None):
    s = Session(session_id="s")
    s.characters["p1"] = Character(player_id="p1", name="Rook", role="solo", lifepath="streetkid")
    c = phone.add_contact(s, "p1", "Mika", role)
    if trust is not None:
        c["trust"] = trust
    return s


def _texts(s):
    return s.phone["p1"]["threads"]["Mika"]


async def test_partner_at_trust_5_answers_at_once():
    s = _session("partner", 5)
    await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "hi"})
    assert [m["text"] for m in _texts(s)] == ["hi", "ok then"]


async def test_creditor_reply_arrives_on_the_third_later_turn():
    s = _session("creditor", 3)  # delay 1+2 = 3
    j = Judge()
    await handle_text(s, j, "p1", {"to": "Mika", "text": "hi"})
    assert _texts(s)[1]["text"] is None
    await deliver_due(s, j, "p1")
    await deliver_due(s, j, "p1")
    assert _texts(s)[1]["text"] is None
    await deliver_due(s, j, "p1")
    assert _texts(s)[1]["text"] == "ok then"


async def test_words_stay_out_of_the_log_and_the_world_event_is_queued():
    s = _session("partner", 5)
    await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "secret words"})
    assert not any("secret" in line for line in s.log)
    assert s.pending_world_events == ["Rook quietly texts someone on their phone."]
    assert s.phone["p1"]["contacts"]["Mika"]["knows"] == ["secret words"]


async def test_knows_keeps_the_last_20():
    s = _session("partner", 5)
    for i in range(25):
        await handle_text(s, Judge(), "p1", {"to": "Mika", "text": f"t{i}"})
    assert s.phone["p1"]["contacts"]["Mika"]["knows"][0] == "t5"
    assert len(s.phone["p1"]["contacts"]["Mika"]["knows"]) == 20


@pytest.mark.parametrize("to,text", [("Nobody", "hi"), ("Mika", "  "), ("Mika", "x" * 501)])
async def test_bad_texts_are_refused(to, text):
    s = _session("partner", 5)
    with pytest.raises(ValueError):
        await handle_text(s, Judge(), "p1", {"to": to, "text": text})
    assert _texts(s) == []


async def test_hostile_enemy_gets_no_reply():
    s = _session("enemy")
    await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "hi"})
    assert len(_texts(s)) == 1


async def test_failing_writer_still_posts_the_fallback():
    s = _session("creditor", 5)  # delay 1
    s.characters["p1"].installments_owed = 1
    j = Judge(RuntimeError("down"))
    await handle_text(s, j, "p1", {"to": "Mika", "text": "hi"})
    await deliver_due(s, j, "p1")
    assert _texts(s)[1]["text"] == "Payment's due."


def _checkin_session(turn):
    s = _session("partner", 4)
    s.phone["p1"]["turn"] = turn
    s.phone["p1"]["last_unprompted"] = -99
    return s


async def test_close_contact_checks_in_when_quiet_and_rate_limits():
    s = _checkin_session(10)
    await deliver_due(s, Judge(), "p1")
    assert [m["text"] for m in _texts(s)] == ["ok then"]
    assert _texts(s)[0]["sender"] == "Mika"
    s.phone["p1"]["turn"] = 13  # 2 turns later (advance +1): rate limit blocks a second one
    del _texts(s)[0]
    await deliver_due(s, Judge(), "p1")
    assert _texts(s) == []


async def test_no_checkin_before_8_quiet_turns():
    s = _checkin_session(5)
    await deliver_due(s, Judge(), "p1")
    assert _texts(s) == []
    s2 = _checkin_session(10)
    phone.post(s2, "p1", "Mika", "me", "hi", 8)  # last message turn 8 (recent)
    s2.phone["p1"]["threads"]["Mika"][0]["turn"] = 8
    await deliver_due(s2, Judge(), "p1")
    assert len(_texts(s2)) == 1


async def test_a_fixer_asked_for_work_answers_next_turn():
    # Playthrough 2026-11-07: Jun answered a request for work 6 turns later.
    s = _session("fixer", 0)
    await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "Need work. Got a job for me?"})
    assert _texts(s)[-1]["deliver_at"] == s.phone["p1"]["turn"] + 1


async def test_small_talk_with_a_fixer_keeps_the_usual_delay():
    s = _session("fixer", 0)
    await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "how are you"})
    assert _texts(s)[-1]["deliver_at"] > s.phone["p1"]["turn"] + 1


async def test_a_text_leaves_the_suggestions_and_is_told_once():
    """Back from the phone there was nothing left to tap (live, 2027-01-02): a text changes nothing in the scene."""
    s = _session("partner", 5)
    s.suggestions["p1"] = [{"id": "c1", "text": "I wait."}]
    for _ in range(2):
        await handle_text(s, Judge(), "p1", {"to": "Mika", "text": "hi"})
    assert s.suggestions["p1"] and len(s.pending_world_events) == 1


async def test_a_contact_asleep_answers_when_they_wake():
    # The night clock: Jun sleeps at first train, so even a fixer asked for work waits until he wakes.
    s = Session(session_id="s")
    s.characters["p1"] = Character(player_id="p1", name="Rook", role="solo", lifepath="streetkid")
    phone.add_contact(s, "p1", "Jun Arakawa", "fixer")["trust"] = 5
    s.stretch = 4
    await handle_text(s, Judge(), "p1", {"to": "Jun Arakawa", "text": "any work?"})
    for _ in range(3):
        await deliver_due(s, Judge(), "p1")
    assert s.phone["p1"]["threads"]["Jun Arakawa"][-1]["text"] is None
    s.stretch = 0  # the next evening
    await deliver_due(s, Judge(), "p1")
    assert s.phone["p1"]["threads"]["Jun Arakawa"][-1]["text"] == "ok then"


async def test_the_first_two_contacts_answer_at_once():
    """"Is this job dangerous?" had no answer, and Saeko never said who she was (live, 2027-01-02)."""
    from narrator import promises
    s = _session("friend")
    phone.add_contact(s, "p1", "Saeko Kirigaya", "creditor", pace=-1)
    phone.add_contact(s, "p1", "Jun Arakawa", "fixer")
    s.active_objectives = [promises.FIRST_JOB]
    for who in ("Saeko Kirigaya", "Jun Arakawa"):
        await handle_text(s, Judge(), "p1", {"to": who, "text": "who is this?"})
        assert s.phone["p1"]["threads"][who][-1]["text"] == "ok then", who


async def test_two_texts_get_one_answer_after_the_second():
    s = _session("stranger")
    for text in ("hi", "are you there?"):
        await handle_text(s, Judge(), "p1", {"to": "Mika", "text": text})
    assert [m["text"] for m in _texts(s)] == ["hi", "are you there?", None]


def test_what_they_know_when_they_write():
    from server.phone_turns import _about, _owed
    s = _session("friend")
    assert "Kuze-gumi" in _about("Saeko Kirigaya") and "throttle" not in _about("Saeko Kirigaya") and _about("Mika") == ""
    assert "owes nothing" in _owed(s.characters["p1"])
    s.characters["p1"].installments_owed = 2
    assert "owes 2 installments" in _owed(s.characters["p1"])
