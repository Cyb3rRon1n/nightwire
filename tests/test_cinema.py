import pytest

from engine.persistence import JSONFileSessionStore
from narrator import cinema, promises
from server import moments as pictures
from server.views import build_view
from tests.test_moments import _Client, _game, _Painter, _png


def _after(tmp_path, change, moments=()):
    s = _game(tmp_path)
    s.moments = list(moments)
    before = cinema.mark(s, "p1")
    change(s)
    return cinema.scene(s, "p1", before)


def _repo(s): s.characters["p1"].pending_repo = "arm"
def _truth(s): s.clues["crane-jam"] = ["Hachi", "Captain Ide", "Goro Bessho"]
def _hint(s): s.clues["crane-jam"] = ["Hachi"]
def _done(s): promises.note(s, "Carry the sealed case to Hachi", "done")
def _broken(s): promises.note(s, "Mama Sato: bring back her nephew", "broken")
def _meets(s): s.present, s.log = ["Mei Lan"], [*s.log, "Mei Lan: You came."]
def _again(s): s.present, s.log = ["Mama Sato"], [*s.log, "Mama Sato: You came."]  # spoke in _game already


@pytest.mark.parametrize("change, title, who", [
    (_repo, "They have come to collect", "Saeko Kirigaya"), (_done, "It is done", ""), (_broken, "A promise broken", "Mama Sato"),
    (_meets, "Mei Lan", "Mei Lan")])
def test_big_moments(tmp_path, change, title, who):
    scene = _after(tmp_path, change)
    assert (scene.title, scene.who) == (title, who)


def test_a_mystery_solved_but_not_a_hint(tmp_path):
    scene = _after(tmp_path / "a", _truth)
    assert scene.title == "The truth comes out" and "Teppei" in scene.line  # the answer, not the question
    assert _after(tmp_path / "b", _hint) is None


def test_quiet_turns_have_none(tmp_path):
    assert _after(tmp_path / "a", _again) is None
    assert _after(tmp_path / "b", lambda s: None) is None
    assert _after(tmp_path / "c", _done, [{"turn": 1, "path": "x", "player": "p1", "place": "y", "night": 1}]) is None  # one just now


def test_after_a_fight(tmp_path):
    s = _game(tmp_path)
    s.in_combat = True
    before = cinema.mark(s, "p1")
    assert cinema.scene(s, "p1", before) is None  # still fighting
    s.in_combat = False
    assert cinema.scene(s, "p1", before).title == "Still standing"
    s.characters["p1"].health = 0
    assert cinema.scene(s, "p1", before).title == "Beaten down"


async def test_the_shot_has_its_title_light_and_people(tmp_path):
    class Both(_Painter):
        async def generate_together(self, prompt, negative, art, person, design):
            assert "red warning light" in prompt
            return _png(), _png()

    s, client, store = _game(tmp_path), _Client(), JSONFileSessionStore(tmp_path)
    s.location, before = "Ikebe Low", cinema.mark(s, "p1")
    _repo(s)
    await pictures.take(s, store, client, Both(), client, "p1", cinema.scene(s, "p1", before))
    store.save(s)
    m = build_view(store.load("m"), "p1")["moments"][0]
    assert (m["title"], m["with"], m["line"]) == ("They have come to collect", "Saeko Kirigaya", "Saeko Kirigaya's crew is here")
