import pytest

from narrator import director, room
from narrator.movement import HOMES
from tests.test_makeover import _game


def _home(tmp_path):
    s = _game(tmp_path)
    s.location = s.cast_location = HOMES[s.characters["p1"].lifepath]
    s.log.append("p1: > I go home.")
    s.present = []
    return s


@pytest.mark.parametrize("typed,kept", [
    ("I hang a string of paper lanterns over my bed.", ["a string of paper lanterns over the bed"]),
    ("I buy a small plant at a stall and put it on the windowsill.", ["a small plant on the windowsill"]),
    ("I put a framed photo of my grandmother on the shelf.", ["a framed photo of your grandmother on the shelf"]), ("I pin my old concert poster to the wall.", ["the old concert poster to the wall"]),
    ("I put my old guitar against the wall.", ["the old guitar against the wall"]),
    ("I make a bed for the cat from an old shirt.", ["a bed for the cat from an old shirt"]),
    ("I put my hands in my pockets.", []), ("I put the case on the table.", []), ("I cook rice and eggs for myself.", []), ("I put on some music.", []),
    ("I clean my room.", []), ("I put the kettle on the stove.", []), ("I make the bed.", []), ("I set a trap by the door.", []),
])
def test_the_room_keeps_things(tmp_path, typed, kept):
    s = _home(tmp_path)
    assert room.keep(s, "p1", typed) == kept and room.things(s, "p1") == kept


def test_things_can_go_again_and_are_seen(tmp_path):
    s = _home(tmp_path)
    room.keep(s, "p1", "I hang a string of paper lanterns over my bed.")
    assert "paper lanterns" in room.note(s, "p1", "I look around my room.") and not room.keep(s, "p1", "I hang a string of paper lanterns over my bed.")
    room.keep(s, "p1", "I take down the lanterns.")
    assert room.things(s, "p1") == []


def test_only_at_home(tmp_path):
    s = _home(tmp_path)
    assert room.inside(s, "p1") and director.tick(s, "p1", 100) is None
    s.log.append("p1: > I go to Mama Sato's izakaya.")
    assert not room.inside(s, "p1") and room.keep(s, "p1", "I hang a picture on the wall.") == [] and room.note(s, "p1", "I sit down.") == ""


def test_nobody_comes_along_uninvited(tmp_path):
    s = _home(tmp_path)
    s.people["Tomoe"] = {"who": "stall owner", "what": "", "district": "Ikebe Low", "turn": 0}
    s.present = ["Tomoe"]
    assert room.welcome(s, "p1", "Tomoe", "I buy a plant at a stall.") and not room.welcome(s, "p1", "Tomoe", "I cook rice.")
    room.alone(s, "p1", "I cook rice.")
    assert s.present == []
    s.log.append("p1: > I invite Tomoe in for tea.")
    assert room.welcome(s, "p1", "Tomoe", "I pour the tea.")


async def test_an_evening_in(tmp_path):
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_narration import FakeTTSBackend, _segments_client, _UnusedImageBackend
    s, sent = _home(tmp_path), []
    client = _segments_client([[{"speaker": "narrator", "text": "You hang the lanterns over the bed. Mama Sato nods from behind the curtain."}, {"speaker": "Tomoe", "text": "If you see a shadow on the stairs, don't look back."}]], sent)
    store = JSONFileSessionStore(tmp_path)
    await handle_action(s, client, store, _UnusedImageBackend(), FakeTTSBackend(), "p1", {"text": "> I hang a string of paper lanterns over my bed."})
    assert "You hang the lanterns over the bed." in s.log and not any("Tomoe" in l or "Mama Sato nods" in l for l in s.log), s.log
    assert any(l.startswith("[felt: In your room now: a string of paper lanterns") for l in s.log) and "Tomoe" not in s.present
    store.save(s)
    assert store.load(s.session_id).rooms == s.rooms and room.MARK in str(sent)


def _seen(s, text, action):
    from types import SimpleNamespace

    from narrator.client import NarrationSegment
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text=text)])
    room.quiet(s, "p1", r, action)
    return " ".join(x.text for x in r.narration)


def test_safe_and_always_night(tmp_path):
    s = _home(tmp_path)
    assert _seen(s, "You sit on your bed. The door creaks open. You know who it is.", "I go home.") == "You sit on your bed."
    assert _seen(s, "You sleep. The first light of dawn filters in.", "I go home and sleep.") == "You sleep."
    assert "door opens" in _seen(s, "The door opens and she comes in.", "I invite Saeko in.")


def test_looking_around_shows_what_is_there(tmp_path):
    s = _home(tmp_path)
    s.rooms["p1"] = ["a string of paper lanterns over the bed", "a small plant on the windowsill"]
    assert _seen(s, "The room is small.", "I look around my room.").endswith("A string of paper lanterns over the bed and a small plant on the windowsill: all where you left them.")
    assert _seen(s, "The lanterns glow.", "I look around.").endswith("A small plant on the windowsill: still where you left it.")
    assert _seen(s, "The lanterns glow over the plant.", "look") == "The lanterns glow over the plant." and "left" not in _seen(s, "Rain.", "I look out of the window.")


def test_friends_come_over_and_go_home(tmp_path):
    from engine import phone
    from narrator.cast import refresh
    s = _home(tmp_path)
    who = phone.phone_of(s, "p1")["contacts"]["Saeko Kirigaya"] = {"name": "Saeko Kirigaya", "role": "fixer", "trust": 1.0, "pace": 0, "knows": []}
    assert room.invite(s, "p1", "I invite Saeko over for tea.") == ("Saeko Kirigaya", "I don't do house calls.") and s.present == []
    who["trust"] = 3.0
    assert room.invite(s, "p1", "I invite Saeko over for tea.") == ("Saeko Kirigaya", "") and s.present == ["Saeko Kirigaya"]
    assert "as a guest: Saeko Kirigaya" in room.note(s, "p1", "I invite Saeko over for tea.")
    s.log.append("p1: > I invite Saeko over for tea.")
    refresh(s, "I pour the tea.")
    room.alone(s, "p1", "I pour the tea.")
    assert s.present == ["Saeko Kirigaya"] and room.invite(s, "p1", "I ask Saeko about the rain.") is None
    room.alone(s, "p1", "I say good night to Saeko.")
    s.log.append("p1: > I say good night to Saeko.")
    assert s.present == [] and not room.welcome(s, "p1", "Saeko Kirigaya", "I wash the cups.") and "Nobody else" in room.note(s, "p1", "I wash the cups.")


def test_mom_comes_over(tmp_path):
    from engine import phone
    s = _home(tmp_path)
    phone.phone_of(s, "p1")["contacts"]["Mom"] = {"name": "Mom", "role": "family", "trust": 2.0, "pace": 0, "knows": []}
    assert room.invite(s, "p1", "I invite my mom over for tea.") == ("Mom", "")
    s.log.append("p1: > I invite my mom over for tea.")
    assert room.company(s) == ["Mom"] and room.welcome(s, "p1", "mom", "I pour the tea.")
    s.log.append("p1: > I say good night to mom.")
    assert not room.welcome(s, "p1", "mom", "I look around.")


async def test_mom_sits_in_my_room_not_in_her_flat(tmp_path):
    from engine import phone
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_narration import FakeTTSBackend, _segments_client, _UnusedImageBackend
    s, sent = _home(tmp_path), []
    phone.phone_of(s, "p1")["contacts"]["Mom"] = {"name": "Mom", "role": "family", "trust": 2.0, "pace": 0, "knows": []}
    client = _segments_client([[{"speaker": "Mom", "text": "So this is where you live."}]], sent)
    await handle_action(s, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1", {"text": "> I invite my mom over for tea."})
    assert "Mom: So this is where you live." in s.log and s.present == ["Mom"], s.log
    assert "as a guest: Mom" in str(sent) and "rain on the balcony" not in str(sent)


def test_own_mother_is_no_walk_on():
    from narrator.people import one_person
    assert not one_person("mother") and not one_person("your mother") and one_person("worried mother") and one_person("mother with a child")


def test_no_haunted_photo_and_no_burglary_at_home(tmp_path):
    from engine import phone
    s = _home(tmp_path)
    assert _seen(s, "You fold it. The photo glows again, just a flicker. Your photo glows in the lamplight.", "I fold it.") == "You fold it. Your photo glows in the lamplight."
    assert _seen(s, "She leans in, and for a moment, the room holds its breath.", "I show it.") == "She leans in."
    assert _seen(s, "The room feels smaller now, like the walls have closed in.", "I sit.") == "The room feels smaller now."
    assert len(room.ideas(s, "p1")) == 3
    phone.phone_of(s, "p1")["contacts"]["Mom"] = {"name": "Mom", "role": "family", "trust": 2.0, "pace": 0, "knows": []}
    room.invite(s, "p1", "I invite my mom over for tea.")
    s.log.append("p1: > I invite my mom over for tea.")
    assert room.ideas(s, "p1")[-1] == "I say good night to Mom."
