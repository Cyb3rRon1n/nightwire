from fastapi.testclient import TestClient

from engine.persistence import JSONFileSessionStore
from server.app import create_app


def test_voices_and_their_word_times_are_served_and_saves_are_not(tmp_path):
    (tmp_path / "audio" / "s1").mkdir(parents=True)
    (tmp_path / "audio" / "s1" / "1-0.json").write_text("[]")
    (tmp_path / "s1.json").write_text('{"secret": 1}')
    client = TestClient(create_app(JSONFileSessionStore(tmp_path), None, None, None, opening_scene=False))
    ok = client.get("/media/audio/s1/1-0.json")
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "*"
    assert client.get("/media/s1.json").status_code == 404
    assert client.get("/media/audio/../s1.json").status_code == 404 and client.get("/media/audio/%2e%2e/s1.json").status_code == 404
    assert client.get("/media/%2Fs1.json").status_code == 404 and client.get("/media/./s1.json").status_code == 404
