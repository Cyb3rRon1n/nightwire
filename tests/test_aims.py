import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import aims, first_job, mysteries, promises


def _game(aim="", location="Kuroshio Docks", present=()):
    s = Session(session_id="a", location=location)
    s.characters["p1"] = CharacterSheet("p1", "Noa", "techie", "nomad", aim=aim)
    s.present = list(present)
    return s


@pytest.mark.parametrize("words,aim", [
    ("I don't want a job tonight. I just want to wander and see the city.", "explore"), ("I am a detective. I look for a case to solve.", "detective"),
    ("I want to be a soldier. I look for a unit that will take me.", "soldier"), ("I'm a thief. I look for something worth stealing.", "crime"),
    ("I ask the detective what happened.", ""), ("I look around.", ""), ("I ask Jun: do you want to be a soldier?", "")])
def test_what_a_player_says_they_want_is_heard(words, aim):
    s = _game()
    s.active_objectives = [promises.FIRST_JOB]
    aims.hear(s, "p1", words)
    assert s.characters["p1"].aim == aim
    assert (promises.FIRST_JOB in s.active_objectives) == (not aim)
    if aim:
        assert aims.aims()[aim]["goal"] in s.active_objectives and any(l.startswith("[phone: ") for l in s.log)
        assert aims.line(s).startswith("What this player wants: Noa")


def test_the_explorer_is_shown_the_city_and_left_alone():
    s = _game("explore")
    aims.hello(s, "p1")
    assert aims.calm(s) and first_job.next_move(s).startswith("I go to")
    for d in aims.kuroshio().districts:
        s.location = d.name
        aims.tick(s, "p1", "I look around.", [])
    assert any("7 of 7 districts" in l for l in s.log) and not s.active_objectives


def _does(s, who, action):
    told = mysteries.offer(s, action)
    assert mysteries.spoken(s, told, [(who, told.line)])
    return told


def test_a_soldier_gets_orders_carries_them_out_and_rises():
    s = _game("soldier", present=("Captain Ide",))
    aims.hello(s, "p1")
    assert first_job.next_move(s) == "I report to Captain Ide and ask for my orders."
    for n, task in enumerate(aims.aims()["soldier"]["task"]):
        s.location, s.present = "Kuroshio Docks", ["Captain Ide"]
        assert _does(s, "Captain Ide", "I report to Captain Ide and ask for my orders.").lead == task["goal"]
        assert promises.goals(s) == [task["goal"]]
        s.location = task["at"]
        assert first_job.next_move(s) == task["do"]
        aims.tick(s, "p1", "I hum a song.", [])
        assert task["goal"] in s.active_objectives
        aims.tick(s, "p1", task["do"], [])
        assert task["goal"] not in s.active_objectives and any(task["rank"] in l for l in s.log)
    s.location, s.present = "Kuroshio Docks", ["Captain Ide"]
    assert "quiet one" in mysteries.offer(s, "I ask Captain Ide for my orders.").line


def test_a_thief_must_get_away_with_it():
    s = _game("crime", location="Club stage", present=("Ayame Tsuda",))
    aims.hello(s, "p1")
    task = aims.aims()["crime"]["task"][0]
    assert _does(s, "Ayame Tsuda", first_job.next_move(s)).lead == task["goal"]
    s.location = task["at"]
    assert aims.risky(s, task["do"]) and not aims.risky(s, "I look around.")
    aims.tick(s, "p1", task["do"], [])
    aims.tick(s, "p1", task["do"], ["failure"])
    assert task["goal"] in s.active_objectives
    aims.tick(s, "p1", task["do"], ["complication"])
    assert task["goal"] not in s.active_objectives


def test_a_detective_gets_a_case_with_an_answer():
    s = _game("detective", present=("Shinji Okubo",))
    aims.hello(s, "p1")
    assert _does(s, "Shinji Okubo", first_job.next_move(s)).event == "three-horns"
    assert aims.aims()["detective"]["goal"] not in s.active_objectives and len(s.active_objectives) == 1


def test_ayame_still_deals_in_mysteries_with_everyone_else():
    assert mysteries.offer(_game(location="Club stage", present=("Ayame Tsuda",)), "I ask Ayame: do you have work for me?").event == "crane-jam"


def test_it_is_all_saved(tmp_path):
    s = _game("soldier")
    s.seen, s.tasks_done = ["The Loop"], ["x"]
    store = JSONFileSessionStore(tmp_path)
    store.save(s)
    back = store.load("a")
    assert (back.characters["p1"].aim, back.seen, back.tasks_done) == ("soldier", ["The Loop"], ["x"])


def test_the_page_offers_the_same_choices():
    from pathlib import Path
    page = (Path(__file__).parents[1] / "frontend/src/app/nightwire/page.tsx").read_text(encoding="utf-8")
    for a in aims.aims().values():
        assert f'value: "{a["id"]}", label: "{a["label"]}", description: "{a["description"]}"' in page


@pytest.mark.parametrize("action,thing,ok", [
    ("I report back to Captain Ide.", "report", True), ("I pick the pocket of a rich man.", "pocket", True),
    ("I sneak in and take the page of names.", "page of names", True), ("I sell what I stole.", "what I stole", False), ("I fire my rocket launcher.", "rocket launcher", False)])
def test_what_a_thief_or_soldier_does_is_possible(action, thing, ok):
    from narrator.possible import sort_out
    s = _game("crime")
    s.active_objectives = ["Take the page of names from the Pachinko back room for Ayame"]
    missing = sort_out(s, "p1", action, [{"quote": action, "thing": thing, "kind": "carried", "everyday": False}]).missing
    assert (not missing) == ok and not any("the what" in m for m in missing)
