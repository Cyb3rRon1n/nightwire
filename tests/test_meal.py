import pytest

from narrator import meal
from tests.test_makeover import _game


@pytest.mark.parametrize("typed", ["> I order noodles.", "I eat slowly and listen to the rain.", "I ask for a second bowl.", "I ask Mama Sato what goes into the broth.", "I drink my tea and say nothing."])
def test_this_is_dinner(tmp_path, typed):
    s = _game(tmp_path)
    assert meal.quiet(s, typed) and meal.MARK in meal.note(s, "p1", typed)
    s.in_combat = True
    assert not meal.quiet(s, typed)


@pytest.mark.parametrize("typed", ["I eat the eel and look at the plate.", "I order sake and ask about the repo crew.", "I buy him a drink and ask his name.", '> You say "I eat noodles"',
                                   "I slip something into his drink.", "I eat and ask who the man in the corner is.", "I ask Hachi for the case.", "I go home."])
def test_this_is_more_than_dinner(tmp_path, typed):
    assert not meal.quiet(_game(tmp_path), typed)


def test_only_the_food_is_left():
    assert meal.only_dinner("The broth is made from fish bones. But if you want to know what keeps the repo men off a floor, you'll need to talk to Rin. She's in room 412. But be warned.") == "The broth is made from fish bones."
    assert meal.only_dinner("The case is waiting.") == ""
    assert meal.only_dinner("The noodles are waiting. You'll need your strength for what comes next.") == "The noodles are waiting."
    assert meal.only_dinner("You'll pay for that second bowl in coin or in kindness. Choose.") == "You'll pay for that second bowl in coin or in kindness."
    assert meal.only_dinner("The man finishes his sake and nods toward you. A small, knowing smile. He knows why you're here.") == "The man finishes his sake and nods toward you."
    assert meal.only_dinner("The noodles are hot, and the eel is still warm.").endswith("warm.")
    assert meal.only_dinner("Hachi's eyes flick to the sea.", ["Hachi"]) == "Hachi's eyes flick to the sea." and not meal.only_dinner("Hachi is waiting.", ["Mama Sato"])


async def test_mama_sato_talks_about_the_food(tmp_path):
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_narration import FakeTTSBackend, _segments_client, _UnusedImageBackend
    s, sent = _game(tmp_path), []
    s.location = s.cast_location = "Mama Sato's izakaya"
    s.present = ["Mama Sato"]
    client = _segments_client([[{"speaker": "narrator", "text": "Steam curls up."}, {"speaker": "Mama Sato", "text": "She'll have the case. But she's not the only one who knows."}]], sent)
    await handle_action(s, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1", {"text": "> I ask for a second bowl."})
    said = [line for line in s.log if line.startswith("Mama Sato: ")]
    assert said[-1] == "Mama Sato: Eat while it's hot." and not any("case" in line for line in said), s.log
