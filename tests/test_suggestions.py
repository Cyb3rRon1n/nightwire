import json

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.suggestions import LOOK_AROUND, allowed_skills, check_chips, suggest


def _rin(**kw):
    kw.setdefault("skills", {"hacking": 2, "persuasion": 1})
    return CharacterSheet(player_id="p1", name="Rin", role="netrunner", lifepath="streetkid", **kw)


_GOOD = {"skills": {"hacking": 3, "persuasion": 1}, "attributes": {"tech": 14}}


def _tagged(text, skill, attribute="presence", stakes="normal"):
    return {"text": text, "skill": skill, "attribute": attribute, "stakes": stakes}


def _plain(text):
    return {"text": text, "skill": "none", "attribute": "none", "stakes": "none"}


def test_a_good_set_keeps_one_plain_and_two_tagged_with_real_chances():
    chips = check_chips([_plain("I ask Mama Sato about the collector."),
                         _tagged("I talk the doorman down.", "persuasion"),
                         _tagged("I slice the door lock.", "hacking", "tech", "high")], _rin(**_GOOD), [])
    assert [c["text"] for c in chips] == ["I ask Mama Sato about the collector.", "I talk the doorman down.",
                                         "I slice the door lock."]
    assert chips[0]["skill"] is None
    assert chips[1] | {"id": "x"} == {"id": "x", "text": "I talk the doorman down.", "skill": "persuasion",
                                      "attribute": "presence", "stakes": "normal", "difficulty": "moderate"}
    assert chips[2]["difficulty"] == "hard" and chips[2]["attribute"] == "tech"
    assert len({c["id"] for c in chips}) == 3


def test_a_bad_tag_turns_the_chip_plain_and_an_empty_chip_is_dropped():
    chips = check_chips([_tagged("I juggle the knives.", "juggling"), {"text": "  "}], _rin(), [])
    assert [(c["text"], c["skill"]) for c in chips] == [("I juggle the knives.", None)]


def test_no_plain_chip_adds_look_around_and_keeps_two_tagged():
    raw = [_tagged("I talk my way in.", "persuasion"), _tagged("I hack the camera.", "hacking", "tech"),
           _tagged("I charm the guard.", "persuasion")]
    chips = check_chips(raw, _rin(), [])
    assert [c["text"] for c in chips] == [LOOK_AROUND, "I talk my way in.", "I hack the camera."]


def test_the_difficulty_cap_is_applied_when_the_chip_is_made():
    chips = check_chips([_plain("I wait."), _tagged("I jump the gap.", "athletics", "body", "high")],
                        _rin(skills={"athletics": 4}), ["high", "high"])
    assert chips[1]["stakes"] == "normal" and chips[1]["difficulty"] == "moderate"


def test_the_attribute_is_corrected_to_a_sensible_pair():
    chips = check_chips([_plain("I wait."), _tagged("I sneak past.", "stealth", "presence")], _rin(), [])
    assert chips[1]["attribute"] != "presence"  # ruleset/skills.py: no Stealth (Presence)


def test_a_bodiless_character_gets_no_physical_chips():
    ghost = _rin()
    ghost.bodiless = True
    chips = check_chips([_plain("I listen."), _tagged("I climb the crane.", "athletics", "body")], ghost, [])
    assert [c["text"] for c in chips] == ["I listen."]


def test_junk_answers_give_no_chips():
    assert check_chips(False, _rin(), []) == []
    assert check_chips([], _rin(), []) == []
    assert check_chips(["nope", {"text": ""}], _rin(), []) == []


async def test_suggest_asks_the_judge_with_the_scene_and_returns_the_chips():
    seen = {}

    class Judge:
        async def judge(self, messages, schema):
            seen.update(messages=messages, schema=schema)
            return {"plain": "I look at the menu.", "risky": [_tagged("I hack the till.", "hacking", "tech")]}

    raw = await suggest(Judge(), ["Mama Sato wipes the counter."], "Ikebe Low", _rin())
    assert raw == [_plain("I look at the menu."), _tagged("I hack the till.", "hacking", "tech")]
    prompt = seen["messages"][-1]["content"]
    assert "Mama Sato wipes the counter." in prompt and "Ikebe Low" in prompt


def test_suggestions_are_saved_and_loaded(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    session = Session(session_id="s1", suggestions={"p1": [{"id": "a", "text": "I wait."}]})
    store.save(session)
    assert store.load("s1").suggestions == {"p1": [{"id": "a", "text": "I wait."}]}


def test_a_chip_naming_a_place_or_person_the_scene_never_showed_is_dropped():
    # Chips soak 2026-11-18: "I slip into the clinic's back alley" from inside the izakaya.
    scene = "Mama Sato pours tea behind the izakaya counter."
    chips = check_chips([_plain("I ask Mama Sato about the collector."),
                         _tagged("I slip into the clinic's back alley.", "stealth", "reflexes"),
                         _tagged("I ask Old Hara for a discount.", "persuasion")], _rin(), [], scene)
    assert [c["text"] for c in chips] == ["I ask Mama Sato about the collector."]


def test_without_a_scene_nothing_is_dropped_for_names():
    chips = check_chips([_plain("I talk to Old Hara.")], _rin(), [])
    assert [c["text"] for c in chips] == ["I talk to Old Hara."]


def test_chips_are_fair_bets_no_extreme_and_one_hard_at_most():
    # Chips soak 2026-11-18: 4 of 9 tagged chips were Extreme, 4 Hard.
    chips = check_chips([_plain("I wait."), _tagged("I hack the panel.", "hacking", "tech", "extreme"),
                         _tagged("I talk my way in.", "persuasion", "presence", "high")], _rin(**_GOOD), [])
    assert [c["difficulty"] for c in chips[1:]] == ["hard", "moderate"]


def test_nobody_is_offered_a_hopeless_try():
    assert check_chips([_tagged("I hack the panel.", "hacking", "tech", "high")], _rin(), [])[1]["difficulty"] == "moderate"


def test_what_they_are_bad_at_is_offered_small():
    assert check_chips([_tagged("I climb the crane.", "athletics", "body")], _rin(), [])[1]["difficulty"] == "easy"


def test_two_risky_chips_never_test_the_same_skill():
    chips = check_chips([_plain("I wait."), _tagged("I hack the panel.", "hacking", "tech"),
                         _tagged("I hack the camera.", "hacking", "tech"),
                         _tagged("I talk my way in.", "persuasion")], _rin(), [])
    assert [c["skill"] for c in chips[1:]] == ["hacking", "persuasion"]


async def test_suggest_names_who_is_present():
    seen = {}

    class Judge:
        async def judge(self, messages, schema):
            seen["prompt"] = messages[-1]["content"]
            return {"plain": "I wait.", "risky": []}

    await suggest(Judge(), ["Mama Sato wipes the counter.", "Rain falls."], "Mama Sato's izakaya", _rin())
    assert "People here: Mama Sato." in seen["prompt"]
    await suggest(Judge(), ["Rain falls."], "Ikebe Low", _rin())
    assert "People here: nobody named." in seen["prompt"]


async def test_the_schema_makes_risky_chips_name_a_real_skill():
    # Browser check 2026-11-19: a sheet with no skills got three chips all tagged "none".
    judge = _Scripted(None)
    await suggest(judge, ["Rain falls on the pier."], None, _rin())
    for slot in ("person", "bold"):
        assert "none" not in judge.schema["properties"][slot]["properties"]["skill"]["enum"]


async def test_suggest_leaves_out_best_skills_for_an_empty_sheet_and_has_no_example_to_copy():
    seen = {}

    class Judge:
        async def judge(self, messages, schema):
            seen["prompt"] = messages[-1]["content"]
            return {"chips": "old shape"}

    assert await suggest(Judge(), ["Rain falls."], "Ikebe Low", _rin(skills={})) is None
    assert "best skills" not in seen["prompt"] and "ledger" not in seen["prompt"]


def test_a_chip_keeps_only_its_first_sentence():
    # Phone check 2026-11-19: "I hack the shrine's panel again. I bypass the security with Tech. If I fail, the
    # shrine's alarm triggers." - too wide for a phone and it tells the outcome.
    chips = check_chips([_plain("I step back. I leave through the side gate."),
                         _tagged("I hack the shrine's panel again. If I fail, the alarm triggers.", "hacking", "tech")],
                        _rin(), [])
    assert [c["text"] for c in chips] == ["I step back.", "I hack the shrine's panel again."]


async def test_suggest_names_the_tracked_cast_over_the_story():
    seen = {}

    class Judge:
        async def judge(self, messages, schema):
            seen["prompt"] = messages[-1]["content"]
            return {"plain": "I wait.", "risky": []}

    await suggest(Judge(), ["Mama Sato wipes the counter."], "Kuroshio Docks", _rin(), ["Hachi"])
    assert "People here: Hachi." in seen["prompt"]


class _Scripted:
    def __init__(self, answer):
        self.answer = answer

    async def judge(self, messages, schema):
        self.schema, self.prompt = schema, messages[-1]["content"]
        json.dumps(schema)  # plain JSON for Ollama
        return self.answer


_TEA = ["The tea house is tucked between two skybridges, its roof cracked.", "p1: I ask about the data broker.",
        "woman in kimono: Ask the one who runs the lanterns in the Loop."]


async def test_somebody_waiting_for_an_answer_gets_words_not_a_climb():  # the owner at the tea house, 2026-12-29
    judge = _Scripted({"answer": 'I ask, "Who runs them? A name."', "press": {"words": "You paid for this silence. So can I.", "skill": "persuasion", "stakes": "normal"},
                       "notice": {"text": "I... watch her hands on the cup.", "skill": "perception", "stakes": "low"}})
    raw = await suggest(judge, _TEA, "Tenjō Heights", _rin())
    assert "woman in kimono just spoke to Rin" in judge.prompt
    assert "athletics" not in json.dumps(judge.schema) and "melee" not in json.dumps(judge.schema)
    chips = check_chips(raw, _rin(), [], "\n".join(_TEA))
    assert [c["text"] for c in chips] == ["“Who runs them? A name.”", "“You paid for this silence. So can I.”", "I watch her hands on the cup."]
    assert [c["skill"] for c in chips] == [None, "persuasion", "perception"]


async def test_a_fighter_is_offered_the_fight():
    judge = _Scripted({"plain": "I step back.", "strike": {"text": "I hit his wrist.", "skill": "melee", "stakes": "normal"},
                       "escape": {"text": "I kick the crates over.", "skill": "athletics", "stakes": "normal"}})
    raw = await suggest(judge, ["The ganger lunges with a blade, his weight on the left foot."], "Ikebe Low", _rin(skills={"melee": 3}))
    assert "stance" in judge.prompt and [m["text"] for m in raw] == ["I step back.", "I hit his wrist.", "I kick the crates over."]


def test_a_skill_needs_something_to_use_it_on():
    quiet = allowed_skills(["She runs the lanterns. The tea is good."])
    assert "athletics" not in quiet and "ranged_combat" not in quiet and {"persuasion", "perception"} <= set(quiet)
    assert "hacking" in allowed_skills(["A camera turns on the crane."]) and "athletics" in allowed_skills(["A ladder leans on the wall."])


def test_nobody_is_offered_the_other_ones_words():
    scene = "fisherman: I come for the eel. You're the first new face in weeks. What's your name?"
    chips = check_chips([_plain("“I'm Mika. You're the first new face in weeks.”"), _tagged("“What do you fish for, really?”", "persuasion")], _rin(), [], scene)
    assert [c["text"] for c in chips] == [LOOK_AROUND, "“What do you fish for, really?”"]


def test_a_caught_wrist_is_no_gunshot():
    chips = check_chips([_tagged("I twist and catch his wrist mid-swing.", "ranged_combat")], _rin(), [], "")
    assert [c["skill"] for c in chips if c["skill"]] == ["melee"]
    chips = check_chips([_tagged("I draw and fire at the lamp.", "ranged_combat")], _rin(), [], "")
    assert [c["skill"] for c in chips if c["skill"]] == ["ranged_combat"]


def test_a_sentence_with_a_colon_is_nobody():
    from types import SimpleNamespace
    from narrator.suggestions import _talking_to
    me = SimpleNamespace(player_id="p1", name="Rook")
    for line in ('Your phone lights up. Jun: "Hachi won\'t hold that case forever."', "One thing will not leave you alone: ask at the shrine.",
                 "Jun Arakawa is counting on your promise: the case.", "Ōgane Heavy sweeps Kuroshio Docks: checkpoints go up."):
        assert _talking_to(["p1: > I go home and sleep.", "Your room is small.", line], me) is None
    assert _talking_to(["p1: > I wait.", "woman behind you: Hungry?"], me) == "woman behind you"
