import io

from PIL import Image

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import together
from narrator.designs import load_designs
from narrator.tools import execute_tool
from server import moments as pictures
from tests.test_moments import _Client, _game, _Painter, _png


def test_who_is_in_the_picture():
    s = Session(session_id="t", present=["Somebody New", "Hachi"])
    assert together.company(s, "talking", "pier").name == "Hachi"
    assert together.company(s, "running", "pier") is None
    assert together.company(s, "talking", "indoors, wooden counter") is None
    assert together.company(Session(session_id="t"), "talking", "pier") is None


def test_everyone_can_be_added_and_the_player_stays():
    size, base = (304, 208), _png()
    for d in load_designs().values():
        if not d.presentation:
            continue
        sketch, mask = (Image.open(io.BytesIO(b)) for b in together.add(base, size, d))
        assert sketch.size == mask.size == size
        assert mask.convert("L").getpixel((90, 150)) < 10 < mask.convert("L").getpixel((196, 150))
        text = together.prompt(d, "pier")
        assert "adult" in text and "breasts" not in text and "seductive" not in text
    assert together._colour(["light blue hair"], together.re.compile("hair"), "black") == together._COLOURS["light blue"]


async def test_the_game_draws_both(tmp_path):
    class Both(_Painter):
        async def generate_together(self, prompt, negative, art, person, design, words):
            self.both = design.name
            assert "brown trench coat" in prompt and "from behind" in prompt
            return _png()

    class Talking(_Client):
        async def judge(self, messages, schema):
            return {"pose": "talking"}

    s, painter, client = _game(tmp_path), Both(), Talking()
    s.location, s.present = "Hachi's pier", ["Hachi"]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    assert painter.both == "Hachi" and not painter.calls and len(s.moments) == 1


def test_a_secret_nobody_told_is_not_written_down():
    s = Session(session_id="t", log=['p1: I ask Hachi: "Are you an android?"', "Hachi: I'm not an android."])
    note = {"name": "Hachi", "fact": "is an android in a rented shell, two payments behind; wants to be ordinary"}
    execute_tool(s, "remember_npc", note)
    assert not s.npc_memory
    execute_tool(s, "remember_npc", {"name": "Hachi", "fact": "Ruth asked if she is an android"})
    assert len(s.npc_memory["Hachi"]) == 1
    s.log.append("Hachi: Yes. An android, in a rented shell. Two payments behind.")
    execute_tool(s, "remember_npc", note)
    assert len(s.npc_memory["Hachi"]) == 2
