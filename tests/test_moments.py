import io
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import moments, promises, voices
from narrator.comfyui_backend import ComfyUIBackend
from narrator.place_art import ART_DIR
from server import moments as pictures
from server.app import create_app

RUTH = {"person": "woman", "hair_length": "long", "hair_texture": "curly", "skin": "pale", "hair_colour": "red", "eye_colour": "green",
        "glasses": "round gold glasses", "facial_hair": "none", "coat_or_jacket": "brown trench coat", "shirt": "teal shirt"}


def _png():
    out = io.BytesIO()
    Image.new("RGB", (2432, 1664), "navy").save(out, "PNG")
    return out.getvalue()


class _Client:
    num_ctx, people = 8192, 2

    def __init__(self):
        self.looks = 0

    async def judge(self, messages, schema):
        return {"pose": "sitting"} if "pose" in schema["properties"] else {}

    async def look(self, image, question, schema):
        if "people" in schema["properties"]:
            return {"people": self.people}
        self.looks += 1
        return RUTH

    async def unload(self):
        pass


class _Painter:
    wants_tags = True

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def generate_moment(self, prompt, negative, start):
        self.calls.append((prompt, negative, start))
        if self.fail:
            raise RuntimeError("card is busy")
        return _png()


def _game(tmp_path, portrait=True):
    s = Session(session_id="m", location="Mama Sato's izakaya")
    c = s.characters["p1"] = CharacterSheet("p1", "Ruth", "fixer", "streetkid")
    if portrait:
        c.portrait_path = "portraits/m/p1-1.png"
        (tmp_path / "portraits/m").mkdir(parents=True)
        (tmp_path / c.portrait_path).write_bytes(_png())
    s.log = ["p1: I sit down and eat.", "Steam rises.", "Mama Sato: Eat."]
    return s


async def test_the_picture_is_that_person_in_that_place(tmp_path):
    s, client, painter, store = _game(tmp_path), _Client(), _Painter(), JSONFileSessionStore(tmp_path)
    await pictures.take(s, store, client, painter, client, "p1")
    prompt, negative, start = painter.calls[0]
    for words in ("1girl", "copper orange hair", "(curly hair:1.2)", "brown trench coat", "sitting", "izakaya"):
        assert words in prompt
    assert "no humans" not in prompt and "tattoo" in negative
    assert start == (ART_DIR / "mama-satos-izakaya.jpg").read_bytes()
    path = s.moments[0]["path"]
    assert s.log[-1] == f"[moment: {path}]" and Image.open(tmp_path / path).size[0] == 1600
    await pictures.take(s, store, client, painter, client, "p1")
    assert client.looks == 1  # the portrait is read once
    store.save(s)
    back = store.load("m")
    assert back.moments == s.moments and back.characters["p1"].look["tags"] and back.drawing is None


def test_every_approved_place_has_words():
    assert {p.stem for p in ART_DIR.glob("*.jpg")} == set(moments.shots())


def test_strange_answers_from_the_portrait_reader_are_dropped():
    tags = moments.look_tags({**RUTH, "hair_length": "(nude:2)", "shirt": "red shirt), (x:9"}, CharacterSheet("p", "R", "solo", "corpo"))
    assert not any("nude" in t for t in tags) and not any("x:9" in t for t in tags)


def test_when_the_game_takes_one_by_itself(tmp_path):
    s = _game(tmp_path)
    before = moments.mark(s)
    assert not moments.due(s, "p1", before)  # nothing happened
    promises.note(s, "Find Hachi", "done")
    assert moments.due(s, "p1", before)
    s.moments = [{"path": "x", "player": "p1", "place": "Hachi's pier", "night": 1, "turn": 1}]
    assert not moments.due(s, "p1", before)  # one a moment ago
    s.log += ["p1: I wait."] * 6
    s.journal = []
    assert not moments.due(s, "p1", moments.mark(s))
    assert moments.due(s, "p1", ("Kuroshio Docks", 0, []))  # a place with no picture yet
    s.characters["p1"].portrait_path = None
    assert moments.due(s, "p1", ("Kuroshio Docks", 0, []))  # through their own eyes nobody needs a portrait


@pytest.mark.parametrize("portrait,fail,says", [(False, False, "Make your portrait first"), (True, True, "That didn't work")])
def test_asking_for_a_picture_that_cant_be_made(tmp_path, portrait, fail, says):
    store = JSONFileSessionStore(tmp_path)
    store.save(_game(tmp_path, portrait))
    client = _Client()
    with TestClient(create_app(store, client, _Painter(fail), client)).websocket_connect("/ws/m/p1") as ws:
        ws.receive_json()
        ws.send_json({"type": "picture"})
        got = ws.receive_json()
        while got["type"] == "state":
            last, got = got, ws.receive_json()
        assert says in got["message"]
        assert not fail or last["drawing"] is False


def test_asking_for_a_picture(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    store.save(_game(tmp_path))
    client = _Client()
    with TestClient(create_app(store, client, _Painter(), client)).websocket_connect("/ws/m/p1") as ws:
        ws.receive_json()
        ws.send_json({"type": "picture"})
        assert ws.receive_json()["drawing"] is True
        done = ws.receive_json()
        assert done["drawing"] is False and done["moments"][0]["who"] == "Ruth" and done["moments"][0]["place"] == "Mama Sato's izakaya"


@pytest.mark.parametrize("queue,freed", [({"queue_running": [], "queue_pending": []}, True), ({"queue_running": [1], "queue_pending": []}, False)])
async def test_an_idle_picture_tool_gives_the_card_back(queue, freed):
    seen = []

    def answer(request):
        seen.append(request.url.path)
        return httpx.Response(200, json=queue)

    b = ComfyUIBackend(client=httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://x"), profile="noobai")
    await b.make_room()
    assert ("/free" in seen) is freed


def _say(speaker, text):
    return SimpleNamespace(speaker=speaker, text=text)


def test_hachis_words_stay_hers():
    s = Session(session_id="v", log=["p1: hello"])
    lines = [_say("Hachi", "Mind the gap, please. A man came."), _say("Goro Bessho", "Mind the gap, please. That wedge was mine."),
             _say("Hachi", "Mind the gap, please. He left.")]
    voices.keep_signatures(s, lines)
    assert [l.text for l in lines] == ["Mind the gap, please. A man came.", "That wedge was mine.", "He left."]


def test_a_cold_goal_is_set_aside_but_never_the_job():
    s = Session(session_id="g", active_objectives=["Find the end", promises.FIRST_JOB])
    s.characters["p1"] = CharacterSheet("p1", "R", "solo", "corpo")
    promises.set_cold_aside(s)
    s.log = ["p1: I wait."] * promises.COLD_AFTER
    promises.set_cold_aside(s)
    assert s.active_objectives == [promises.FIRST_JOB] and s.journal[-1]["kind"] == "set aside"



@pytest.mark.parametrize("message", [{"content": '{"a": 1}'}, {"content": "", "thinking": '{"a": 1}'}])
async def test_the_picture_readers_answer_is_found_wherever_it_is(message):
    from narrator.client import NarratorClient

    async def chat(**_):
        return {"message": message}

    client = NarratorClient(chat_fn=chat)
    client._client = SimpleNamespace(chat=chat)
    assert await client.look(b"x", "?", {}) == {"a": 1}


def test_a_goal_just_finished_is_not_handed_out_again():
    s = Session(session_id="g")
    promises.note(s, "Ask Mama Sato", "done")
    promises.add_lead(s, "Ask Mama Sato")
    assert s.active_objectives == []


async def test_talking_to_someone_is_drawn_as_talking():
    class Hiding:
        async def judge(self, messages, schema):
            return {"pose": "hiding"}

    assert await moments.pose(Hiding(), 'I ask Hachi: "Have you seen him?"', "") == "talking"
    assert await moments.pose(Hiding(), "I hide and tell no one.", "") == "hiding"


async def test_a_stopped_picture_takes_only_its_own_job_out_of_the_queue():
    import asyncio

    import httpx

    from narrator.comfyui_backend import ComfyUIBackend
    seen = []

    def answer(request):
        seen.append((request.url.path, request.content.decode()))
        return httpx.Response(200, json={"prompt_id": "ours"} if request.url.path == "/prompt" else {})

    b = ComfyUIBackend("http://x", client=httpx.AsyncClient(base_url="http://x", transport=httpx.MockTransport(answer)))
    task = asyncio.create_task(b.run_workflow({}))
    await asyncio.sleep(0.05)
    task.cancel()
    await asyncio.wait({task})
    stop = [(p, c) for p, c in seen if p in ("/queue", "/interrupt") and c]
    assert task.cancelled() and [p for p, _ in stop] == ["/queue", "/interrupt"] and all("ours" in c for _, c in stop)
    assert seen[-1][0] == "/free"  # the card goes back to the storyteller at once


async def test_a_late_big_moment_shows_where_it_happened(tmp_path):
    import copy

    from narrator.cinema import Scene
    s, client, painter, store = _game(tmp_path), _Client(), _Painter(), JSONFileSessionStore(tmp_path)
    then = copy.deepcopy(s)
    s.location, s.night = "Kuroshio Docks", s.night + 1
    s.log += ["p1: I walk to the docks.", "Salt."]
    await pictures.take(s, store, client, painter, client, "p1", Scene("A promise kept", "tea", "soft warm light", (255, 170, 90)), then)
    assert s.moments[0]["place"] == "Mama Sato's izakaya" and s.moments[0]["night"] == then.night and "izakaya" in painter.calls[0][0]
    assert s.log[-1].startswith("[moment: ") and not then.moments


def test_somebody_who_stays_in_one_place_gets_pictures_too(tmp_path):
    s = _game(tmp_path)
    s.log, s.moments = ["p1: I look around."] * 2, []
    assert not moments.due(s, "p1", moments.mark(s))
    s.log.append("p1: I feed a stray cat.")
    assert moments.due(s, "p1", moments.mark(s))
    s.moments = [{"path": "x", "player": "p1", "place": s.location, "night": 1, "turn": 3}]
    s.log += ["p1: I wait."] * 7
    assert not moments.due(s, "p1", moments.mark(s))
    s.log.append("p1: I wait.")
    assert moments.due(s, "p1", moments.mark(s))


def test_no_picture_of_a_room_nobody_has_drawn(tmp_path):
    from narrator.movement import HOMES
    s = _game(tmp_path)
    s.moments, s.location = [], HOMES[s.characters["p1"].lifepath]
    s.log = ["p1: > I look around."] * 3 + ["p1: > I go home and sleep.", "p1: > I water the plant."]
    assert not moments.due(s, "p1", ("Kuroshio Docks", 0, []))
    s.log.append("p1: > I go to the Low-city shrine.")
    s.location = "Low-city shrine"
    assert moments.due(s, "p1", ("Kuroshio Docks", 0, []))
