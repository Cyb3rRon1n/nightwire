from fastapi.testclient import TestClient

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import music
from narrator.world import kuroshio
from server.app import create_app


def test_every_district_has_a_track_and_danger_changes_it():
    for d in kuroshio().districts:
        s = Session(session_id="m", location=d.name)
        t = music.track(s)
        assert (music.MUSIC_DIR.parent / t["src"]).is_file() and 0 <= t["start"] < t["end"] and "tense" not in t["src"]
    s.characters["p1"] = CharacterSheet("p1", "Ruth", "fixer", "streetkid", pending_repo="arm")
    assert "tense" in music.track(s)["src"]
    assert music.track(Session(session_id="new"))["src"]  # nowhere yet


def test_the_page_may_read_music_but_nothing_else(tmp_path):
    c = TestClient(create_app(JSONFileSessionStore(tmp_path), None, None, None))
    r = c.get("/music/menu-s11.m4a")
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-origin" not in c.get("/api/live").headers
