import io
import json

import pytest
from PIL import Image

from tools import nuc_juror, review_panel

GOOD = json.dumps({"front": {"ok": True, "issues": []}})


def fake_urlopen(reply=GOOD, seen=None):
    def f(req, timeout=None):
        if seen is not None:
            seen.append((req, timeout))
        return io.BytesIO(json.dumps({"message": {"content": reply}}).encode())
    return f


@pytest.fixture
def pic(tmp_path):
    p = tmp_path / "front.png"
    Image.new("RGB", (8, 8), "red").save(p)
    return p


def test_judge_card_saves_nuc_answer(monkeypatch, tmp_path, pic, capsys):
    seen = []
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen", fake_urlopen(seen=seen))
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    ans = nuc_juror.judge_card("c1", "model", "Judge.", {"front": pic})
    assert ans == {"front": {"ok": True, "issues": []}}
    assert json.loads((tmp_path / "panel" / "c1.json").read_text())["nuc-model"] == ans
    body = json.loads(seen[0][0].data)
    assert body["think"] is False and body["stream"] is False and body["format"] == "json"
    assert body["messages"][0]["content"].startswith("One picture is attached: the front view")
    assert len(body["messages"][0]["images"]) == 1


def test_timeout_is_unavailable(monkeypatch, tmp_path, pic, capsys):
    def boom(req, timeout=None):
        raise TimeoutError("slow")
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen", boom)
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    assert nuc_juror.judge_card("c1", "model", "x", {"front": pic}) is None
    assert "NUC unavailable" in capsys.readouterr().out
    assert not (tmp_path / "panel").exists()


def test_bad_answer_rejected(monkeypatch, tmp_path, pic, capsys):
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen", fake_urlopen("not json"))
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    assert nuc_juror.judge_card("c1", "model", "x", {"front": pic}) is None
    assert "NUC answer rejected" in capsys.readouterr().out
    assert not (tmp_path / "panel").exists()


def test_only_model_and_continuity():
    with pytest.raises(ValueError):
        nuc_juror.judge_card("c1", "style", "x", {})


def test_controls(monkeypatch, tmp_path):
    root = tmp_path / "dd"
    for who in ("aa", "bb"):
        d = root / who / "wardrobe" / "work" / "sheet"
        d.mkdir(parents=True)
        Image.new("RGB", (8, 8), "red").save(d / "front.png")
    monkeypatch.setattr(nuc_juror, "DESIGN_DATA", root)
    monkeypatch.setattr(nuc_juror, "CONTROLS", tmp_path / "ctl")
    out = nuc_juror.controls("aa", "work")
    assert len(out) == 2 and all(ok is False and p.exists() for _, p, ok, _ in out)
    assert out[0][0] == "another character (bb)" and out[0][3] == "model" and out[1][3] == "continuity"
    assert Image.open(out[1][1]).convert("RGB").getpixel((0, 0)) != (255, 0, 0)


def test_one_call_per_view_and_merged(monkeypatch, tmp_path, pic):
    replies = iter([json.dumps({"front": {"ok": True, "issues": []}}), json.dumps({"back": {"ok": False, "issues": [
        {"what": "x", "where": "y", "severity": "identity"}]}})])
    seen = []

    def f(req, timeout=None):
        seen.append(len(json.loads(req.data)["messages"][0]["images"]))
        return io.BytesIO(json.dumps({"message": {"content": next(replies)}}).encode())
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen", f)
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    ans = nuc_juror.judge_card("c1", "continuity", "p", {"front": pic, "back": pic})
    assert seen == [1, 1] and set(ans) == {"front", "back"}
    assert set(json.loads((tmp_path / "panel" / "c1.json").read_text())["nuc-continuity"]) == {"front", "back"}


def test_any_view_failing_stores_nothing(monkeypatch, tmp_path, pic, capsys):
    replies = iter([GOOD, "garbage"])
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen",
                        lambda req, timeout=None: io.BytesIO(json.dumps({"message": {"content": next(replies)}}).encode()))
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    assert nuc_juror.judge_card("c1", "model", "p", {"front": pic, "back": pic}) is None
    assert "back" in capsys.readouterr().out and not (tmp_path / "panel").exists()
    calls = iter([GOOD])

    def f(req, timeout=None):
        if not (r := next(calls, None)):
            raise TimeoutError("slow")
        return io.BytesIO(json.dumps({"message": {"content": r}}).encode())
    monkeypatch.setattr(nuc_juror.urllib.request, "urlopen", f)
    assert nuc_juror.judge_card("c1", "model", "p", {"front": pic, "back": pic}) is None
    assert not (tmp_path / "panel").exists()


def test_control_cli_runs_only_matching(monkeypatch, tmp_path, capsys):
    ctl = [("a", tmp_path / "a.png", False, "model"), ("b", tmp_path / "b.png", False, "continuity")]
    monkeypatch.setattr(nuc_juror, "controls", lambda w, s: ctl)
    monkeypatch.setattr(review_panel, "brief", lambda *a, **k: "p")
    monkeypatch.setattr(nuc_juror, "judge", lambda r, p, i, **k: {"front": {"ok": False, "issues": []}})
    nuc_juror.main(["control", "model", "x:y"])
    out = capsys.readouterr().out
    assert "a: PASS" in out and "b:" not in out
