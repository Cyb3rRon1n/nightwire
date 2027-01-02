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


@pytest.mark.parametrize("typed", ["I play a slow song about the rain.", "I sing the saddest song I know.", "I sit down. ", "I hum a slow melody.", "I play drums on an empty barrel."])
def test_a_song_is_a_scene(tmp_path, typed):
    s = _game(tmp_path)
    assert meal.tune(s, typed) == (typed != "I sit down. ") and (meal.TUNE in meal.note(s, "p1", typed)) == meal.tune(s, typed)


def test_the_crowd_belongs_to_the_song(tmp_path):
    s = _game(tmp_path)
    assert not meal.tune(s, "I look who stopped to listen.")
    s.log.append("p1: > I play a slow song about the rain.")
    assert all(meal.tune(s, t) for t in ("I look who stopped to listen.", "I ask them what song they want to hear.", "I play it as well as I can.", "I count the coins in my case."))
    assert not any(meal.tune(s, t) for t in ("I play a song to distract the guard.", "I ask Hachi for Jun's case.", "I play pachinko.", "I go home.", "I ask who the man in the corner is."))


def test_my_guitar_is_mine(tmp_path):
    from narrator import possible
    s = _game(tmp_path)
    def use(typed, thing):
        return possible.sort_out(s, "p1", typed, [{"quote": typed.strip("."), "thing": thing, "kind": "carried", "everyday": False}])
    got = use("I take out my old guitar and sit down.", "guitar")
    assert got.everyday == ["guitar"] and not got.missing
    assert use("I take out my rocket launcher.", "rocket launcher").missing and use("I show my police badge.", "police badge").missing


def test_may_i_play_here(tmp_path):
    s = _game(tmp_path)
    note = meal.note(s, "p1", "I go to Mama Sato's izakaya and ask if I can play there tonight.")
    assert meal.ASKS in note and meal.word(note)[1].startswith("Go on") and not meal.tune(s, "I ask if I can play a game with them.")


@pytest.mark.parametrize("typed", ["I draw the people at the counter in my sketchbook.", "I show Mama Sato the drawing.", "I paint a big blue whale on an empty wall.", '> I read my new poem out loud: "The rain knows every name."'])
def test_what_they_make_is_looked_at(tmp_path, typed):
    s = _game(tmp_path)
    assert meal.ART in meal.note(s, "p1", typed) and meal.calm(meal.note(s, "p1", typed)) and "make that" in meal.word(meal.ART)[1]


@pytest.mark.parametrize("typed", ["I draw my gun.", "I draw his attention.", "I draw the gun and shoot.", "I show Hachi my knife.", "I paint over the camera to hide.", "I draw a map of the exits.", "I show her the picture.", "I give Goro the painting."])
def test_drawing_a_gun_is_no_art(tmp_path, typed):
    assert meal.ART not in meal.note(_game(tmp_path), "p1", typed)


def test_another_one(tmp_path):
    s = _game(tmp_path)
    s.log.append("p1: > I play a cheerful song.")
    assert meal.tune(s, "I ask who wants to hear another one.")


def test_they_look_at_their_work(tmp_path):
    s = _game(tmp_path)
    assert meal.made(s, "I go outside and paint a big blue whale on an empty wall.") and not meal.made(s, "I step back and look at my whale.")
    s.log.append("p1: > I go outside and paint a big blue whale on an empty wall.")
    assert meal.made(s, "I step back and look at my whale.") and meal.made(s, "I ask somebody passing by what they think of it.")
    assert not meal.made(s, "I ask Hachi about the case.") and not meal.made(s, "I go to the docks.")
    assert meal.only_dinner("That's not a sketch. That's a warning.") == "That's not a sketch."


def test_no_half_shadows():
    from server.narration import _LONG_SHADOWS
    assert _LONG_SHADOWS.sub("", "The light flickers over it, casting long shadows that stretch and twist like the city itself.") == "The light flickers over it."
    assert _LONG_SHADOWS.sub("", "A streetlamp flickers, casting long shadows over the passersby, all wrapped in their own stories.") == "A streetlamp flickers."
