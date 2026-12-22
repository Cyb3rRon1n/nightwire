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
    assert body["messages"][0]["content"].startswith("The pictures are attached in this order: front")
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
    assert len(out) == 2 and all(ok is False and p.exists() for _, p, ok in out)
    assert "bb" in str(out[0][1]) or out[0][0]
    assert Image.open(out[1][1]).convert("RGB").getpixel((0, 0)) != (255, 0, 0)
