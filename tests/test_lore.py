from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import lore
from narrator.referee import apply_verdict, build_questions, build_schema
from narrator.world import kuroshio, select_cards


def _session() -> Session:
    s = Session(session_id="s1")
    s.characters["p1"] = CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid",
                                        attributes={"body": 12}, humanity=50)
    s.log = ["p1: I look around."]
    return s


ACTION = "I ask about the Blue Kettle."
NARRATION = "Mama Sato snorts. The Blue Kettle is a noodle cart under the Ring Line tracks, open till dawn."


def test_the_referee_is_asked_for_a_new_fact_with_room_for_a_sentence():
    questions = build_questions(_session(), "p1")

    assert "new_fact" in questions
    assert build_schema(questions)["properties"]["new_fact"]["maxLength"] == lore.FACT_MAX


def test_a_new_named_thing_in_the_scene_is_kept():
    assert lore.ground(_session(), "Blue Kettle: a noodle cart under the Ring Line tracks", ACTION, NARRATION) \
        == "Blue Kettle: a noodle cart under the Ring Line tracks"


def test_a_name_the_scene_never_says_is_ignored():
    s = _session()

    assert lore.ground(s, "Red Lantern Club: a casino", ACTION, NARRATION) == ""
    assert "[referee: new_fact" in s.log[-1]


def test_a_known_world_name_or_alias_is_not_new():
    s = _session()

    assert lore.ground(s, "Ring Line: trains run all night", ACTION, NARRATION) == ""
    assert lore.ground(s, "Sato: she runs a bar", ACTION, NARRATION) == ""


def test_a_name_already_proposed_this_session_is_not_proposed_again():
    s = _session()
    apply_verdict(s, "p1", {"new_fact": "Blue Kettle: a noodle cart under the Ring Line tracks"})

    assert lore.ground(s, "Blue Kettle: open till dawn", ACTION, NARRATION) == ""


def test_lowercase_words_and_non_answers_are_not_names():
    s = _session()

    assert lore.ground(s, "noodle cart: open till dawn", ACTION, NARRATION) == ""
    assert lore.ground(s, "none", ACTION, NARRATION) == ""


def test_an_accepted_fact_is_recorded_with_its_turn_and_source_line():
    s = _session()

    apply_verdict(s, "p1", {"new_fact": "Blue Kettle: a noodle cart under the Ring Line tracks"})

    assert s.proposed_facts == [{"turn": 1, "name": "Blue Kettle", "fact": "a noodle cart under the Ring Line tracks",
                                 "source_line": ""}]


def test_the_source_line_is_the_scene_sentence_that_names_it():
    s = _session()
    fact = lore.ground(s, "Blue Kettle: a noodle cart", ACTION, NARRATION)

    lore.propose(s, fact, ACTION, NARRATION)

    assert s.proposed_facts[0]["source_line"] == "I ask about the Blue Kettle."


def test_this_sessions_facts_reach_the_prompt_when_named():
    s = _session()
    lore.propose(s, "Blue Kettle: a noodle cart under the Ring Line tracks", ACTION, NARRATION)

    cards = select_cards(kuroshio(), s, "Back to the Blue Kettle.", budget_chars=10_000)

    assert "Blue Kettle: a noodle cart under the Ring Line tracks" in cards


def test_proposed_facts_survive_a_save(tmp_path):
    s = _session()
    lore.propose(s, "Blue Kettle: a noodle cart", ACTION, NARRATION)

    store = JSONFileSessionStore(tmp_path)
    store.save(s)

    assert store.load("s1").proposed_facts == s.proposed_facts
