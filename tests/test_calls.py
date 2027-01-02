import pytest

from engine import phone
from narrator import calls
from narrator.movement import destination, home
from narrator.ooc import quick_answer
from tests.test_makeover import _game


@pytest.mark.parametrize("typed, who, words", [
    ("> I call my mom.", "Mom", "Hi, it's me. How are you?"), ("I text my sister: are you awake?", "Sister", "are you awake?"),
    ("I call my dad and tell him I'm safe.", "Dad", "I'm safe."), ("I phone my little brother to say good night", "Brother", "good night")])
def test_family_is_in_the_phone_once_called(tmp_path, typed, who, words):
    s = _game(tmp_path)
    got = calls.family(s, "p1", typed)
    assert got[0] == who and got[1].rstrip(".") == words.rstrip(".")
    assert phone.phone_of(s, "p1")["contacts"][who]["role"] == "family"


def test_the_dead_and_the_missing_do_not_pick_up(tmp_path):
    s = _game(tmp_path)
    s.log.append("p1: > My grandmother died last year.")
    s.missing["p1"] = {"kin": "sister"}
    for typed in ("I call my grandmother.", "I call my sister.", "I call my name into the rain.", "I ask my mom's friend.", "I call Jun."):
        assert calls.family(s, "p1", typed) is None
    assert "Grandmother" not in phone.phone_of(s, "p1")["contacts"]


def test_the_citys_own_numbers():
    assert calls.office("> I call the police.")[0] == "Ōgane Heavy" and "Old Hara" in calls.office("I call an ambulance!")[1]

    assert calls.office("I look for the police.") is None


def test_a_taxi_comes(tmp_path):
    assert destination("I call a taxi to Mama Sato's izakaya.") == "Mama Sato's izakaya"
    assert home("I grab a taxi home.", "streetkid") == "Stacked block"
    assert quick_answer(_game(tmp_path), "p1", "I call a taxi.").startswith("Where to?")


async def test_mom_answers_in_the_story(tmp_path):
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    seen = []

    class Writer:
        async def judge(self, messages, schema):
            seen.append(messages[0]["content"])
            return {"reply": "Did you eat? The neighbour's cat is on my sofa again."}
    s = _game(tmp_path)
    for text in ("> I call my mom.", "> I text mom: ate noodles"):
        await handle_action(s, Writer(), JSONFileSessionStore(tmp_path), None, None, "p1", {"text": text})
        assert s.log[-1].startswith("[phone: Mom: Did you eat?")
    assert "no warning, no danger" in seen[0]


async def test_words_that_only_come_back_are_asked_for_again():
    from narrator.phone_reply import write_reply

    class Parrot:
        said = ["I think I'm in trouble", "Come here. I have soup."]

        async def judge(self, messages, schema):
            return {"reply": self.said.pop(0)}
    mom = {"name": "Mom", "role": "family", "knows": []}
    thread = [{"sender": "me", "text": "I think I'm in trouble."}]
    assert await write_reply(Parrot(), {**mom, "role": "fixer"}, "warm", thread, "Kit") == "Come here. I have soup."
    Parrot.said = ["I think I'm in trouble. The soup is ready."]
    assert await write_reply(Parrot(), mom, "warm", thread, "Kit") == "The soup is ready."
    Parrot.said = ["I think I'm in trouble"]
    assert "soup" in await write_reply(Parrot(), mom, "warm", thread, "Kit")


@pytest.mark.parametrize("typed", ["> I go to my mom's place.", "I visit my mom.", "I go to see my mom.", "I take a taxi to my mom's flat.", "I go home to my mom.", "I go to mom's."])
def test_her_door(tmp_path, typed):
    assert calls.visit(_game(tmp_path), "p1", typed) == "Mom"


async def test_she_is_home_and_stays_in_the_room(tmp_path):
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_narration import FakeTTSBackend, _segments_client, _UnusedImageBackend
    s, sent = _game(tmp_path), []
    s.location = s.cast_location = "Ikebe Low"
    for n, text in enumerate(("> I go to my mom's place.", "> I eat her soup.")):
        client = _segments_client([[{"speaker": "narrator", "text": f"The kettle sings {n}."}, {"speaker": "Mom", "text": f"Shoes off, love. There is soup number {n}."}]], sent)
        await handle_action(s, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1", {"text": text})
        assert s.location == calls.HOME and s.present == ["Mom"], s.log[-12:]
        assert any(line.startswith("Mom: Shoes off") for line in s.log), s.log
        assert "small warm flat" in str(sent[-1])
    assert list(s.people) == ["Mom"]
