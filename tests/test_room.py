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
