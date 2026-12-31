"""What five live games in a row showed (the test playbook, 2026-12-30)."""
import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import aims, crimescene, mysteries, promises
from narrator.suggestions import in_danger
from narrator.world import kuroshio
from server import narration
from server.narration import _LOOSE_FACE


def _game(**kw):
    s = Session(session_id="b", location="Ikebe Low", **kw)
    s.characters["p1"] = CharacterSheet("p1", "Mia", "fixer", "street_kid")
    return s


@pytest.mark.parametrize("line,danger", [
    ("Wataru Ono: The debts you collect, blood is the last payment. Some are paid in a fight.", False),
    ("You wipe the blood from your lip.", False),
    ("The board says “knife fight tonight” in red.", False),
    ("The ganger lunges with a blade.", True),
    ("p1: > I punch the biggest man in the room.", True),
])
def test_only_what_happens_is_danger(line, danger):
    assert in_danger([line], _game().characters["p1"]) is danger


def test_the_case_in_hand_stands_above_the_offer_of_one():
    s = _game()
    ask, lead = aims.aims()["detective"]["goal"], mysteries._lead("paid-rent")
    s.active_objectives = [ask, lead]
    assert promises.goals(s)[0] == ask  # nobody gave it to them yet
    s.offers["paid-rent"] = "Goro Bessho"
    assert promises.goals(s) == [lead, ask]
    s.active_objectives.append(promises.FIRST_JOB)
    assert promises.goals(s)[0] != lead  # Jun's first job stays on top while it runs


def test_a_searched_room_leaves_no_button_with_a_friend():
    s = _game(active_objectives=[mysteries._lead("paid-rent")])
    s.location = "Harbor danchi"
    dos = crimescene.options(s)
    assert dos and not crimescene.over(s, [{"text": dos[0]}])
    crimescene.tick(s, "p1", dos[0])
    assert crimescene.over(s, [{"text": dos[0]}])


@pytest.mark.parametrize("told,kept", [
    ("The hand freezes. smirk The sergeant’s laugh is dry.", "The hand freezes. The sergeant’s laugh is dry."),
    ("Sad eyes.", ""),
    ("Her chopsticks clink. Smile.", "Her chopsticks clink. "),
    ("Her sad eyes follow you. A smirk is all you get.", "Her sad eyes follow you. A smirk is all you get."),
])
def test_a_face_note_is_not_a_line(told, kept):
    assert _LOOSE_FACE.sub("", told) == kept


def test_goro_is_the_only_mechanic_at_his_workshop():
    card = next(p.card for p in kuroshio().places if p.name == "Junkyard workshop")
    assert "Goro Bessho" in card and "The mechanic" not in card


def test_a_comparison_is_no_danger():
    assert not in_danger(["Her voice is cool, sharp as a blade.", "It cuts like a knife."], _game().characters["p1"])
    assert in_danger(["He pulls a knife, quick as a cat."], _game().characters["p1"])


@pytest.mark.parametrize("event", sorted(mysteries.truths()))
def test_every_mystery_is_solved_by_the_goal_button_alone(event):
    from narrator import clock, first_job
    from narrator.movement import destination, home_district, known_place
    s, goal = _game(), mysteries._lead(event)
    s.active_objectives, s.events_used[event] = [goal], 1
    for do in (d["do"] for d in crimescene.scenes().get(event, {}).get("spot", [])):
        s.searched.setdefault(event, {})[do] = "p1"
    seen = []
    for _ in range(9):
        step = first_job.next_move(s, "p1")
        assert step and step not in seen, (seen, step)
        seen.append(step)
        if step.startswith("I go to "):
            s.location = known_place(destination(step) or step[8:])
            s.present = [n.name for n in kuroshio().npcs if (clock.where(s, n.name) or n.home) == s.location]
            continue
        assert destination(step) is None  # asking is not walking off
        told = mysteries.telling(s, step)
        assert told and told.event == event, step
        s.clues.setdefault(event, []).append(told.who)
        if mysteries.solved(s, event):
            return
    raise AssertionError(seen)


def test_with_every_goal_done_there_is_still_a_way_on():
    from narrator import first_job
    s = _game()
    assert first_job.next_move(s, "p1") is None  # nothing done yet: their own first steps
    promises.note(s, promises.SECOND_STEP, "done")
    assert first_job.next_move(s, "p1").endswith("to see Jun.")
    s.present = ["Mama Sato"]
    step = first_job.next_move(s, "p1")
    assert step == 'I ask Mama Sato: "Do you have work for me?"' and mysteries.offer(s, step).lead
    s.in_combat = True
    assert first_job.next_move(s, "p1") is None


async def test_a_question_with_hacked_in_it_is_no_hacking(tmp_path, monkeypatch):
    s = _game(present=["Mei Lan"])
    s.events_used["mitsu-glitch"], s.active_objectives = 1, [mysteries._lead("mitsu-glitch")]
    seen = {}

    async def risky(*a):
        return True, "hacking"

    async def turn(*a, **kw):
        seen.update(kw)
    monkeypatch.setattr(narration, "assess", risky)
    monkeypatch.setattr(narration, "_run_turn", turn)
    monkeypatch.setattr(narration, "note_cast", lambda *a, **k: None)
    args = [s, None, None, None, None, "p1"]
    await narration.handle_action(*args, {"text": "> I ask Mei Lan who hacked Mitsu's feed."})
    assert seen["must_roll"] is False and seen["no_roll"] is True and seen["told"].who == "Mei Lan"
    await narration.handle_action(*args, {"text": "> I hack Mitsu's feed myself."})
    assert seen["must_roll"] is True


def test_a_stranger_has_something_plain_on_their_mind():
    from narrator import people, voices
    s = Session("g")
    s.people["Tomoe"] = {"who": "kid in a hoodie", "what": "gave a chip", "district": "Ikebe Low", "place": "", "turn": 1, "weight": 1, "returned": None}
    s.present = ["Tomoe"]
    block = voices.voice_block(s, "What debt do I owe?")
    assert people.mind(s, "Tomoe") in block and people.mind(s, "Tomoe") == people.mind(s, "Tomoe")
    assert people.mind(s, "Tomoe") not in s.voice_lines  # not a line to cut when they say it


async def test_a_stranger_answers_a_plain_question():
    from narrator import people
    from narrator.answers import answer
    s, asked = Session("g"), []
    s.people["Tomoe"] = {"who": "kid in a hoodie", "what": "gave a chip", "district": "Ikebe Low", "place": "", "turn": 1, "weight": 1, "returned": None}

    class C:
        async def judge(self, messages, schema):
            asked.append(messages[0]["content"])
            return {"answer": "The rent. It went up again."}
    assert await answer(C(), s, "Tomoe", "What is wrong?") == "The rent. It went up again."
    assert people.mind(s, "Tomoe") in asked[0] and "kid in a hoodie" in asked[0] and await answer(C(), s, "Nobody", "Hm?") == ""


@pytest.mark.parametrize("text,left", [
    ("You’re not the first to sit here. But you’re the first to listen. The noodles are cold.", "The noodles are cold."),
    ("Sit down, both of you. You're not the only one with ears.", "Sit down, both of you."),
    ("You're not the first to ask.", "You're not the first to ask."),
    ("Kid. You're not the only one with dreams. But dreams don't pay the rent.", "Kid. Dreams don't pay the rent."),
    ("She was not the first to leave the bar.", "She was not the first to leave the bar.")])
def test_nobody_is_told_they_are_not_the_first(text, left):
    from types import SimpleNamespace
    from server.narration import _tidy
    r = SimpleNamespace(narration=[SimpleNamespace(speaker="Tomoe", text=text, mood=None)])
    _tidy(r)
    assert r.narration[0].text.strip() == left


def _said(speaker, text):
    from types import SimpleNamespace
    r = SimpleNamespace(narration=[SimpleNamespace(speaker=speaker, text=text, mood=None)])
    narration._tidy(r)
    return [(s.speaker, s.text.strip()) for s in r.narration]


def test_slips_from_the_first_game_in_first_person():
    assert _said("Hachi", "The tide’s gone out.' Her status light flickers.") == [("Hachi", "The tide’s gone out."), ("narrator", "Her status light flickers.")]
    assert _said("Hachi", "The tide’s gone out. It's late.") == [("Hachi", "The tide’s gone out. It's late.")]
    assert _said("narrator", "The cranes loom like silent sentinels, their lights casting long shadows over the water.") == [("narrator", "The cranes loom like silent sentinels.")]


@pytest.mark.parametrize("does,rolls", [("I pick up a flat stone and throw it over the water.", False), ("I throw a stone at the guard.", True), ("I kick the guard's stone head.", True)])
async def test_a_stone_over_the_water_is_no_fight(does, rolls):
    from narrator import risk

    class C:
        async def judge(self, messages, schema):
            return {"risky": True, "risky_quote": does, "skill": "ranged_combat"}
    assert (await risk.assess(C(), does))[0] is rolls


async def test_a_full_card_is_asked_again(monkeypatch):
    import ollama
    from narrator import client
    c, asked = client.NarratorClient(), []

    async def chat(**kw):
        asked.append(kw)
        if len(asked) < 2:
            raise ollama.ResponseError("CUDA error: out of memory", 500)
        return {"message": {"content": "ok"}}

    async def no_wait(_):
        pass
    monkeypatch.setattr(c._client, "chat", chat)
    monkeypatch.setattr(client.asyncio, "sleep", no_wait)
    assert (await c._ask(model="m"))["message"]["content"] == "ok" and len(asked) == 2

    async def gone(**kw):
        asked.append(kw)
        raise ollama.ResponseError("model not found", 404)
    monkeypatch.setattr(c._client, "chat", gone)
    with pytest.raises(ollama.ResponseError):
        await c._ask(model="m")
    assert len(asked) == 3  # another fault is not repeated


def test_the_storyteller_reads_who_is_she():
    from narrator.world import card_text
    cards = {n.name: card_text(kuroshio(), n) for n in kuroshio().npcs}
    assert "Rin Kageyama (she/her)" in cards["Rin Kageyama"] and cards["Hachi"].count("she/her") == 1 and "(he/him)" in cards["Goro Bessho"]


@pytest.mark.parametrize("does,somebody", [("I walk up to the first person I see and ask: \"What is wrong?\"", True), ("I ask someone where the clinic is.", True), ("I ask Hachi about the case.", False)])
def test_somebody_on_the_street_can_be_asked(does, somebody):
    assert bool(narration._SOMEBODY.search(does)) is somebody


def test_an_invented_errand_does_not_hide_the_case_somebody_here_can_answer():
    from narrator import first_job
    s = _game()
    s.location, s.present = "Hanabira-chō", ["Mei Lan"]
    s.active_objectives, s.events_used["kuze-envelopes"] = ["Pay Mei Lan's invoice", mysteries._lead("kuze-envelopes")], 1
    assert first_job.next_move(s, "p1").startswith("I ask Mei Lan which door")
    s.present, s.location = [], "Mama Sato's izakaya"
    assert not (first_job.next_move(s, "p1") or "").startswith("I ask Mei Lan")


async def test_looking_around_is_not_offered_twice_in_a_row():
    s = _game(present=["Mei Lan"])
    s.log = ["p1: > I look around.", "Neon flickers over the bar."]

    class C:
        async def judge(self, messages, schema):
            return {"plain": "", "risky": [{"text": "I slip behind the bar.", "skill": "stealth", "attribute": "reflexes", "stakes": "low"}]}
    await narration.refresh_suggestions(s, C(), "p1")
    texts = [c["text"] for c in s.suggestions.get("p1", [])]
    assert texts[0] == "I ask Mei Lan what is going on here tonight." and "I look around." not in texts
