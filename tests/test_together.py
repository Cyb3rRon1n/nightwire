import io

from PIL import Image

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import moments, together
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
    assert together.company(s, "walking", "pier") is None
    assert together.company(s, "walking", "pier", "I walk along the pier with Hachi.").name == "Hachi"
    assert together.company(s, "sitting", "pier", "I sit down next to Hachi.") is None
    s.present = ["Daichi Tanabe", "Hachi"]
    assert together.company(s, "talking", "pier", "I ask Hachi about the sea.").name == "Hachi"


async def test_standing_is_not_drawn_sitting():
    client = _Client()  # always answers "sitting"
    assert await moments.pose(client, "I stand beside Hachi and look out at the sea.", "") == "looking out"
    assert await moments.pose(client, "I sit down.", "") == "sitting"


def test_everyone_can_be_added_and_the_player_stays():
    size, base = (304, 208), _png()
    for d in load_designs().values():
        if not d.presentation:
            continue
        sketch, mask, _ = (Image.open(io.BytesIO(b)) for b in together.add(base, size, d))
        assert sketch.size == mask.size == size
        assert mask.convert("L").getpixel((90, 150)) < 10 < mask.convert("L").getpixel((196, 150))
        text = together.prompt(d)
        assert "adult" in text and "breasts" not in text and "seductive" not in text
    assert together._colour(["light blue hair"], together.re.compile("hair"), "black") == together._COLOURS["light blue"]


async def test_the_game_draws_both(tmp_path):
    class Both(_Painter):
        async def generate_together(self, prompt, negative, art, person, design):
            self.both = design.name
            assert "brown trench coat" in prompt and "from behind" in prompt
            return _png(), _png()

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


def test_a_missing_person_is_noticed():
    """A drawing where the figure stands out against one where the place was painted over it."""
    from narrator.designs import load_designs
    base = _png()
    sketch, _, outline = together.add(base, (1216, 832), load_designs()["mama-sato"])
    assert together.presence(base, outline, base) < together.MAYBE
    assert together.presence(base, outline, sketch) > together.SURE


def test_the_light_changes_the_place():
    im = Image.open(io.BytesIO(together.tint(_png(), (255, 50, 40)))).convert("RGB").getpixel((10, 10))
    assert im[0] > 20 and im[2] < 128  # navy, turned towards red


async def test_friends_share_the_picture(tmp_path):
    from engine.character import CharacterSheet

    class Both(_Painter):
        async def generate_together(self, prompt, negative, art, person, design):
            self.both = together.prompt(design)
            together.add(_png(), (304, 208), design)
            return _png(), _png()

    class Talking(_Client):
        async def judge(self, messages, schema):
            return {"pose": "looking out"}

    s, painter, client = _game(tmp_path), Both(), Talking()
    s.location = "Hachi's pier"
    s.characters["p2"] = CharacterSheet("p2", "Ken", "fixer", "streetkid")
    assert together.friend(s, "p1") is None  # no portrait yet
    s.characters["p2"].portrait_path = s.characters["p1"].portrait_path
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    assert "brown trench coat" in painter.both and s.moments[0]["with"] == "Ken"


async def test_someone_missing_leaves_the_player_alone_in_picture_and_caption(tmp_path):
    class Both(_Painter):
        async def generate_together(self, *a):
            return _png(), _png()

    class Talking(_Client):
        people = 1

        async def judge(self, messages, schema):
            return {"pose": "talking"}

    s, client = _game(tmp_path), Talking()
    s.location, s.present = "Hachi's pier", ["Hachi"]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, Both(), client, "p1")
    assert s.moments[0]["with"] == "" and any("not in the picture" in l for l in s.log)


def test_everyone_is_dressed_for_the_street():
    for slug in ("mitsu", "saeko-kirigaya", "hoshikawa-rei", "mei-lan", "mama-sato"):
        text = together.prompt(load_designs()[slug])
        assert not together._REVEALING.search(text) and together._COAT.search(text), slug


def test_a_picture_never_shows_that_hachi_is_an_android():
    hachi, jun = load_designs()["hachi"], load_designs()["jun-arakawa"]
    assert not together._ANDROID.search(together.prompt(hachi)) and "ankle-length skirt" in together.prompt(hachi)
    assert "robot joints" in together.negative("", hachi) and "robot joints" not in together.negative("", jun)


def test_the_pose_guide_stands_two_people_apart():
    from PIL import Image
    hachi, size = load_designs()["hachi"], (1216, 832)
    boxes = [Image.open(io.BytesIO(b)).getbbox() for b in (together.player_skeleton(size, ["1girl", "red hair"]), together.skeleton(size, hachi))]
    assert boxes[0][2] < boxes[1][0]  # no overlap: they merged into one body (live, 2026-12-28)
    broad = Image.open(io.BytesIO(together.skeleton(size, load_designs()["captain-ide"]))).getbbox()
    assert broad[2] - broad[0] > boxes[1][2] - boxes[1][0]


def test_hachi_hides_even_when_her_look_never_says_android():
    from dataclasses import replace
    from narrator.designs import load_designs
    hachi = replace(next(d for d in load_designs().values() if d.name == "Hachi"), tags="light blue hair, aqua hair, blue eyes, black miniskirt")
    assert "robot joints" in together.negative("", hachi) and "ankle-length" in together.prompt(hachi)


def test_her_eyes_are_her_own_colour():
    from narrator import together
    from narrator.designs import kuroshio_designs
    tags = together.face_to_face(next(d for d in kuroshio_designs().values() if d.slug == "mama-sato"))
    assert "brown eyes" in tags[:6] and "black cloth apron" in tags and "techwear apron" not in tags
    lan = next(d for d in kuroshio_designs().values() if d.slug == "mei-lan")
    assert "blue eyes" in together.face_to_face(lan)[:4]
