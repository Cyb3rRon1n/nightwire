import json

import pytest

from tools import review_panel as rp, studio_status as ss


@pytest.fixture
def dd(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "PANEL_DIR", tmp_path / "review" / "panel")
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(tmp_path))
    return tmp_path


def said(held):
    return {"front": {"ok": not held, "issues": [{"what": "x", "where": "y", "severity": "learned"}] if held else []}}


def test_new_round_keeps_the_old_one_and_flips_count_on_unchanged_pictures(dd):
    rp.save("c", "acting", said(False), 1, {"front": "aaa"})
    rp.save("c", "acting", said(True), 1, {"front": "aaa"})  # same picture, verdict changed
    rp.save("c", "acting", said(True), 1, {"front": "bbb"})  # new picture: not a flip
    hist = (dd / "review" / "panel" / "history" / "c.jsonl").read_text().splitlines()
    assert [json.loads(h)["reviewer"] for h in hist] == ["acting", "acting"]
    assert ss.flips(dd, ["c"]) == {"acting": [1, 1]}
    assert ss.rounds(dd, "c", "2000-01-01") == 3


def test_decisions_and_report(dd):
    (dd / "kai").mkdir()
    (dd / "kai" / "main-reference.png").write_bytes(b"")
    assert ss.ask(dd, "glasses?") == 1
    out = ss.report(dd)
    assert "not started: 1 (kai)" in out and "1. glasses?" in out
    ss.settle(dd, 1)
    assert "waiting on you: 0" in ss.report(dd)


def test_status_data_matches_the_report(dd):
    (dd / "kai").mkdir()
    (dd / "kai" / "main-reference.png").write_bytes(b"")
    ss.ask(dd, "glasses?")
    s = ss.status(dd)
    assert s["idle"] == ["kai"] and s["characters"] == []
    assert s["questions"] == [{"n": 1, "what": "glasses?", "asked": s["questions"][0]["asked"]}]
