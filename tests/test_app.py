import base64
import json

from fastapi.testclient import TestClient

from engine.persistence import JSONFileSessionStore
from narrator.client import NarratorClient
from narrator.tts_backend import VoiceOption
from server.app import create_app


async def _unused_chat_fn(*, model, messages, format):
    raise AssertionError("narrator should not be called by this test")


async def _unused_generate_fn(**kwargs):
    raise AssertionError("unload should not be called by this test")


class _UnusedImageBackend:
    async def generate_portrait(self, description, reference_photos=None):
        raise AssertionError("image backend should not be called by this test")

    async def generate_scene(self, prompt, reference_paths):
        raise AssertionError("image backend should not be called by this test")


class _UnusedTTSBackend:
    # A single dummy voice, not an empty list - assign_voice() (Task 5)
    # indexes into whatever voice bank it's given, so an empty list would
    # crash with IndexError before synthesize()'s AssertionError ever
    # fires. This backend is only safe to use with tests that never send
    # an "action" message at all.
    voices = [VoiceOption(id="unused", gender=None)]

    async def synthesize(self, text, voice):
        raise AssertionError("tts backend should not be called by this test")

    async def unload(self):
        pass


class FakeTTSBackend:
    voices = [VoiceOption(id="af_heart", gender="female")]

    async def synthesize(self, text, voice):
        return b"fake-wav-bytes"


def _client(tmp_path, narrator_client=None, image_backend=None, tts_backend=None):
    store = JSONFileSessionStore(tmp_path)
    client = narrator_client or NarratorClient(chat_fn=_unused_chat_fn, generate_fn=_unused_generate_fn)
    backend = image_backend or _UnusedImageBackend()
    tts = tts_backend or _UnusedTTSBackend()
    return TestClient(create_app(store, client, backend, tts, opening_scene=False))  # its narration: test_narration


def test_join_broadcasts_a_filtered_view_back_to_the_sender(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        view = ws.receive_json()

    assert view["characters"]["p1"]["name"] == "Rook"
    assert view["session_id"] == "s1"


def test_second_player_join_broadcasts_a_redacted_view_to_the_first(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws1:
        ws1.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws1.receive_json()  # p1's own join broadcast

        with client.websocket_connect("/ws/s1/p2") as ws2:
            ws2.send_json({
                "type": "join",
                "character": {"player_id": "p2", "name": "Ghost", "role": "netrunner", "lifepath": "corpo"},
            })
            ws2.receive_json()  # p2's own join broadcast

            view = ws1.receive_json()  # p1 re-broadcast after p2 joins

    assert "inventory" not in view["characters"]["p2"]
    assert view["characters"]["p2"]["name"] == "Ghost"


def test_invalid_message_sends_an_error_without_closing_the_connection(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "nonsense"})
        error = ws.receive_json()
        assert error["type"] == "error"
        assert "unknown message type" in error["message"]

        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        view = ws.receive_json()
        assert view["characters"]["p1"]["name"] == "Rook"


def test_join_with_a_character_id_not_matching_the_url_is_rejected(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "someone-else", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        error = ws.receive_json()
        assert error["type"] == "error"
        assert "does not match" in error["message"]


def test_two_connections_to_the_same_session_share_state(tmp_path):
    client = _client(tmp_path)
    with client, client.websocket_connect("/ws/s1/p1") as ws1, client.websocket_connect("/ws/s1/p2") as ws2:
        ws1.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws1.receive_json()  # p1's own join broadcast

        ws2.send_json({
            "type": "join",
            "character": {"player_id": "p2", "name": "Ghost", "role": "netrunner", "lifepath": "corpo"},
        })
        ws2.receive_json()  # p2's own join broadcast
        ws1.receive_json()  # p1 re-broadcast after p2 joins

        # p1 (the first connection) mutates the session.
        ws1.send_json({"type": "advance_turn"})
        view1 = ws1.receive_json()
        view2 = ws2.receive_json()

    # Both connections' views must still contain both characters — a private
    # per-connection Session would drop p2 from p1's broadcast and vice versa.
    assert "p1" in view1["characters"]
    assert "p2" in view1["characters"]
    assert "p1" in view2["characters"]
    assert "p2" in view2["characters"]


def test_state_persists_across_a_reconnect(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "advance_turn"})
        view = ws.receive_json()

    assert "p1" in view["characters"]


def test_action_message_triggers_the_narrator_and_broadcasts_narration(tmp_path):
    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps({
            "narration": [{"speaker": "narrator", "text": "The alley is quiet."}], "tool_call": {"tool": None},
        })}}
    narrator_client = NarratorClient(chat_fn=chat_fn)
    client = _client(tmp_path, narrator_client, tts_backend=FakeTTSBackend())

    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "action", "text": "I look around."})
        view = ws.receive_json()

    assert "The alley is quiet." in view["log"]


def test_action_message_with_a_narration_segment_synthesizes_audio(tmp_path):
    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps({
            "narration": [{"speaker": "narrator", "text": "The alley is quiet."}],
            "tool_call": {"tool": None},
        })}}
    narrator_client = NarratorClient(chat_fn=chat_fn)

    client = _client(tmp_path, narrator_client, tts_backend=FakeTTSBackend())

    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "action", "text": "I look around."})
        view = ws.receive_json()

    assert any(line.startswith("[audio: ") for line in view["log"])


def test_action_message_missing_text_sends_an_error(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "action"})
        error = ws.receive_json()

    assert error["type"] == "error"
    assert "text" in error["message"]


def test_approve_character_generates_and_broadcasts_a_portrait(tmp_path):
    generate_calls = []

    async def generate_fn(**kwargs):
        generate_calls.append(kwargs)

    narrator_client = NarratorClient(chat_fn=_unused_chat_fn, generate_fn=generate_fn)

    class FakeImageBackend:
        async def generate_portrait(self, description, reference_photos=None):
            assert "Rook" in description
            return b"fake-portrait-bytes"

        async def generate_scene(self, prompt, reference_paths):
            raise AssertionError("not exercised by this test")

    client = _client(tmp_path, narrator_client, FakeImageBackend())

    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "approve_character"})
        assert ws.receive_json()["sketching"] == "Drawing"
        view = ws.receive_json()

    assert generate_calls == [{"model": narrator_client.model, "keep_alive": 0}]
    portrait_path = view["characters"]["p1"]["portrait_path"]
    assert portrait_path is not None
    assert (tmp_path / portrait_path).read_bytes() == b"fake-portrait-bytes"


def test_approve_character_with_reference_photos_forwards_them_to_the_image_backend(tmp_path):
    generate_calls = []

    async def generate_fn(**kwargs):
        generate_calls.append(kwargs)

    narrator_client = NarratorClient(chat_fn=_unused_chat_fn, generate_fn=generate_fn)
    photo_url = "data:image/png;base64," + base64.b64encode(b"fake-face-bytes").decode()
    seen = {}

    class FakeImageBackend:
        async def generate_portrait(self, description, reference_photos=None):
            seen["reference_photos"] = reference_photos
            return b"fake-portrait-bytes"

        async def generate_scene(self, prompt, reference_paths):
            raise AssertionError("not exercised by this test")

    client = _client(tmp_path, narrator_client, FakeImageBackend())

    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "approve_character", "reference_photos": [photo_url]})
        assert ws.receive_json()["sketching"] == "Drawing"
        view = ws.receive_json()

    assert seen["reference_photos"] == [photo_url]
    assert view["characters"]["p1"]["portrait_path"] is not None


def test_approve_character_with_too_many_reference_photos_sends_an_error(tmp_path):
    client = _client(tmp_path)  # default _UnusedImageBackend proves it's never called
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "approve_character", "reference_photos": ["a", "b", "c"]})
        error = ws.receive_json()

    assert error["type"] == "error"
    assert "at most 2" in error["message"]


def test_approve_character_without_a_joined_character_sends_an_error(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "approve_character"})
        error = ws.receive_json()

    assert error["type"] == "error"


def test_roll_message_with_nothing_pending_sends_an_error(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()

        ws.send_json({"type": "roll"})
        error = ws.receive_json()

    assert error["type"] == "error"
    assert "no roll pending" in error["message"]


def test_roll_is_broadcast_before_the_resolution_narration(tmp_path):
    calls = []

    async def chat_fn(*, model, messages, format):
        calls.append(1)
        if len(calls) == 1:
            payload = {"narration": [{"speaker": "narrator", "text": "The guard watches."}], "tool_call": {
                "tool": "request_roll",
                "tool_args": {"player_id": "p1", "attribute": "reflexes", "skill": "stealth", "stakes": "low", "reason": "slip past"},
            }}
        else:
            payload = {"narration": [{"speaker": "narrator", "text": "You slip by."}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    client = _client(tmp_path, NarratorClient(chat_fn=chat_fn), tts_backend=FakeTTSBackend())
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        ws.receive_json()
        ws.send_json({"type": "action", "text": "I sneak."})
        ws.receive_json()

        ws.send_json({"type": "roll"})
        first = ws.receive_json()
        second = ws.receive_json()

    assert any(line.startswith("[roll: ") for line in first["log"])
    assert "You slip by." not in first["log"] and len(calls) == 2
    assert "You slip by." in second["log"]


def test_place_art_is_served(tmp_path):
    response = _client(tmp_path).get("/place-art/mama-satos-izakaya.jpg")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"


def test_character_art_is_served(tmp_path):
    response = _client(tmp_path).get("/character-art/mama-sato.jpg")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"


def test_a_known_player_gets_the_game_on_connect(tmp_path):
    # Dry run 2026-11-06: after a refresh or a server restart the screen waited forever, because nothing was sent
    # until the player acted.
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}})
        ws.receive_json()
    with client.websocket_connect("/ws/s1/p1") as ws:
        view = ws.receive_json()
        assert view["type"] == "state" and view["characters"]["p1"]["name"] == "Rook"


def test_join_needs_a_name_role_and_lifepath(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "  ", "role": "", "lifepath": ""}})
        reply = ws.receive_json()
        assert reply["type"] == "error" and "name" in reply["message"]


def test_text_message_is_routed_and_unknown_contacts_are_refused(tmp_path):
    from engine import phone
    from engine.character import CharacterSheet
    from engine.session import Session

    class Judge:
        async def judge(self, messages, schema):
            return {"reply": "On my way."}

    seeded = Session(session_id="s1")
    seeded.characters["p1"] = CharacterSheet(player_id="p1", name="Rook", role="solo", lifepath="streetkid")
    phone.add_contact(seeded, "p1", "Mika", "partner")["trust"] = 5.0
    JSONFileSessionStore(tmp_path).save(seeded)

    client = _client(tmp_path, Judge())
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "to": "Nobody", "text": "hi"})
        assert "not in your contacts" in ws.receive_json()["message"]
        ws.send_json({"type": "text", "to": "Mika", "text": "hi"})
        ws.receive_json()

    thread = JSONFileSessionStore(tmp_path).load("s1").phone["p1"]["threads"]["Mika"]
    assert [m["text"] for m in thread] == ["hi", "On my way."]


def test_a_new_player_sees_their_sheet_then_the_opening_scene(tmp_path):
    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": "Rain on the noodle stall."}],
                                                    "tool_call": {"tool": None}})}}
    narrator = NarratorClient(chat_fn=chat_fn, generate_fn=_unused_generate_fn)
    app = create_app(JSONFileSessionStore(tmp_path), narrator, _UnusedImageBackend(), FakeTTSBackend())
    with TestClient(app).websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}})
        first = ws.receive_json()
        assert first["characters"]["p1"]["name"] == "Rook" and "Rain on the noodle stall." not in first["log"]
        then = ws.receive_json()
    assert "Rain on the noodle stall." in then["log"] and then["location"] == "Ikebe Low"
    assert then["active_objectives"] == ["Pick up Jun's case from Hachi at Kuroshio Docks"]


def test_each_player_sees_only_their_own_chips(tmp_path):
    from server.views import build_view
    from engine.session import Session
    from engine.character import CharacterSheet
    session = Session(session_id="s1", suggestions={"p1": [
        {"id": "a", "text": "I wait.", "skill": None, "attribute": None, "stakes": None, "difficulty": None,
         "chance": None}]})
    for pid in ("p1", "p2"):
        session.characters[pid] = CharacterSheet(player_id=pid, name=pid, role="solo", lifepath="streetkid")
    assert build_view(session, "p1")["suggestions"] == [
        {"id": "a", "text": "I wait.", "skill": None, "attribute": None, "difficulty": None, "chance": None,
         "goal": False}]
    assert build_view(session, "p2")["suggestions"] == []


def test_a_chips_chance_follows_the_current_sheet(tmp_path):
    from server.views import build_view
    from engine.session import Session
    from engine.character import CharacterSheet
    chip = {"id": "a", "text": "I talk the doorman down.", "skill": "persuasion", "attribute": "presence",
            "stakes": "normal", "difficulty": "moderate"}
    session = Session(session_id="s1", suggestions={"p1": [chip]})
    session.characters["p1"] = CharacterSheet(player_id="p1", name="p1", role="solo", lifepath="streetkid")
    before = build_view(session, "p1")["suggestions"][0]["chance"]
    session.characters["p1"].skills["persuasion"] = session.characters["p1"].skills.get("persuasion", 0) + 2
    assert build_view(session, "p1")["suggestions"][0]["chance"] > before
    assert build_view(session, "p2")["suggestions"] == []


def test_live_counts_connected_players_so_train_can_step_aside(tmp_path):
    client = _client(tmp_path)
    assert client.get("/api/live").json() == {"players": 0}
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}})
        ws.receive_json()
        assert client.get("/api/live").json() == {"players": 1}
    assert client.get("/api/live").json() == {"players": 0}


def test_non_object_messages_send_an_error_without_closing_the_connection(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        for bad in ([], "x", 5, {"type": "join", "character": "x"}):
            ws.send_json(bad)
            assert ws.receive_json()["type"] == "error"
        ws.send_json({
            "type": "join",
            "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"},
        })
        assert ws.receive_json()["characters"]["p1"]["name"] == "Rook"


def test_a_corrupt_session_file_sends_an_error_and_keeps_the_file(tmp_path):
    (tmp_path / "s1.json").write_text('{"session_id": "s1", "charac')
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s1/p1") as ws:
        error = ws.receive_json()
        assert error["type"] == "error"
        assert "could not be loaded" in error["message"]
    assert (tmp_path / "s1.json").read_text() == '{"session_id": "s1", "charac'


def test_a_move_is_taken_back_over_the_socket(tmp_path):
    client = _client(tmp_path)
    with client.websocket_connect("/ws/s9/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}})
        ws.receive_json()
        ws.send_json({"type": "action", "text": "> can I go back one turn?"})
        view = ws.receive_json()
        while not any("can't be taken back" in line for line in view["log"]):
            view = ws.receive_json()
        assert view["can_take_back"] is False
