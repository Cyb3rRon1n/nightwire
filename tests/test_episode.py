"""One whole night with an ending (narrator/episode.py)."""
import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import clock, director, episode, promises
from narrator.movement import destination


@pytest.fixture
def s():
    s = Session(session_id="a", location="Ikebe Low")
    s.characters["p1"] = CharacterSheet("p1", "Rin Vale", "solo", "nomad")
    episode.begin(s, "first-train")
    return s


def _play(s, action, *outcomes):
    """One turn as the server runs it."""
    s.location = destination(action) or s.location
    skill = episode.risky(s, action)
    told = episode.prepare(s, action)
    episode.tick(s, "p1", action, list(outcomes) if skill else [])
    return told


def _to_the_choice(s, daichi="success"):
    for action in (episode.options(s)[0],):
        assert _play(s, action).who == "Mr. Ueda"
    assert _play(s, episode.options(s)[0]).who == "the pawnbroker"
    assert episode.risky(s, episode.options(s)[0])
    _play(s, episode.options(s)[0], "success")
    assert "Mr. Ueda's knives" in s.characters["p1"].inventory
    assert _play(s, episode.options(s)[0]).who == "Daichi Tanabe"
    _play(s, episode.options(s)[0], daichi)
    assert len(episode.options(s)) == 3 and any("Saeko" in l for l in s.log)


@pytest.mark.parametrize("pick,daichi,outcomes,ending", [
    (0, "success", [], "out"), (0, "failure", [], "out_seen"), (1, "success", ["success"], "deal"), (2, "success", [], "sold")])
def test_taps_alone_reach_every_ending(s, pick, daichi, outcomes, ending):
    _to_the_choice(s, daichi)
    told = _play(s, episode.options(s)[pick], *outcomes)
    assert s.episode["ending"]["id"] == ending and not s.active_objectives
    assert (told is None) == (ending == "deal")
    assert sum(l.startswith("[ending: ") for l in s.log) == 1 and episode.options(s) == ["I go home and sleep."]


def test_a_refused_deal_goes_on_to_the_van(s):
    _to_the_choice(s)
    _play(s, episode.options(s)[1], "failure")
    assert episode.on(s) and _play(s, episode.options(s)[0]).who == "Tomo Kashiwagi"
    assert s.episode["ending"]["id"] == "out"


def test_dawn_comes_for_somebody_who_wanders_and_tomo_says_so(s):
    for _ in range(15):
        _play(s, "I look at the rain.")
    assert s.episode["ending"]["id"] == "late" and sum("Tomo" in l for l in s.log) >= 3


def test_losing_costs_time_and_never_stops_the_story(s):
    _play(s, episode.options(s)[0])
    _play(s, episode.options(s)[0])
    before = episode.clock_text(s)
    _play(s, episode.options(s)[0], "failure")
    assert episode.clock_text(s) != before and s.episode["beat"] == 1
    _play(s, episode.options(s)[0], "failure")
    assert s.episode["beat"] == 2 and "owing" in s.episode["marks"]


def test_nothing_else_competes_and_it_is_kept(s, tmp_path):
    promises.add_lead(s, "Find the missing cat")
    assert s.active_objectives == [episode._beat(s)["goal"]] and promises.held(s.active_objectives[0])
    clock.tick(s)
    assert "first train" in episode.line(s) and episode.view(s)["clock"] == "First train in 5 h 00"
    store = JSONFileSessionStore(tmp_path)
    store.save(s)
    assert store.load("a").episode == s.episode


def test_a_plain_game_has_no_night():
    plain = Session(session_id="b")
    assert not episode.on(plain) and episode.view(plain) is None and episode.options(plain) == [] and episode.line(plain) == ""


@pytest.mark.asyncio
async def test_picked_at_the_start_it_runs_and_the_city_goes_on_after(tmp_path):
    from narrator import aims, clock
    from server import narration as n
    from server.dispatch import handle_message
    s, store = Session(session_id="a"), JSONFileSessionStore(tmp_path)
    handle_message(s, {"type": "join", "character": {"player_id": "p1", "name": "Rin", "role": "solo", "lifepath": "nomad", "aim": "first-train"}}, "p1")

    class Down:
        async def respond(self, messages):
            raise ValueError("no storyteller in this test")
    await n.open_scene(s, Down(), store, None, None, "p1")
    assert episode.on(s) and s.characters["p1"].aim == "" and not any("Jun" in line for line in s.log)
    aims.hear(s, "p1", "I am a detective.")
    assert s.active_objectives == [episode._beat(s)["goal"]]
    episode._end(s, "deal")
    assert "never pays" in aims.line(s)
    clock.sleep(s, "p1")
    assert s.night == 2


async def test_a_bare_line_gets_a_room_around_it_and_jun_calls_the_evening_after(s, tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client
    line = episode._beat(s)["line"]
    await _call(s, _scripted_client([_say(line, speaker="Mr. Ueda")]), "p1", {"text": episode.options(s)[0]}, tmp_path, tts_backend=FakeTTSBackend())
    told = [x for x in s.log if "412 opens" in x or line in x]
    assert len(told) == 2 and "412 opens" in told[0]
    episode._end(s, "out")
    s.night = 2
    for _ in range(2):
        await _call(s, _scripted_client([_say("Rain falls on the tin roofs.")]), "p1", {"text": "I look at the rain."}, tmp_path, tts_backend=FakeTTSBackend())
    assert sum(x.startswith("[phone: Jun Arakawa") for x in s.log) == 1 and promises.FIRST_JOB in s.active_objectives


def test_tomo_never_sends_the_same_text_twice(s):
    for _ in range(14):
        _play(s, "I look at the rain.")
    texts = [line for line in s.log if line.startswith("[phone: Tomo")]
    assert len(texts) == len(set(texts)) == 3


def test_a_cat_gets_no_name_and_mr_ueda_keeps_his():
    from narrator import people
    from server.narration import _SENTENCE
    plain = Session(session_id="c", location="Stacked block")
    assert people.meet(plain, "stray cat", "it watches") is None and not plain.people
    assert _SENTENCE.split("You lead Mr. Ueda out. The cat eats.") == ["You lead Mr. Ueda out.", "The cat eats."]


def test_only_the_engine_knows_the_time_and_the_ending():
    s = Session(session_id="x", location="Ikebe Low")
    s.characters["p1"] = CharacterSheet("p1", "Kai", "solo", "streetkid")
    episode.begin(s, "first-train")
    assert episode.tame(s, "The cat purrs. But you won't make it.") == "The cat purrs."
    assert episode.tame(s, "He leans back. The knives are gone, and the story is yours to carry.") == "He leans back."
    assert episode.tame(s, "The knives are on the table.") == "The knives are on the table."
    s.episode["ending"] = {"id": "out"}
    assert "make it" in episode.tame(s, "The cat purrs. But you won't make it.")
