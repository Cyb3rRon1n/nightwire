"""A robot dog called Biscuit, and the dragon Bo asked for (live, 2027-01-02)."""

from narrator import people, pets
from tests.test_makeover import _game


def test_a_pet_keeps_its_name_and_its_voice(tmp_path):
    s = _game(tmp_path)
    said = "i have a robot dog called biscuit and he can talk"
    assert 'with "Biscuit" as the speaker' in pets.note(s, "p1", said)
    s.log.append(f"p1: > {said}")
    assert pets.of(s) == {"Biscuit": ("robot dog", True)}
    assert people.meet(s, "Biscuit", "hugged") is None
    assert "Biscuit" in pets.note(s, "p1", "we go home")


def test_a_quiet_pet_stays_quiet_and_a_lost_one_is_no_company(tmp_path):
    s = _game(tmp_path)
    assert "never speaks" in pets.note(s, "p1", "I bring my old cat named Miso.")
    for other in ("I look for my cat. Her name is Kuro.", "I have a friend called Ana.", "I pet the dog."):
        assert pets.note(s, "p1", other) == "", other


def test_somebody_who_asks_for_a_dragon_gets_one(tmp_path):
    s = _game(tmp_path)
    assert pets.wishes("can we find a dragon") == "dragon" and "found their dragon" in pets.note(s, "p1", "can we find a dragon")
    assert pets.wishes("I tell Jun the dragon tattoo looks old.") is None


def test_the_dog_is_really_there(tmp_path):
    s = _game(tmp_path)
    said = "i have a robot dog called biscuit and he can talk"
    assert "dog" not in pets.without(said) and "pistol" in pets.without("I have a dog called Rex and a pistol.")
    s.log.append(f"p1: > {said}")
    assert pets.beside(s, "p1", "Biscuit wags its tail.") == "a small friendly robot dog" and pets.beside(s, "p1", "Rain.") == ""


def test_a_found_noodle_place_has_a_counter(tmp_path):
    from narrator import found, shot, stall
    s = _game(tmp_path)
    s.found["noodle place"] = {"district": "Ikebe Low", "night": 1, "note": ""}
    s.location = "noodle place · Ikebe Low"
    assert stall.kit(found.counter(s)) and "noodle place" in stall.empty(found.counter(s), stall.kit(found.counter(s)), stall.GUEST)
    s.found["storm drain"] = {"district": "Ikebe Low", "night": 1, "note": ""}
    s.location = "storm drain · Ikebe Low"
    assert stall.kit(found.counter(s)) is None
    assert shot.dish("a pair of chopsticks") == "a steaming bowl of food"


def test_what_is_said_loses_the_stage_direction():
    from narrator.suggestions import _spoken
    assert _spoken('“You nod. "You’re not my dog. Then what are you?”') == "“You’re not my dog. Then what are you?”"
    assert _spoken("You know the trains. But which one runs?") == "“You know the trains. But which one runs?”"
