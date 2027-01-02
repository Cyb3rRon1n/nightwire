import io
import json

import pytest
from PIL import Image

from engine.persistence import JSONFileSessionStore
from narrator import shot, together
from server import moments as pictures
from server.portrait import handle_figure
from tests.test_moments import _Client, _game, _png

STORY = "The light from a nearby lantern flickers over his glasses. He offers you a cup of tea, the steam curling like smoke."


class _Teller(_Client):
    told = {"other_does": "Mama Sato holds out a cup of tea. She smiles.", "objects": ["cup of tea", "small mirror"], "light": "a nearby lantern"}

    async def judge(self, messages, schema):
        return self.told

    async def look(self, image, question, schema):
        return {"people": 1 if "heads" in question else 2} if "people" in schema["properties"] else await super().look(image, question, schema)


async def test_the_story_says_what_is_drawn():
    s = await shot.describe(_Teller(), "Ruth", "Mama Sato", "I sit down.", STORY)
    assert s == shot.Shot("sit down", "holds out a cup of tea", ("cup of tea",), "a nearby lantern")  # the mirror was made up


@pytest.mark.parametrize("words", ["undresses slowly", "holds a severed hand", "stands over the child"])
async def test_what_must_not_be_drawn_is_left_out(words):
    class Bad(_Teller):
        told = {**_Teller.told, "other_does": words, "objects": [words]}
    s = await shot.describe(Bad(), "Ruth", None, f"I {words}", words)
    assert s.player == "looks at the place around them" and not s.objects and not s.other
    assert not shot.fit("a sheer dress") and shot.fit("long grey raincoat, black jeans")


@pytest.mark.parametrize("action,does", [("I crouch down and feed the stray cat.", "crouch down and feed the stray cat"), ('> You say "Evening."', "talks, one hand open"),
                                         ("I go to Kuroshio Docks.", "stands facing the other person"), ("I walk along the pier with Hachi.", "walk along the pier with Hachi")])
def test_the_players_own_words_say_what_they_do(action, does):
    assert shot._acts(action, True) == does


class _Composer:
    wants_tags = True

    def __init__(self, fail=False):
        self.asked, self.fail, self.edits = [], fail, []

    async def compose(self, images, prompt, finish, negative, size=None):
        self.asked.append((images, prompt, finish, negative))
        if self.fail:
            raise RuntimeError("no such model")
        return _png()

    async def generate_moment(self, prompt, negative, start):
        self.asked.append("the older way")
        return _png()

    async def edit(self, images, prompt, size=None, angles=0.0):
        self.edits.append((prompt, angles))
        return _png()

    async def finish_figure(self, drawn, prompt):
        return _png()


async def test_the_picture_has_everybodys_own_face_and_the_storys_things(tmp_path):
    s, client, painter = _game(tmp_path), _Teller(), _Composer()
    s.present, s.log = ["Mama Sato"], ["p1: I sit down.", STORY, "Mama Sato: Drink."]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    images, prompt, finish, negative = painter.asked[0]
    assert len(images) == 3 and "holds out a cup of tea" in prompt and "copper orange hair" in prompt and "red kimono" in prompt and "izakaya" in prompt
    assert finish.count("2girls") == 1 and "2girls" not in negative and "cup of tea" in finish
    assert s.moments[-1]["with"] == "Mama Sato"


async def test_a_stranger_is_drawn_from_words_and_a_failure_still_gives_a_picture(tmp_path):
    s, client, painter = _game(tmp_path), _Teller(), _Composer()
    s.present, s.people, s.log = ["Tetsu"], {"Tetsu": {"who": "old man in a yellow raincoat"}}, ["p1: I wait.", "The old man in a yellow raincoat holds out a cup of tea."]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    assert len(painter.asked[0][0]) == 2 and "old man in a yellow raincoat" in painter.asked[0][1]
    painter.fail = True
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1")
    assert painter.asked[-1] == "the older way" and len(s.moments) == 2


def test_who_the_story_has_with_you(tmp_path):
    s = _game(tmp_path)
    s.present, s.people = ["Hachi", "Tetsu"], {"Tetsu": {"who": "vendor in a neon vest"}}
    assert together.beside(s, "I look around.", "Rain falls.") is None
    assert together.beside(s, "I look around.", "Hachi: The tide is high.").name == "Hachi"
    assert together.beside(s, "I ask the vendor for squid.", "Hachi watches. The vendor nods.").name == "Tetsu"


async def test_a_whole_character(tmp_path):
    s, client, painter, store = _game(tmp_path), _Teller(), _Composer(), JSONFileSessionStore(tmp_path)
    await handle_figure(s, store, client, painter, "p1", {"outfit": "long grey raincoat; red scarf"})
    c = s.characters["p1"]
    assert set(c.figure) == {"of", "outfit", "front", "side", "back"} and c.figure["of"] == c.portrait_path and not s.sketching
    assert "long grey raincoat" in painter.edits[0][0] and [a for _, a in painter.edits] == [0.0, 0.9, 0.9]
    await pictures.take(s, store, client, painter, client, "p1")
    assert "long grey raincoat" in painter.asked[0][1] and "trench coat" not in painter.asked[0][1]
    wide = Image.open(io.BytesIO(painter.asked[0][0][1]))
    assert wide.width > Image.open(io.BytesIO(_png())).width  # face and figure side by side
    with pytest.raises(ValueError, match="street"):
        await handle_figure(s, store, client, painter, "p1", {"outfit": "lingerie"})
    c.portrait_path = None
    with pytest.raises(ValueError, match="portrait first"):
        await handle_figure(s, store, client, painter, "p1", {})


def test_a_grabbed_wrist_is_not_demolitions():
    from narrator.suggestions import _BY_HAND
    from narrator.speakers import is_speech
    assert _BY_HAND.search("I catch his wrist mid-swing") and is_speech("Nobody told me the docks were closed.")


def test_what_they_do_comes_before_what_they_wear():
    asked = shot.prompt(shot.Shot("lean on the railing", "holds a paper umbrella"), "", "pier", ["1girl", "black hair", "long grey raincoat"], ["1boy", "stubble"])
    assert asked.index("paper umbrella") < asked.index("raincoat") and "a short stubble beard" in asked
    assert shot._unnamed("lean on the railing next to Hachi", "Hachi") == "lean on the railing next to the other person"


async def test_a_picture_nobody_can_read_still_gives_a_whole_character(tmp_path):
    class Blind(_Teller):
        async def look(self, image, question, schema):
            raise json.JSONDecodeError("Expecting value", "", 0)
    s, painter, store = _game(tmp_path), _Composer(), JSONFileSessionStore(tmp_path)
    s.characters["p1"].look = {}
    await handle_figure(s, store, Blind(), painter, "p1", {})
    assert s.characters["p1"].figure["back"] and not s.characters["p1"].look  # asked again next time


async def test_a_failed_drawing_leaves_the_page(tmp_path):
    s, painter, shown = _game(tmp_path), _Composer(), []
    async def broken(*a, **k):
        raise RuntimeError("no card")
    async def show():
        shown.append(dict(s.sketching))
    painter.edit = broken
    with pytest.raises(RuntimeError):
        await handle_figure(s, JSONFileSessionStore(tmp_path), _Teller(), painter, "p1", {}, show=show)
    assert shown[0] and shown[-1] == {}


def test_the_player_never_sees_a_parser_error():
    from server.app import _plain_error
    assert "Please try again" in _plain_error(json.JSONDecodeError("Expecting value", "", 0))


def test_three_faces_to_pick_from():
    from narrator.face import base, stranger_prompt, strangers
    three = strangers(None, 3)
    assert [f[0] for f in three] == ["1girl", "1boy", "1other"] and len({f[7] for f in three}) == 3
    assert {f[0] for f in strangers("feminine", 3)} == {"1girl"}
    for f in three:
        assert Image.open(io.BytesIO(base(f))).size == (832, 1216)
        assert f[7] in stranger_prompt(f, "solo") and "age lines" not in stranger_prompt(f, "solo")


async def test_without_a_photo_three_different_people(tmp_path):
    from server.portrait import handle_approve_character
    s, seen = _game(tmp_path), []
    s.characters["p1"].presentation = None
    class Painter(_Composer):
        async def generate_portrait(self, description, negative=None, sketch=None, strength=None, keep=False, **k):
            seen.append((description, strength, sketch)); return _png()
        async def sketch(self, photo, prompt):
            if len(seen) > 3:
                raise RuntimeError("busy")
            return b"detailed"
        async def make_room(self): pass
    await handle_approve_character(s, JSONFileSessionStore(tmp_path), _Teller(), Painter(), "p1", {})
    assert len(seen) == 6 and [x[1] for x in seen] == [0.82, None] * 3 and seen[1][2] == b"detailed" and seen[5][2] == _png()
    assert "1girl" in seen[0][0] and "1boy" in seen[2][0] and any("no detail" in l for l in s.log)


def test_one_cup_goes_from_hand_to_hand():
    from narrator.shot import _shared
    assert _shared("hand the other person a paper cup of hot coffee and ask", "takes the cup with a nod, his fingers brushing the rim") == "cup"
    assert _shared("sits at the counter with a cup", "wipes a cup") == ""
    assert _shared("hands over a note", "stands still, arms crossed") == ""


async def test_the_game_shows_what_the_players_own_eyes_see(tmp_path):
    s, client, painter, store = _game(tmp_path), _Teller(), _Composer(), JSONFileSessionStore(tmp_path)
    s.present, s.log = ["Mama Sato"], ["p1: I sit down.", STORY, "Mama Sato: Drink."]
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    images, prompt, finish, negative = painter.asked[0]
    assert len(images) == 2 and "own eyes" in prompt and "red kimono" in prompt and "copper orange hair" not in prompt + finish  # nobody's own face
    assert "looking at viewer" in finish and "looking at viewer" not in negative and "2girls" not in finish
    assert s.moments[-1]["with"] == "Mama Sato"
    assert s.moments[-1]["eyes"]
    s.characters["p1"].portrait_path = None  # nobody needs a portrait for this
    s.present, s.log = [], ["p1: I open the old tin.", "Coins."]
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert "two hands in dark gloves" in painter.asked[1][1] and "pov hands" in painter.asked[1][2] and len(s.moments) == 2
    painter.fail = True
    await pictures.take(s, store, client, painter, client, "p1", eyes=True)
    assert len(s.moments) == 2 and "the older way" not in painter.asked


async def test_one_person_twice_is_drawn_again_and_then_left_out(tmp_path):
    class Two(_Teller):
        async def look(self, image, question, schema):
            return {"people": 2 if "heads" in question else 1} if "people" in schema["properties"] else await super().look(image, question, schema)
    s, client, painter = _game(tmp_path), Two(), _Composer()
    s.characters["p1"].portrait_path = None
    s.present, s.log = ["Mama Sato"], ["p1: I sit down.", STORY, "Mama Sato: Drink."]
    await pictures.take(s, JSONFileSessionStore(tmp_path), client, painter, client, "p1", eyes=True)
    assert len(painter.asked) == 2 and not s.moments


def test_talk_shows_no_hands_and_hands_are_the_players_own():
    assert not shot.handles(shot.Shot("talks, one hand open")) and shot.handles(shot.Shot("open the old tin"))
    assert shot.own_hands(["1girl", "(dark skin:1.2)", "(brown trench coat:1.2)"]) == "two hands with dark skin, sleeves of a brown trench coat"
    assert "android" in shot.own_hands(["1other", "android", "robot joints"])


def test_only_a_thing_stands_close_to_the_eyes():
    near = shot.pov(shot.Shot("talks, one hand open", "smiles", ("wooden floor", "steaming bowl")), "", "wooden counter", ["1girl", "grey hair"])
    assert "out of focus: steaming bowl" in near and "wooden floor" not in near
    assert "doorway" in shot.pov(shot.Shot("looks at the place around them", "", ("neon light",)), "", "street")


async def test_the_example_in_the_question_is_not_the_story():
    class Copies(_Teller):
        told = {**_Teller.told, "other_does": "folds a paper map"}
    assert (await shot.describe(Copies(), "Ruth", "Mama Sato", "I sit down.", STORY)).other == "stands facing the other person"
    s = await shot.describe(Copies(), "Ruth", "Goro Bessho", "I go in.", "Inside, Goro Bessho sits hunched over a workbench, his hands stained. Goro is tired.")
    assert s.other == "sits hunched over a workbench"


def test_hands_behind_a_back_give_nothing():
    assert shot._shared("stands facing the other person", "stands by the shrine entrance, hands clasped behind his back") == ""
    assert shot._shared("hand the other person a warm can of coffee", "takes the can with his left hand") == "can"
    assert shot._shared("hand Old Hara a warm can", "nods at the can") == "can"


def test_somebody_near_is_not_drawn_head_to_foot():
    said = shot.pov(shot.Shot("talks, one hand open", "stands facing the other person", ("cigarette", "neon sign")), "", "street", ["1girl", "red hair", "black high heels"])
    assert "heels" not in said and "does this: stands" not in said and "leaning in" in said and "cigarette" not in said and "neon sign" not in said
    assert "does this: arms crossed." in shot.pov(shot.Shot("talks, one hand open", "stands, arms crossed"), "", "street", ["1girl", "red hair"])


def test_a_picture_of_us_is_of_both():
    """ "I take a picture of us together" got an empty pier and a big camera (live, 2027-01-02)."""
    from narrator import moments, shot, together
    from engine.session import Session
    for t in ("I take a picture of us together.", "I take a selfie with Hachi.", "I snap a photo of me and Mama Sato.", "I take a photo of Hachi and me.", "I use my phone to take a photo of us."):
        assert moments.of_us(t), t
    for t in ("I take a photo of Hachi.", "I take a picture of the sea with my phone.", "I take a photo with my phone.", "I take a photo of us and the kids."):
        assert not moments.of_us(t), t
    s = Session(session_id="t", present=["Mama Sato", "Hachi"], log=["Hachi: Mind the gap.", "p: > I take a picture of us."])
    assert together.in_the_photo(s, "I take a picture of us.") == "Hachi" and together.in_the_photo(s, "I take a selfie with Mama Sato.") == "Mama Sato"
    from engine.character import CharacterSheet
    s.characters = {"b": CharacterSheet("b", "Bo", "solo", "nomad")}
    assert together.in_the_photo(s, "I take a selfie with Bo.") == "Bo" and together.beside(s, "", "", "Bo") is None  # friend() steps in
    asked = shot.prompt(shot.Shot("looks", shot.US), "", "a pier", ["1girl", "brown hair"], ["1girl", "aqua hair"])
    assert "side by side" in asked and "Nobody looks at the camera" not in asked and "image 3" in asked
    assert "looking at viewer" in ", ".join(shot.finish(["1girl"], ["1girl"], shot.Shot("looks", shot.US), "", ""))
