"""A player who sends something while the story is being written must not be dropped (player test 2026-12-28)."""
import asyncio
import json

import uvicorn
import websockets

from engine.persistence import JSONFileSessionStore
from narrator.client import NarratorClient
from server.app import create_app


async def test_a_message_sent_during_a_long_turn_survives(tmp_path):
    async def slow_chat(**kw):
        await asyncio.sleep(2.5)
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": "Rain."}], "tool_call": {"tool": None}})}}

    class _NoImages:
        async def generate_portrait(self, *a, **k):
            return b"png"

        async def generate_scene(self, *a, **k):
            return b"png"

    async def nothing(**kw):
        return {}

    class _NoVoice:
        async def synthesize(self, *a, **k):
            raise RuntimeError("off")

        async def unload(self):
            pass

    app = create_app(JSONFileSessionStore(tmp_path), NarratorClient(chat_fn=slow_chat, generate_fn=nothing), _NoImages(), _NoVoice())
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error", ws_ping_interval=0.4, ws_ping_timeout=0.4))
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws/s1/p1", ping_interval=None) as ws:
            await ws.send(json.dumps({"type": "join", "character": {"player_id": "p1", "name": "R", "role": "solo", "lifepath": "nomad"}}))
            await ws.recv()
            await ws.send(json.dumps({"type": "action", "text": "I look around."}))
            await asyncio.sleep(0.2)
            await ws.send(json.dumps({"type": "approve_character"}))
            while True:
                view = json.loads(await asyncio.wait_for(ws.recv(), 15))
                if view.get("characters", {}).get("p1", {}).get("portrait_path"):
                    break
    finally:
        server.should_exit = True
        await task
