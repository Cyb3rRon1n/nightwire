import json

import pytest

from engine.session import Session
from narrator.client import NarratorClient
from server import status
from server.status import Monitor, is_refusal
from tests.test_app import _client


@pytest.fixture(autouse=True)
def _nothing_told():
    status.told.clear()


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def _raised(fn):
    try:
        fn()
    except Exception as e:
        return e


def _game():
    clock = Clock()
    s = Session(session_id="s1", location="Kuroshio Docks", present=["Hachi"])
    return clock, Monitor(now=clock), s


def _turn(m, clock, s, *lines, kind="action", seconds=30, error=None):
    mark = m.start(s, kind)
    clock.t += seconds
    s.log += lines
    m.end(s, mark, error)
    return m.view({"s1": s}, 1)


def test_a_clean_turn_is_good_and_says_where_you_are():
    clock, m, s = _game()
    v = _turn(m, clock, s, "p1: I look.", "Rain.")
    game = v["games"][0]
    assert v["status"] == "good" and v["players"] == 1
    assert game["place"] == "Kuroshio Docks" and game["here"] == ["Hachi"] and game["problems"] == []
    assert game["last_turn"] == {"seconds": 30, "usual_seconds": None, "slow": False}


@pytest.mark.parametrize("line, level", [("[image error: down]", "alarm"), ("[empty reply: tool None]", "alarm"),
                                         ("[tool error: no body]", "handled"), ("[repeat redo]", "handled"),
                                         ("[referee error: x]", "alarm"),
                                         ('[referee: promise "x" is not in the scene, ignored]', "handled")])
def test_only_failures_ask_for_a_look(line, level):
    clock, m, s = _game()
    v = _turn(m, clock, s, line)
    assert [p["level"] for p in v["games"][0]["problems"]] == [level]
    assert v["status"] == ("look" if level == "alarm" else "good")


def test_an_alarm_clears_after_three_clean_turns_but_stays_listed():
    clock, m, s = _game()
    _turn(m, clock, s, "[image error: down]")
    assert [_turn(m, clock, s)["status"] for _ in range(3)] == ["look", "look", "good"]
    assert len(m.view({"s1": s}, 1)["games"][0]["problems"]) == 1


def test_a_failed_turn_is_an_alarm_and_a_refused_move_is_not():
    clock, m, s = _game()
    assert _turn(m, clock, s, error=RuntimeError("ollama is down"))["status"] == "look"
    from server.narration import resolve_roll
    refused = _raised(lambda: resolve_roll(Session(session_id="x"), "p1"))
    assert is_refusal(refused)  # "no roll pending"
    from narrator.client import create_narrator_backend
    import os
    from unittest.mock import patch
    with patch.dict(os.environ, {"NARRATOR_BACKEND": "nope"}):
        assert not is_refusal(_raised(create_narrator_backend))  # a ValueError too, but from narrator/


def test_a_slow_turn_is_marked_and_a_stuck_one_asks_for_a_look():
    clock, m, s = _game()
    for _ in range(5):
        _turn(m, clock, s)
    v = _turn(m, clock, s, seconds=100)
    assert v["games"][0]["last_turn"] == {"seconds": 100, "usual_seconds": 30, "slow": True} and v["status"] == "good"
    m.start(s, "action")
    clock.t += 301
    v = m.view({"s1": s}, 1)
    assert v["games"][0]["stuck"] and v["status"] == "look"


def test_phone_texts_stay_private():
    clock, m, s = _game()
    v = _turn(m, clock, s, "[tool error: meet me at swordfish]", kind="text", error=RuntimeError("meet me at swordfish"))
    assert "swordfish" not in json.dumps(v) and len(v["games"][0]["problems"]) == 2


def test_only_the_newest_games_are_kept():
    clock, m, _ = _game()
    sessions = {f"g{i}": Session(session_id=f"g{i}") for i in range(8)}
    for s in sessions.values():
        clock.t += 1
        m.end(s, m.start(s, "action"))
    assert [g["id"] for g in m.view(sessions, 0)["games"]] == ["g7", "g6", "g5", "g4", "g3"]


def test_the_page_shows_a_real_turn_failing_and_saves_nothing(tmp_path):
    async def broken(**kwargs):
        raise ConnectionError("ollama is down")
    client = _client(tmp_path, narrator_client=NarratorClient(chat_fn=broken))
    assert client.get("/api/status").json() == {"status": "good", "players": 0, "games": []}
    with client.websocket_connect("/ws/s1/p1") as ws:
        ws.send_json({"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}})
        while ws.receive_json().get("type") == "error":
            pass
        ws.send_json({"type": "action", "text": "I ask Mei Lan about Mitsu."})
        while ws.receive_json().get("type") != "error":
            pass
        v = client.get("/api/status").json()
    game = v["games"][0]
    assert v["status"] == "look" and any(p["text"] == "A turn failed" for p in game["problems"])
    assert any(t["to"] == "Mei Lan" for t in game["ties"])  # what the narrator was told
    assert "problems" not in json.loads((tmp_path / "s1.json").read_text())
    assert "s1" in status.told


def test_preparing_suggested_moves_shows_as_running_but_is_not_a_turn():
    clock, m, s = _game()
    _turn(m, clock, s, "[image error: down]")
    mark = m.start(s, "suggestions")
    clock.t += 5
    assert m.view({"s1": s}, 1)["games"][0]["running"] == {"kind": "suggestions", "seconds": 5}
    s.log.append("[chips error: bad]")
    m.end(s, mark)
    game = m.view({"s1": s}, 1)["games"][0]
    assert game["last_turn"]["seconds"] == 30 and [p["text"] for p in game["problems"]] == ["Suggested moves failed", "A picture failed"]
