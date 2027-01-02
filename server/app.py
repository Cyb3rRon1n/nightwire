import json
import asyncio
import copy

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import cinema, makeover, moments
from narrator.client import NarratorClient
from narrator.image_backend import ImageBackend
from narrator.music import MUSIC_DIR
from narrator.place_art import ART_DIR
from narrator.tts_backend import TTSBackend
from server.connection_manager import ConnectionManager
from server import moments as pictures, takeback
from server.dispatch import handle_message
from server.narration import handle_action, narrate_roll, open_scene, refresh_friends, refresh_suggestions, resolve_roll
from server.phone_turns import deliver_due, handle_text
from server.portrait import handle_approve_character, handle_figure, handle_restyle
from server.status import Monitor
from server.views import build_view


class _Open(StaticFiles):
    """The page decodes music itself (gapless loops), and it is served from another port: say that it may."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response


class _Media(StaticFiles):
    """Pictures and voices of a game. The saves lie in the folder itself and are nobody's to open; the page may read a voice
    line's word times from its own address."""

    def lookup_path(self, path: str):
        return super().lookup_path(path) if "/" in path.replace("\\", "/").strip("/") else ("", None)

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        if str(full_path).endswith(".json"):
            response.headers["Access-Control-Allow-Origin"] = "*"
        return response


HURRY = ("action", "roll", "restyle")  # a picture the game draws by itself stops for these


def _plain_error(e: Exception) -> str:
    """The game's own refusals ("roll first") are written for players; a storyteller or picture failure is not (live
    test 2026-12-28: a new player saw a screen of JSON errors)."""
    if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) and "structured output" not in str(e) and "\n" not in str(e):
        return str(e)
    return "That didn't work this time, but your game is safe. Please try again."


def create_app(
    store: JSONFileSessionStore,
    narrator_client: NarratorClient,
    image_backend: ImageBackend,
    tts_backend: TTSBackend,
    opening_scene: bool = True,
) -> FastAPI:
    app = FastAPI()
    # Serves generated portraits/scene images (sessions/portraits/..., sessions/images/...)
    # - store.directory always exists (JSONFileSessionStore creates it), the
    # portrait/image subdirs are created lazily on first write.
    app.mount("/media", _Media(directory=store.directory), name="media")
    if ART_DIR.is_dir():  # approved place art (tools/export_place_art.py), named by StateView.location_art
        app.mount("/place-art", StaticFiles(directory=ART_DIR), name="place-art")
    character_art = ART_DIR.parent / "character_art"
    if character_art.is_dir():  # approved NPC portraits (tools/export_character_art.py) for the conversation
        app.mount("/character-art", StaticFiles(directory=character_art), name="character-art")
    app.mount("/music", _Open(directory=MUSIC_DIR), name="music")
    manager = ConnectionManager()
    monitor = Monitor()
    sessions: dict[str, Session] = {}  # ponytail: single-process; needs a real store if ever multi-worker

    locks: dict[str, asyncio.Lock] = {}

    waiting: dict[str, int] = {}  # actions sent and not yet begun, per game
    late: dict[str, tuple[cinema.Scene, Session, str]] = {}  # a big moment still to be drawn: what, the game as it was, whose

    async def _picture(session: Session, player_id: str, inbox: asyncio.Queue | None = None,
                       scene: cinema.Scene | None = None, then: Session | None = None, work=None) -> None:
        if scene:
            then = then or copy.deepcopy(session)
            late.pop(session.session_id, None)
        session.drawing = player_id
        await manager.broadcast(session.session_id, session)
        drawing = asyncio.create_task(work or pictures.take(session, store, narrator_client, image_backend, tts_backend, player_id, scene, then,
                                                    eyes=inbox is not None))
        try:
            # A picture the game takes by itself gives way to the story: the next turn waited 60-87 s for one (live,
            # 2026-12-29). A big moment's is drawn later, when nobody is waiting. A photo somebody asked for is finished.
            while not drawing.done():
                await asyncio.wait({drawing}, timeout=0.2)
                if inbox is not None and waiting.get(session.session_id) and not drawing.done():
                    drawing.cancel()
                    await asyncio.wait({drawing})
            if drawing.cancelled():
                session.log.append("[picture note: stopped, the story goes on]")
                if scene:
                    late[session.session_id] = scene, then, player_id
            else:
                drawing.result()
        finally:
            drawing.cancel()  # does nothing when it is done; the player's connection may have been closed
            session.drawing = None
            store.save(session)
            if inbox is None or inbox.empty():  # a waiting action shows its own result; this would wipe it off the page
                await manager.broadcast(session.session_id, session)

    async def _handle(session: Session, player_id: str, message: dict) -> None:
        if message.get("type") in ("action", "roll", "join", "approve_character", "draw_figure") and hasattr(image_backend, "make_room"):
            if await image_backend.make_room() and hasattr(narrator_client, "back_on_card"):
                await narrator_client.back_on_card()
        if takeback.asks(message):
            takeback.take(session, player_id, message)
            late.pop(session.session_id, None)
        elif message.get("type") == "action":
            await handle_action(session, narrator_client, store, image_backend, tts_backend, player_id, message)
            await deliver_due(session, narrator_client, player_id)
        elif message.get("type") == "text":
            await handle_text(session, narrator_client, player_id, message)
        elif message.get("type") == "roll":
            rolled = resolve_roll(session, player_id, overclock=message.get("overclock"))
            # Show the die landing now; the resolution narration (slow) follows.
            store.save(session)
            await manager.broadcast(session.session_id, session)
            await narrate_roll(session, narrator_client, store, image_backend, tts_backend, player_id, rolled)
            await deliver_due(session, narrator_client, player_id)
        elif message.get("type") == "picture":
            pictures.check(session, image_backend, player_id)
            await _picture(session, player_id)
        elif message.get("type") == "approve_character":
            await handle_approve_character(session, store, narrator_client, image_backend, player_id, message,
                                           tts_backend=tts_backend, show=lambda: manager.broadcast(session.session_id, session),
                                           stop=lambda: waiting.get(session.session_id, 0) > 0)
        elif message.get("type") == "draw_figure":
            await handle_figure(session, store, narrator_client, image_backend, player_id, message, tts_backend=tts_backend,
                                show=lambda: manager.broadcast(session.session_id, session), stop=lambda: waiting.get(session.session_id, 0) > 0)
        elif message.get("type") == "join":
            is_new = player_id not in session.characters
            handle_message(session, message, player_id)
            if is_new and opening_scene:
                # Show the sheet straight away; the opening scene (slow) follows.
                store.save(session)
                await manager.broadcast(session.session_id, session)
                await open_scene(session, narrator_client, store, image_backend, tts_backend, player_id)
        else:
            handle_message(session, message, player_id)

    @app.get("/api/live")
    async def live() -> dict:
        return {"players": manager.live_players()}

    @app.get("/api/status")
    async def game_status() -> dict:  # the Studio's Game tab (server/status.py)
        return monitor.view(sessions, manager.live_players())

    @app.websocket("/ws/{session_id}/{player_id}")
    async def websocket_endpoint(websocket: WebSocket, session_id: str, player_id: str) -> None:
        await websocket.accept()
        if session_id not in sessions:
            try:
                loaded = store.load(session_id)
            except Exception as e:  # a bad id or a damaged save: say so and leave the file alone
                await websocket.send_json({"type": "error", "message": f"session {session_id!r} could not be loaded: {e}"})
                await websocket.close()
                return
            sessions[session_id] = loaded or Session(session_id=session_id)
        session = sessions[session_id]
        manager.connect(session_id, player_id, websocket)
        if player_id in session.characters:
            # A returning player (refresh, server restart, second tab) gets the game straight away instead of a join form.
            await websocket.send_json(build_view(session, player_id))
        elif hasattr(narrator_client, "wake") and manager.live_players() == 1:  # nobody else, so no picture is being drawn
            waking = asyncio.create_task(narrator_client.wake())  # noqa: F841 - the name keeps it alive

        # Keep reading while a turn runs. Without this, anything sent mid-turn (a photo during the opening) stopped the
        # server reading "still here" replies too, so it dropped the player after 20-40 s and lost the message
        # (player test 2026-12-28).
        inbox: asyncio.Queue = asyncio.Queue()

        async def read() -> None:
            while True:
                try:
                    sent = await websocket.receive_json()
                    if isinstance(sent, dict) and sent.get("type") in HURRY:
                        waiting[session_id] = waiting.get(session_id, 0) + 1
                    inbox.put_nowait(sent)
                except Exception as e:  # gone, or a frame that can't be read
                    inbox.put_nowait(e)
                    if isinstance(e, (WebSocketDisconnect, RuntimeError)):
                        return

        reader = asyncio.create_task(read())
        try:
            while True:
                try:
                    message = await inbox.get()
                    if isinstance(message, Exception):
                        raise message
                except WebSocketDisconnect:
                    raise
                except Exception as e:
                    try:
                        await websocket.send_json({"type": "error", "message": f"invalid message: {e}"})
                    except RuntimeError:  # the socket already closed (playthrough 2026-11-07 traceback): stop listening
                        break
                    continue

                if not isinstance(message, dict):
                    await websocket.send_json({"type": "error", "message": "invalid message: expected a JSON object"})
                    continue
                if message.get("type") == "join":
                    character = message.get("character")
                    character_id = character.get("player_id") if isinstance(character, dict) else None
                    if character_id != player_id:
                        await websocket.send_json({
                            "type": "error",
                            "message": f"character.player_id {character_id!r} does not match connection player_id {player_id!r}",
                        })
                        continue

                # One turn at a time per session (dry run 2026-11-06: two players acting at once ran two narrations
                # in parallel, each written without the other). Others' messages wait here.
                async with locks.setdefault(session_id, asyncio.Lock()):
                    if message.get("type") in HURRY:
                        waiting[session_id] -= 1
                    mark = monitor.start(session, str(message.get("type")))
                    was = takeback.before(session, message)
                    before, big, stood = moments.mark(session), cinema.mark(session, player_id), session.location
                    try:
                        await _handle(session, player_id, message)
                    except Exception as e:
                        monitor.end(session, mark, e)
                        print(f"turn failed: {type(e).__name__}: {str(e)[:300]}", flush=True)  # the player gets plain words, the log the cause
                        try:
                            await websocket.send_json({"type": "error", "message": _plain_error(e)})
                        except RuntimeError:  # closed mid-turn
                            break
                        continue
                    monitor.end(session, mark)
                    takeback.after(session, player_id, message, was)
                    store.save(session)
                    await manager.broadcast(session_id, session)
                    if message.get("type") in ("action", "roll", "join") and not (
                            message.get("type") == "action" and session.log[-1:] and session.log[-1].startswith("[ooc: ")):  # no turn taken
                        # After the story went out, so chips never delay it.
                        mark = monitor.start(session, "suggestions")  # the next action waits for these
                        try:
                            await refresh_suggestions(session, narrator_client, player_id)
                        finally:
                            monitor.end(session, mark)
                        refresh_friends(session, player_id, moved=session.location != stood)
                        if player_id in session.suggestions:
                            store.save(session)
                            await manager.broadcast(session_id, session)
                    if takeback.asks(message):
                        continue  # back in the old place is no arrival: no picture
                    # A picture of the moment, when there is one and nobody is waiting for the story.
                    if message.get("type") in ("action", "roll", "end_combat", "restyle") and hasattr(image_backend, "generate_moment") and inbox.empty():
                        scene = cinema.scene(session, player_id, big)
                        whose, then = player_id, None
                        if scene is None and session_id in late:
                            scene, then, whose = late[session_id]
                        new_look = next((p for p in (player_id, *session.characters) if makeover.waiting(session, p)), None) if hasattr(image_backend, "edit") else None
                        if new_look:
                            takeback.forget(session)  # a drawing was paid for with this move
                            mark = monitor.start(session, "picture")
                            try:
                                await _picture(session, new_look, inbox, work=handle_restyle(session, store, narrator_client, image_backend, tts_backend, new_look,
                                               show=lambda: manager.broadcast(session.session_id, session)))
                                monitor.end(session, mark)
                            except Exception as e:  # noqa: BLE001 - the story already has it
                                c = session.characters[new_look]
                                if c.style.get("page"):  # only the story can change how they look without a drawing
                                    makeover.put_on(c, c.portrait_path)
                                c.style["draw"] = False
                                session.log.append(f"[image error: new look, {e}]")
                                if message.get("type") == "restyle" and new_look == player_id:
                                    await manager.broadcast(session_id, session)
                                    try:
                                        await websocket.send_json({"type": "error", "message": "That look couldn't be drawn this time. Please try again."})
                                    except RuntimeError:  # closed while it was drawn
                                        break
                                monitor.end(session, mark, e)
                        elif message.get("type") == "restyle":
                            pass
                        elif scene or (message.get("type") != "end_combat" and moments.due(session, player_id, before)):
                            mark = monitor.start(session, "picture")
                            try:
                                await _picture(session, whose, inbox, scene, then)
                                monitor.end(session, mark)
                            except Exception as e:  # noqa: BLE001 - nobody asked for it, so nobody is told
                                session.log.append(f"[image error: {e}]")
                                monitor.end(session, mark, e)
        except WebSocketDisconnect:
            pass
        finally:
            reader.cancel()
            left = sum(isinstance(m, dict) and m.get("type") in HURRY for m in (inbox.get_nowait() for _ in range(inbox.qsize())))
            waiting[session_id] = waiting.get(session_id, 0) - left
            manager.disconnect(session_id, player_id, websocket)

    return app
