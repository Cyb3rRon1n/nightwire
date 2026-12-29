"""An everyday picture never makes the next turn wait; a photo somebody asked for is finished (live, 2026-12-29)."""
import asyncio
import json
import time

import uvicorn
import websockets

from engine.persistence import JSONFileSessionStore
from narrator.cinema import Scene
from narrator.client import NarratorClient
from narrator.tts_backend import VoiceOption
from server import app as server_app
from tests.test_moments import _game


async def test_acting_while_a_picture_is_drawn(tmp_path, monkeypatch):
    done, drawn = [], []

    async def quick_chat(**kw):
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": f"Rain {time.monotonic()}."}], "tool_call": {"tool": None}})}}

    async def slow_picture(session, *a, **k):
        drawn.append((a[5] and a[5].title, a[6] and a[6].log[-1]))
        await asyncio.sleep(2 if done == ["asked"] else 40)
        done.append("finished")

    async def nothing(**kw):
        return {}

    class _Images:
        async def generate_moment(self, *a):
            return b""

    class _NoVoice:
        voices = [VoiceOption(id="v", gender=None)]

        async def synthesize(self, *a, **k):
            raise ValueError("off")

        async def unload(self):
            pass

    monkeypatch.setattr(server_app.pictures, "take", slow_picture)
    monkeypatch.setattr(server_app.pictures, "check", lambda *a: None)
    monkeypatch.setattr(server_app.moments, "due", lambda *a: True)
    big = [Scene("A promise kept", "tea", "soft light", (1, 2, 3))]  # the first turn is a big moment
    monkeypatch.setattr(server_app.cinema, "scene", lambda *a: big.pop() if big else None)
    store = JSONFileSessionStore(tmp_path)
    store.save(_game(tmp_path))
    app = server_app.create_app(store, NarratorClient(chat_fn=quick_chat, generate_fn=nothing), _Images(), _NoVoice())
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws/m/p1") as ws:
            async def until(ok):
                while True:
                    view = json.loads(await asyncio.wait_for(ws.recv(), 20))
                    if ok(view):
                        return view

            def drawing_after(text):
                return lambda v: v.get("drawing") and any(text in l for l in v.get("log", []))

            await ws.send(json.dumps({"type": "action", "text": "I wait."}))
            await until(drawing_after("I wait."))
            t = time.monotonic()
            await ws.send(json.dumps({"type": "action", "text": "I leave."}))
            await until(lambda v: any("I leave." in l for l in v.get("log", [])))
            assert time.monotonic() - t < 15 and not done  # the 40 s picture was stopped
            await until(drawing_after("I leave."))
            # The big moment that was stopped is drawn now, as it was then.
            assert [t for t, _ in drawn] == ["A promise kept", "A promise kept"] and drawn[0][1] == drawn[1][1]
            done.append("asked")
            await ws.send(json.dumps({"type": "picture"}))  # waits for its turn behind the 40 s picture's end
            await ws.send(json.dumps({"type": "action", "text": "I sleep."}))
            await until(lambda v: any("I sleep." in l for l in v.get("log", [])))
            assert done == ["asked", "finished"]
    finally:
        server.should_exit = True
        await task
    assert any("stopped, the story goes on" in l for l in store.load("m").log)
