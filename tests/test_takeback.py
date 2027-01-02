import pytest

from server import takeback
from server.views import build_view
from tests.test_makeover import _game


@pytest.mark.parametrize("text", ["undo", "> undo", "wait, no. undo that", "can I go back one turn?", "> take that back", "undo that, I didn't mean to", "<<", "oops, rewind"])
def test_asking_for_it(text):
    assert takeback.asks({"type": "action", "text": text})


@pytest.mark.parametrize("text", ["I take that back. I say sorry, I had a bad day.", '> You say "undo that"', "I go back to the izakaya.", "I undo the knot.", "I take the case back to Hachi."])
def test_part_of_the_story(text):
    assert not takeback.asks({"type": "action", "text": text})


def _move(s, *lines, kind="action", who="p1"):
    message = {"type": kind, "text": "> x"}
    old = takeback.before(s, message)
    s.log += lines
    return lambda: takeback.after(s, who, message, old)


def test_the_last_move_goes_and_the_page_hears_an_answer(tmp_path):
    s = _game(tmp_path)
    s.log, s.location = ["Rain."], "Ikebe Low"
    done = _move(s, "p1: > I tell Mama Sato her noodles are awful.", "The cook comes.")
    s.location, s.npc_memory = "Mama Sato's izakaya", {"Mama Sato": [{"text": "awful"}]}
    s.characters["p1"].inventory.append("a grudge")
    done()
    assert build_view(s, "p1")["can_take_back"]
    _move(s, "[ooc question: R: help]", "[ooc: Your goal.]")()  # a question in between changes nothing
    count = build_view(s, "p1")["answered"]
    takeback.take(s, "p1", {"text": "> undo"})
    assert s.location == "Ikebe Low" and not s.npc_memory and "a grudge" not in s.characters["p1"].inventory
    assert s.log[0] == "Rain." and len(s.log) == 3 and "noodles are awful" in s.log[-1]
    view = build_view(s, "p1")
    assert view["answered"] == count + 1 and not view["can_take_back"]
    takeback.take(s, "p1", {"text": "undo"})
    assert "can't be taken back" in s.log[-1]


def test_dice_fights_and_other_people_stand(tmp_path):
    s = _game(tmp_path)
    _move(s, "p1: > I jump.", '[roll: {"x": 1}]')()
    assert not takeback.may(s, "p1")
    _move(s, "p1: > I wait.")()
    assert takeback.may(s, "p1")
    takeback.after(s, "p1", {"type": "read"}, None)
    assert takeback.may(s, "p1")
    takeback.after(s, "p1", {"type": "text"}, None)
    assert not takeback.may(s, "p1")
    _move(s, "p2: > I wait.", who="p2")()
    assert not takeback.may(s, "p1") and takeback.may(s, "p2")
    s.in_combat = True
    _move(s, "p1: > I swing.")()
    assert not takeback.may(s, "p2")


def test_an_insult_is_no_good_moment(tmp_path):
    from narrator.referee import ground
    s = _game(tmp_path)
    verdict = {"human_moment": "small", "human_moment_quote": "The steam rises."}
    assert ground(s, dict(verdict), "I tell Mama Sato her noodles are awful.", "The steam rises.")["human_moment"] == "none"
    assert ground(s, dict(verdict), "I say sorry for the awful day.", "The steam rises.")["human_moment"] == "small"
