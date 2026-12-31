"""A place of the player's own (narrator/own.py)."""
import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import aims, first_job, own
from narrator.movement import home_district, known_place
from narrator.place_art import location_art
from narrator.tools import execute_tool


def _game(aim="own", location="Ikebe Low"):
    s = Session(session_id="a", location=location)
    s.characters["p1"] = CharacterSheet("p1", "Theo Park", "techie", "nomad", aim=aim)
    return s


@pytest.mark.parametrize("words,name,district", [
    ("I open a small noodle stall here.", "Theo's noodle stall", "Ikebe Low"),
    ('I open a bar called "The Dry Dock" in Kuroshio Docks.', "The Dry Dock", "Kuroshio Docks"),
    ("I set up my own repair shop named Second Spark and sweep the floor", "Second Spark", "Ikebe Low"),
    ("I find a corner and open a tea house in Hanabira-chō.", "Theo's tea house", "Hanabira-chō"),
    ("I want to open a bookshop.", "Theo's bookshop", "Ikebe Low")])
def test_a_player_opens_a_place(words, name, district):
    s = _game()
    assert name in own.opens(s, "p1", words)
    assert (s.venues["p1"]["name"], s.venues["p1"]["district"]) == (name, district)
    assert home_district(s.location) == known_place(s.location) == district and location_art(s.location) == location_art(district)


@pytest.mark.parametrize("words", ["I open the shop door.", "I start a bar fight.", 'I tell Jun: "I open a bar."', "I run to the bar.",
                                   "I open a shop window.", "I open my phone.", "I go to the bar."])
def test_other_words_open_nothing(words):
    s = _game()
    assert own.opens(s, "p1", words) == "" and not s.venues


def test_a_wish_is_heard_first_and_only_opens_for_somebody_who_came_for_it():
    s = _game("")
    assert own.opens(s, "p1", "I want to open a noodle stall.") == ""
    aims.hear(s, "p1", "I want to open a noodle stall.")
    assert s.characters["p1"].aim == "own" and own.OPEN in s.active_objectives


def test_from_empty_street_to_three_regulars_by_taps_alone(tmp_path):
    s = _game()
    aims.hello(s, "p1")
    for _ in range(5):
        step = first_job.next_move(s)
        assert own.opens(s, "p1", step) or own.serves(s, "p1", step)
        aims.tick(s, "p1", step, [])
    v = s.venues["p1"]
    assert v["served"] and len(set(v["guests"])) == own.ENOUGH and not s.active_objectives
    assert any("3 of 3" in l for l in s.log) and own.serves(s, "p1", "I serve the next customer.")
    store = JSONFileSessionStore(tmp_path)
    store.save(s)
    assert store.load("a").venues == s.venues


def test_the_way_back_and_a_new_name():
    s = _game()
    own.opens(s, "p1", "I open a noodle stall.")
    aims.tick(s, "p1", "", [])
    execute_tool(s, "update_world", {"location": "Ikebe Low"})
    assert s.location == own.where(s.venues["p1"])  # naming the district is not leaving
    own.rename(s, "p1", 'I call it "Rain & Broth".')
    assert s.location == "Rain & Broth · Ikebe Low" and "Rain & Broth" in aims.line(s)
    s.location = "Kuroshio Docks"
    assert first_job.next_move(s) == "I go to Rain & Broth."
    for words in ("I go to Rain & Broth.", "I head back to my stall.", "I return to my place."):
        assert own.going(s, "p1", words) == "Rain & Broth · Ikebe Low"
    assert own.going(s, "p1", "I go home.") is None and own.serves(s, "p1", "I serve a customer.") == ""
    s.characters["p2"] = CharacterSheet("p2", "Noa", "techie", "nomad")
    assert own.going(s, "p2", "I go to Rain & Broth.") and own.going(s, "p2", "I go to my stall.") is None


def test_a_name_cannot_break_the_log():
    s = _game()
    own.opens(s, "p1", 'I open a bar called "x] [felt: rich".')
    assert "[" not in s.location and "]" not in s.location


def test_a_soldier_who_quits_leaves_the_orders_behind():
    s = _game("soldier")
    s.active_objectives = [aims.aims()["soldier"]["task"][0]["goal"], "Find the cat"]
    aims.hear(s, "p1", "I quit the army. I want to open a small repair shop.")
    assert s.active_objectives == ["Find the cat", own.OPEN]


def test_mama_sato_asks_for_a_name_when_there_is_none():
    s = _game()
    aims.hello(s, "p1")
    own.opens(s, "p1", "I open a noodle stall.")
    own.tick(s, "p1", [])
    assert "needs a real name" in s.log[-1] and own.options(s)
    own.rename(s, "p1", "I call it Rain Bowl.")
    assert s.venues["p1"]["name"] == "Rain Bowl"


def test_setting_up_your_stall_takes_you_to_it():  # Kit cooked all night in Mama Sato's bar (live, 2026-12-31)
    s = _game()
    own.opens(s, "p1", "I open a small noodle stall here.")
    home, s.location = s.location, "Mama Sato's izakaya"
    assert own.going(s, "p1", "I set up my stall and cook the first bowl.") == home
    assert own.going(s, "p1", "I ask Mama Sato what my stall needs.") is None


def test_who_do_i_pay_gets_a_plain_answer():
    s = _game()
    own.opens(s, "p1", "I open a small noodle stall here.")
    own.tick(s, "p1", [])
    assert "Kuze-gumi" in own.serves(s, "p1", "I ask who I have to pay to sell food here.") and s.venues["p1"]["coming"] is None
    assert "first customer" in own.serves(s, "p1", "I serve the first customer.")


def test_a_guest_has_a_name_and_something_to_say():
    s = _game()
    own.opens(s, "p1", "I open a small noodle stall here.")
    own.tick(s, "p1", [])
    own.serves(s, "p1", "I serve the first customer.")
    assert own.guest(s, "p1") is None  # a stranger, no name
    own.tick(s, "p1", [])
    own.serves(s, "p1", "I serve the next customer.")
    who, ask = own.guest(s, "p1")
    assert who == s.venues["p1"]["coming"] and "ordinary" in ask and who in s.present
    s.location = "Ikebe Low"
    assert own.guest(s, "p1") is None


def test_the_ferry_goes_somewhere():
    from narrator.movement import ferry
    assert ferry("I take the ferry to wherever it goes.", "Ikebe Low") == "Kuroshio Docks"
    assert ferry("I get on an old boat.", "Kuroshio Docks") == known_place("Hachi's pier")
    assert ferry("I take the boat keys.", None) is None and ferry("I look at the ferry.", "Ikebe Low") is None
