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


def test_unchanged_views_are_frozen_and_merged_back(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    v = tmp_path / "views"
    v.mkdir()
    (v / "front.png").write_bytes(b"front-1")
    (v / "side.png").write_bytes(b"side-1")
    files = review_panel._view_files(v)
    hashes = {k: gate_office._sha(f) for k, f in files.items()}
    ok = {"ok": True, "issues": []}
    held = {"ok": False, "issues": [{"what": "x", "where": "y", "severity": "learned"}]}
    for s, front in ((1, held), (2, held), (3, ok)):
        review_panel.save("x:work", "clothes", {"front": front, "side": ok}, s, hashes)
    (v / "side.png").write_bytes(b"side-2")  # only the side changed
    f = gate_office.frozen("x:work", "clothes", review_panel._view_files(v))
    assert list(f) == ["front"] and f["front"] == [held, held, ok]
    assert gate_office.frozen("x:work", "style", files) == {}  # style always sees the whole set

    def fake_run(cmd, **kw):
        review_panel.save(cmd[4], cmd[5], json.loads(open(cmd[6]).read()), int(cmd[-1]))
    monkeypatch.setattr(gate_office.subprocess, "run", fake_run)
    b = tmp_path / "b"
    b.mkdir()
    (b / "clothes.md").write_text("brief")
    (b / "frozen.json").write_text(json.dumps({"clothes": f}))
    for s in (1, 2, 3):
        (b / f"clothes.s{s}.answer.json").write_text(json.dumps({"side": ok}))
    missing, notes = gate_office.tally("x:work", v, b)
    assert missing == [] and set(notes) == {"front"}  # the frozen 2-of-3 hold on front still stands
