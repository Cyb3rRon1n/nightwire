import json

from tools import gate_office, review_panel


def test_tally_saves_each_answer_once_and_applies_the_rule(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    calls = []

    def fake_run(cmd, **kw):  # stands in for `review_panel save CARD ROLE FILE --views V --sitting S`
        calls.append(cmd)
        card, role, f, s = cmd[4], cmd[5], cmd[6], int(cmd[-1])
        review_panel.save(card, role, json.loads(open(f).read()), s)
    monkeypatch.setattr(gate_office.subprocess, "run", fake_run)
    b = tmp_path / "b"
    b.mkdir()
    (b / "clothes.md").write_text("brief")
    bad = {"front": {"ok": False, "issues": [{"what": "no stripe", "where": "leg", "severity": "learned"}]}}
    good = {"front": {"ok": True, "issues": []}}
    for s, a in ((1, bad), (2, good)):
        (b / f"clothes.s{s}.answer.json").write_text(json.dumps(a))
    missing, held = gate_office.tally("x:work", tmp_path, b)
    assert missing == ["clothes s3"] and held == {}
    (b / "clothes.s3.answer.json").write_text(json.dumps(bad))
    missing, held = gate_office.tally("x:work", tmp_path, b)
    assert missing == [] and set(held) == {"front"} and len(calls) == 3


def test_compare_parts_labels_source_pixels(tmp_path):
    import cv2
    import numpy as np
    from tools import compare_parts
    im = np.zeros((400, 400, 3), np.uint8)
    cv2.imwrite(str(tmp_path / "a.png"), im)
    out = compare_parts.panel(str(tmp_path / "a.png"), (105, 100, 205, 200), 50, height=200)
    assert out.shape[:2] == (200, 200)
    assert out[120:140, 90].any(-1).all() and not out[120:140, 60].any()  # x=150 sits at (150-105)*2 = 90 px
