"""A room to look around in, and two things the second group night showed (2026-12-30)."""
import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import crimescene, found, mysteries
from narrator.referee import _caught
from server.narration import refresh_friends


def _game(n=3):
    s = Session(session_id="c", location="Kuroshio Docks")
    for i, name in enumerate(("Noa", "Bo", "Kit")[:n]):
        s.characters[f"p{i}"] = CharacterSheet(f"p{i}", name, "solo", "nomad")
    s.active_objectives = [mysteries._lead("three-horns")]
    return s


def _look(s, who, action):
    told = crimescene.prepare(s, action)
    crimescene.tick(s, who, action)
    return told


def test_friends_split_up_and_put_it_together():
    s = _game()
    first = [crimescene.options(s, p)[0] for p in s.characters]
    assert len(set(first)) == 3
    for p, do in zip(s.characters, first):
        told = _look(s, p, do)
        assert told.line and told.who == ""
    assert any(l.startswith("[felt: Put together") for l in s.log) and any("Goro Bessho" in o for o in s.active_objectives)
    seen = crimescene.view(s)
    assert len(seen["found"]) == 3 and {p["room"] for p in seen["people"]} == {"Water's edge", "Pier", "Fish shed"}
    refresh_friends(s, "p0")
    assert [c["text"] for c in s.suggestions["p1"]] == ["I look at the gate to the yard."]


def test_own_words_work_and_a_find_is_found_once():
    s = _game(1)
    assert "ticket" in _look(s, "p0", "I search between the ice boxes in the shed").line
    assert _look(s, "p0", "I search between the ice boxes in the shed") is None
    assert crimescene.prepare(s, 'I say: "Look at that body!"') is None and crimescene.prepare(s, "I wait on the pier.") is None


def test_it_opens_only_there_and_only_until_it_is_solved():
    s = _game(1)
    s.location = "Ikebe Low"
    assert crimescene.view(s) is None and crimescene.options(s, "p0") == []
    s.location = "Kuroshio Docks"
    s.clues = {"three-horns": ["Goro Bessho"]}
    assert crimescene.view(s) is None
    assert crimescene.view(Session(session_id="n", location="Kuroshio Docks")) is None


@pytest.mark.parametrize("action,name", [
    ("I follow the back alley down into the old storm drain.", "old storm drain"), ("I sneak into an abandoned warehouse.", "abandoned warehouse"),
    ("I explore the flooded basement.", "flooded basement"), ("I look at the old storm drain.", None), ("I go to the warehouse door.", None),
    ('I say: "I go to the old ferry."', None), ("I walk past the hotel.", None), ("I go to the Capsule tower.", None)])
def test_the_player_is_there_before_a_word_is_told(action, name):
    s = _game(1)
    at = found.heads(s, action)
    assert (at and at.split(" · ")[0]) == name
    if at:
        s.location = at
        found.describe(s, "It is dark. Water drips.")
        assert s.found[name]["note"] == "It is dark. Water drips." and found.heads(s, action) is None and found.going(s, action) == at


@pytest.mark.parametrize("action,said,caught", [
    ("I tell Bo a secret: I used to work for Hoshikawa.", "Mama Sato: Don't think I won't know if you're lying.", False),
    ("I say I already paid.", "Wataru: You're lying. I have the book here.", True), ("I bluff the guard.", "He laughs.", True), ("I order noodles.", "She smiles.", False)])
def test_the_truth_is_no_lie(action, said, caught):
    assert _caught(action, said) is caught


def test_a_case_is_closed_by_its_answer_and_the_storyteller_knows_the_scene():
    from narrator import aims, promises
    s = _game(1)
    goal = s.active_objectives[0]
    promises.finish(s, goal)
    assert goal in s.active_objectives and "tarp" in aims.line(s)
    s.clues = {"three-horns": ["Goro Bessho"]}
    promises.finish(s, goal)
    assert goal not in s.active_objectives and "tarp" not in aims.line(s)


async def test_looking_on_the_pier_is_not_walking_to_hachis_pier_and_mei_lan_keeps_her_name(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    s = _game(1)
    await _call(s, _scripted_client([_say("Bo looks around.")]), "p0", {"text": "I follow the wet marks on the pier."}, tmp_path, tts_backend=FakeTTSBackend())
    assert s.location == "Kuroshio Docks" and "The wet marks" in s.searched["three-horns"] and any("four small wheels" in x for x in s.log)
    s = _game(1)
    s.location, s.active_objectives = "Club stage", []
    offer = next(o for o in mysteries.truths()["three-horns"]["offers"] if o["who"] == "Mei Lan")
    s.present = ["Mei Lan"]
    s.events_used = {e: 1 for e in mysteries.truths() if e != "three-horns"}
    told = mysteries.offer(s, 'I ask Mei Lan: "Do you have work for us?"')
    assert told and told.line == offer["line"]
    await _call(s, _scripted_client([_say(offer["line"], speaker="singer")]), "p0", {"text": 'I ask Mei Lan: "Do you have work for us?"'}, tmp_path, tts_backend=FakeTTSBackend())
    assert any(x.startswith("Mei Lan: Three horns") for x in s.log) and not any(x.startswith("singer:") for x in s.log)


def test_a_quote_that_was_never_opened():
    from server.narration import _speech_and_story
    assert _speech_and_story("The set’s not ready yet.' She glances at the curtain.") == [(True, "The set’s not ready yet."), (False, "She glances at the curtain.")]
    assert _speech_and_story("That's the dockers' problem. She knows.") == []


@pytest.mark.parametrize("event", list(crimescene.scenes()))
def test_every_scene_can_be_played_with_taps_alone_and_its_next_step_brings_the_answer(event):
    c = crimescene.scenes()[event]
    s = _game(1)
    s.active_objectives, s.events_used = [mysteries._lead(event)], {event: 1}
    for at in c["at"]:
        s.location = at
        assert crimescene.view(s)
    while options := crimescene.options(s, "p0"):
        assert _look(s, "p0", options[0]).exact
    assert c["next"] in s.active_objectives
    who = next(x["who"] for x in mysteries.truths()[event]["says"] if x["who"] in c["next"])
    s.present = [who]
    told = mysteries.telling(s, "I " + c["next"][0].lower() + c["next"][1:] + ".")
    assert told and told.who == who and told.solves


async def test_a_find_is_told_in_its_own_words(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    s = _game(1)
    await _call(s, _scripted_client([_say("Rain runs off the crane. A machine dragged the body here."), ]), "p0", {"text": "I follow the wet marks on the pier."}, tmp_path, tts_backend=FakeTTSBackend())
    assert not any("dragged" in x for x in s.log) and any(x.startswith("Rain runs off") for x in s.log) and any("four small wheels" in x for x in s.log)


def test_a_job_leaves_no_echo_in_the_goals():
    s = _game(1)
    assert mysteries.echoes(s, "Find three horns at Kuroshio Docks") and not mysteries.echoes(s, "Ask Hachi about the body")
    assert not mysteries.echoes(s, s.active_objectives[0]) and not mysteries.echoes(s, "Find the missing cat")


async def test_opening_a_letter_that_lies_there_is_never_refused(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    s = _game(1)
    s.location, s.active_objectives = "Harbor danchi", [mysteries._lead("paid-rent")]
    await _call(s, _scripted_client([_say("Rain ticks on the rail.")]), "p0", {"text": "I open one of the letters on the table."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "The letters" in s.searched["paid-rent"] and not any(x.startswith("[not possible") for x in s.log)


async def test_goro_is_at_his_bench_and_hands_out_his_own_job(tmp_path):
    from narrator import cast
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    s = _game(1)
    s.location, s.active_objectives = "Junkyard workshop", []
    cast.refresh(s, "I look around.")
    assert "Goro Bessho" in s.present
    s.events_used = {e: 1 for e in mysteries.truths() if e != "paid-rent"}
    await _call(s, _scripted_client([_say("Go talk to Hachi, she knows who pays the rent.", speaker="mechanic")]), "p0", {"text": 'I ask Goro Bessho: "Do you have work for us?"'}, tmp_path, tts_backend=FakeTTSBackend())
    assert any(x.startswith("Goro Bessho: Man in the Harbor danchi") for x in s.log) and not any(x.startswith("mechanic:") for x in s.log)


def test_an_answered_case_leaves_no_goals_and_no_buttons_behind():
    from server.narration import refresh_friends
    s = _game(2)
    s.location = "Harbor danchi"
    s.active_objectives = [mysteries._lead("paid-rent"), "Talk to Hachi about who pays the rent", "Ask Hachi about the crane"]
    s.suggestions = {"p1": [{"text": "I look at the letters on the table."}]}
    s.clues = {"paid-rent": ["Shinji Okubo"]}
    mysteries.close_solved(s)
    assert s.active_objectives == ["Ask Hachi about the crane"]
    assert mysteries.echoes(s, "Find Shinji's daughter on the ships") and not mysteries.echoes(s, "Find the missing cat")
    refresh_friends(s, "p0")
    assert s.suggestions["p1"][0]["text"] == "I look around."


async def test_a_bent_answer_does_not_close_a_case(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    s = _game(1)
    s.location, s.present, s.active_objectives = "Low-city shrine", ["Wataru Ono"], [mysteries._lead("train-settlement")]
    s.cast_location, s.events_used = s.location, {"train-settlement": 1}
    bent = "The Asahina kept Nishio for the Yomi Line. He never came back."
    await _call(s, _scripted_client([_say(bent, speaker="Wataru Ono")]), "p0", {"text": "I ask Wataru Ono about the clerk on the train."}, tmp_path, tts_backend=FakeTTSBackend())
    assert any("He was bringing us a paper" in x for x in s.log) and not any(bent[:20] in x for x in s.log if not x.startswith("["))
    assert mysteries.echoes(s, "Ask Wataru Ono about Nishio") and not mysteries.echoes(s, "Ask Wataru Ono about the lanterns")


def test_a_later_question_is_answered_from_the_truth():
    s = _game(1)
    s.location, s.present, s.active_objectives = "Low-city shrine", ["Wataru Ono"], []
    s.events_used, s.clues = {"train-settlement": 1}, {"train-settlement": ["Wataru Ono"]}
    told = mysteries.telling(s, "I ask Wataru Ono what was on the paper.")
    assert told and "last timetable" in told.note and not told.line
    assert mysteries.telling(s, "I ask Wataru Ono how the lanterns are lit.") is None


def test_no_button_twice():
    from narrator.suggestions import check_chips
    chips = check_chips([{"text": "“You knew him?”"}] * 2, _game(1).characters["p0"], [])
    assert [c["text"] for c in chips] == ["“You knew him?”"]
