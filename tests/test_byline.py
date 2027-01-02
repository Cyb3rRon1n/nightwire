import pytest

from narrator import byline, movement
from tests.test_makeover import _game


def _reporter(tmp_path):
    s = _game(tmp_path)
    s.location, s.present = "Mama Sato's izakaya", ["Mama Sato"]
    s.log += ["p1: > I'm a reporter. I want to write an article about chrome debt.", "Mama Sato: Hm."]
    return s


def test_an_article_goes_out_and_is_read(tmp_path):
    s = _reporter(tmp_path)
    assert "article about chrome debt" in byline.note(s, "p1", "> I ask Mama Sato for an interview for my article.").replace("interview about", "article about")
    assert byline.note(s, "p1", "> I drink my tea.") == ""
    assert byline.publishes(s, "p1", "> I publish my article.") == "article about chrome debt" and byline.MARK in byline.note(s, "p1", "> I publish my article.")
    s.log.append("p1: > I publish my article.")
    assert "Mama Sato knows" in byline.note(s, "p1", "> I sit down.")
    s.log.append("Mama Sato: I read it twice.")
    assert byline.note(s, "p1", "> I drink my tea.") == "" and "what they think" in byline.note(s, "p1", "> I ask Mama Sato what she thought of my article.")


@pytest.mark.parametrize("text", ["> I share a story with Hachi.", "> I post a letter.", "> I print the map.", '> You say "I publish my article."'])
def test_not_everything_is_published(tmp_path, text):
    assert byline.publishes(_reporter(tmp_path), "p1", text) is None


def test_skip_to_and_there(tmp_path):
    s = _reporter(tmp_path)
    assert movement.skip("((ooc: can we skip to the docks?))") == "I go to the docks" and movement.skip("((ooc: can we skip to the good part?))") is None
    assert movement.there("I go there.", s, "p1") == "" and movement.there("I look over there.", s, "p1") is None
    s.log.append("Mama Sato: Try Old Hara's clinic.")
    assert movement.there("I go there.", s, "p1") == "I go to Old Hara's clinic"


async def test_skip_moves_the_player(tmp_path):
    from engine.persistence import JSONFileSessionStore
    from server.narration import handle_action
    from tests.test_narration import FakeTTSBackend, _segments_client, _UnusedImageBackend
    s, sent = _reporter(tmp_path), []
    client = _segments_client([[{"speaker": "narrator", "text": "Cranes stand over black water."}]], sent)
    await handle_action(s, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1", {"text": "> ((ooc: can we skip to the docks?))"})
    assert s.location == "Kuroshio Docks" and not any(line.startswith("[ooc") for line in s.log), s.log


def test_the_one_in_the_corner_is_wataru(tmp_path):
    from narrator.referee import ground
    s = _reporter(tmp_path)
    got = ground(s, {"new_person": "person in the corner: met Kit"}, "I walk over to the person in the corner.", "You cross the room.\nWataru: The phone has been ringing for hours.")
    assert not got.get("new_person")
    got = ground(s, {"new_person": "person in the corner: met Kit"}, "I walk over to the person in the corner.", "The person in the corner nods.\nMama Sato: Sit.")
    assert got.get("new_person")
