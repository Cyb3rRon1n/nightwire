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
        assert (aims.aims()["soldier"]["goal"] in s.active_objectives) == (n < 2)  # back for the next one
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


def test_only_doing_it_finishes_what_a_player_came_for():
    s = _game("soldier", present=("Captain Ide",))
    aims.hello(s, "p1")
    first = aims.aims()["soldier"]["goal"]
    s.active_objectives.append("Head to Hachi's watchlight")
    promises.finish(s, first)  # the referee
    assert promises.goals(s)[0] == first
    s.active_objectives.append("Stand guard at the Courier depot")  # the storyteller's own copy
    _does(s, "Captain Ide", "I ask Captain Ide for my orders.")
    task = aims.aims()["soldier"]["task"][0]["goal"]
    promises.finish(s, task)
    assert promises.goals(s) == [task, "Head to Hachi's watchlight"]


def test_a_sightseer_is_not_sent_away_and_new_leads_come_first():
    s = _game("explore")
    aims.hello(s, "p1")
    assert aims.at_ease(s, "You're not supposed to be here. The tea is good.") == "The tea is good."
    assert "supposed" in aims.at_ease(_game("crime"), "You're not supposed to be here.")
    s.active_objectives.append("Try the noodles in Ikebe Low")
    assert promises.goals(s)[0] == "Try the noodles in Ikebe Low"


def test_other_loot_is_not_the_loot_and_nobody_repeats_an_answer():
    import asyncio
    from narrator.answers import answer
    s = _game("crime", location="Pachinko back room")
    s.active_objectives = [aims.aims()["crime"]["task"][0]["goal"]]
    aims.tick(s, "p1", "I slip the note into my jacket.", ["success"])
    assert s.active_objectives
    s.log = ["Hachi: There is no train."]

    class Client:
        async def judge(self, messages, schema):
            return {"answer": "There is no train."}
    assert asyncio.run(answer(Client(), s, "Hachi", "I wait.")) == ""
    promises.add_lead(s, "She leans back in her chair")
    assert len(s.active_objectives) == 1


def test_a_medic_helps_people_one_after_another_and_learns():
    s = _game("healer", location="Old Hara's clinic", present=("Old Hara",))
    aims.hello(s, "p1")
    assert promises.goals(s)[0] == "Ask Old Hara who needs help tonight"
    for n, task in enumerate(aims.aims()["healer"]["task"]):
        s.location, s.present = "Old Hara's clinic", ["Old Hara"]
        assert _does(s, "Old Hara", first_job.next_move(s) if n else "I ask Old Hara if I can work at his clinic.").lead == task["goal"]
        s.location = task["at"]
        aims.tick(s, "p1", first_job.next_move(s), [])
        assert task["goal"] not in s.active_objectives and s.characters["p1"].unspent_skill_points == n + 1


@pytest.mark.parametrize("said,aim", [("I want to help sick people. I look for somebody who is hurt.", "healer"), ("I am a reporter.", "detective"), ("I want to help Jun with the case.", None)])
def test_saying_it_in_play_chooses_it(said, aim):
    s = _game(None)
    aims.hear(s, "p1", said)
    assert s.characters["p1"].aim == aim


def test_the_storyteller_gives_points_one_at_a_time():
    from narrator.tools import ApplyCharacterUpdate, _execute_apply_character_update
    s = _game(None)
    s.log = ["p1: > I look around."] * 10
    for _ in range(3):
        _execute_apply_character_update(s, ApplyCharacterUpdate(player_id="p1", skill_points_delta=2))
    assert s.characters["p1"].unspent_skill_points == 1


def test_the_storytellers_copy_of_a_job_goes_with_the_job():
    s = _game("healer", location="Harbor danchi")
    task = aims.aims()["healer"]["task"][0]
    s.active_objectives = [task["goal"], "Check the burned hand on the third floor", "Ask Goro about the wedge"]
    aims.tick(s, "p1", task["do"], [])
    assert "Check the burned hand on the third floor" not in s.active_objectives and "Ask Goro about the wedge" in s.active_objectives
    s.active_objectives = [task["goal"]]
    promises.add_lead(s, "Wrap the burned hand")
    promises.add_lead(s, "Talk to Goro at the Harbor danchi")
    assert s.active_objectives == [task["goal"], "Talk to Goro at the Harbor danchi"]
    assert aims.wants_orders("I go back to Old Hara and ask who else needs help.")


def test_honest_work_stays_honest():
    s = _game(location="Kuroshio Docks")
    s.active_objectives = [promises.FIRST_JOB]
    aims.hear(s, "p1", "I look for an honest job. No crime.")
    assert s.characters["p1"].aim == "work" and first_job.next_move(s) == "I go to Ikebe Low."
    for n, task in enumerate(aims.aims()["work"]["task"]):
        s.location, s.present = "Mama Sato's izakaya", ["Mama Sato"]
        ask = "I ask Mama Sato if she needs somebody to wash dishes." if not n else 'I ask Mama Sato: "Do you have work for me?"'
        assert _does(s, "Mama Sato", ask).lead == task["goal"]
        aims.tick(s, "p1", ask, [])
        assert task["goal"] in s.active_objectives  # asking is not doing
        if s.location != task["at"]:
            assert first_job.next_move(s) == f"I go to the {task['at']}."
        s.location = task["at"]
        assert first_job.next_move(s) == task["do"]
        aims.tick(s, "p1", task["do"], [])
        assert task["goal"] in s.tasks_done
