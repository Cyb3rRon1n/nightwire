import pytest

from narrator.ooc import answer_ooc, is_ooc


def test_out_of_character_markers_and_undo_are_recognised():
    for text in ("(ooc) how do I check my inventory?", "OOC: what does Cool do?", "((brb))", "// how do rolls work", "undo that, I didn't mean to", "Undo"):
        assert is_ooc(text), text
    for text in ("I ask Mama Sato what's good tonight.", "I undo the knot on the bag.", "(I whisper) stay back"):
        assert not is_ooc(text), text


class _Judge:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []
    async def judge(self, messages, schema):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return self.answer


async def test_the_help_desk_answers_from_the_game_guide():
    judge = _Judge({"answer": "Your inventory is in the Status panel on the left."})
    assert await answer_ooc(judge, "(ooc) how do I check my inventory?") == "Your inventory is in the Status panel on the left."
    assert "character sheet" in judge.calls[0][0]["content"]  # the guide is in the system prompt


async def test_a_failed_help_desk_still_answers():
    assert "character sheet" in await answer_ooc(_Judge(error=RuntimeError("down")), "(ooc) where is my sheet?")


@pytest.mark.parametrize("text, kind", [
    ("> What am I supposed to do here?", "goal"), ("help", "goal"), ("> (ooc) how do I win this game?", "goal"), ("I'm lost.", "goal"),
    ("> I check what I have on me.", "pockets"), ("What do I have on me?", "pockets"), ("I check my pockets", "pockets"),
    ("I help Mama Sato.", None), ("Help me lift this crate, Hachi!", None), ("I check my phone.", None), ("I search the room.", None),
    ("What do I do with the case?", None), ("I ask Jun what I should do.", None), ("I search his pockets.", None)])
def test_a_stuck_newcomer_gets_the_goal_or_their_pockets_at_once(text, kind):
    from engine.character import CharacterSheet
    from engine.session import Session
    from narrator.ooc import quick_answer
    s = Session(session_id="s", active_objectives=["Pick up Jun's case"])
    s.characters["p1"] = CharacterSheet("p1", "Sam", "fixer", "streetkid", inventory=["phone", "folding knife"])
    answer = quick_answer(s, "p1", text)
    assert {None: answer is None, "goal": "Pick up Jun's case" in str(answer), "pockets": "phone, folding knife" in str(answer)}[kind]


def test_a_detective_gets_their_notes():
    from engine.character import CharacterSheet
    from engine.session import Session
    from narrator import mysteries
    from narrator.ooc import quick_answer
    s = Session(session_id="t", location="Low-city shrine", active_objectives=["Find Kenji Moro"], characters={"p": CharacterSheet("p", "Kit", "solo", "nomad")})
    assert "Find Kenji Moro" in quick_answer(s, "p", "> I write down what I know so far.") and "Nobody has told you" in quick_answer(s, "p", "> What do I know?")
    event, truth = next((e, t) for e, t in mysteries.truths().items() if t["says"])
    s.clues = {event: [truth["says"][0]["who"]]}
    seen = quick_answer(s, "p", "> I check my notes.")
    assert truth["says"][0]["line"] in seen and not any(x["line"] in seen for x in truth["says"][1:] if x["who"] != truth["says"][0]["who"])
    assert quick_answer(s, "p", "> I write down his number.") is None


def test_a_suggested_call_is_a_text(tmp_path):
    from engine import phone
    from narrator import ooc
    from tests.test_makeover import _game
    s = _game(tmp_path)
    s.present = []
    phone.add_contact(s, "p1", "Jun Arakawa", "fixer")
    assert ooc.by_phone(s, "p1", "I call Jun to ask about the case.") == "I text Jun: I wanted to ask about the case."
    assert ooc.texts(s, "p1", "I text Jun: I wanted to ask about the case.") == ("Jun Arakawa", "I wanted to ask about the case.")
    assert ooc.texts(s, "p1", "I call Jun and tell him I'm late.") == ("Jun Arakawa", "I'm late.")
    assert ooc.by_phone(s, "p1", "I call Jun") == "" and ooc.texts(s, "p1", "I call Jun") is None
    assert ooc.by_phone(s, "p1", "I call out to the cook.") is None and ooc.by_phone(s, "p1", "I look around.") is None
    s.present = ["Jun Arakawa"]
    assert ooc.by_phone(s, "p1", "I call Jun to ask about the case.") is None
