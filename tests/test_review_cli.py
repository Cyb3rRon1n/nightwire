import json

from tools.review.__main__ import main


def _png() -> bytes:
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (8, 8)).save(b, "PNG")
    return b.getvalue()


def test_build_writes_page_and_items(tmp_path, monkeypatch):
    dd = tmp_path / "dd"
    (dd / "shorts" / "_site").mkdir(parents=True)
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(dd))
    monkeypatch.setenv("NIGHTWIRE_SESSIONS_DIR", str(tmp_path / "no-sessions"))  # never the live server's games
    monkeypatch.setenv("NIGHTWIRE_SHORTS_DIR", str(tmp_path / "no-shorts"))
    monkeypatch.setenv("NIGHTWIRE_PLATES_DIR", str(tmp_path / "no-plates"))
    monkeypatch.setattr("tools.review.__main__.load_designs", lambda: {})
    assert main(["build"]) == 0
    site = dd / "review" / "_site"
    assert "items.json" in (site / "index.html").read_text()
    assert json.loads((site / "items.json").read_text())["items"] == []
    assert "<h1>Cast</h1>" in (site / "cast" / "index.html").read_text()


def test_build_defaults_to_newest_lab_archive(tmp_path, monkeypatch):
    dd = tmp_path / "dd"
    (dd / "shorts" / "_site").mkdir(parents=True)
    for name, ids in (("2026-01-01", ["old-x"]), ("2026-11-01", ["new-y"])):
        (dd / "lab-archive" / name / "world-page").mkdir(parents=True)
        (dd / "lab-archive" / name / "world-page" / "ids.json").write_text(json.dumps(ids))
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(dd))
    monkeypatch.setenv("NIGHTWIRE_SESSIONS_DIR", str(tmp_path / "no-sessions"))  # never the live server's games
    monkeypatch.setenv("NIGHTWIRE_SHORTS_DIR", str(tmp_path / "no-shorts"))
    monkeypatch.setenv("NIGHTWIRE_PLATES_DIR", str(tmp_path / "no-plates"))
    monkeypatch.setattr("tools.review.__main__.load_designs", lambda: {})
    assert main(["build"]) == 0
    assert [i["id"] for i in json.loads((dd / "review" / "_site" / "items.json").read_text())["items"]] == ["new-y"]


def test_agreement_prints_the_score_and_the_misses_with_the_owner_note(tmp_path, monkeypatch, capsys):
    dd = tmp_path / "dd"
    (dd / "review").mkdir(parents=True)
    (dd / "review" / "opinions.json").write_text(json.dumps({"a": {"lean": "keep"}, "b": {"lean": "keep"}}))
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(dd))
    monkeypatch.setenv("NIGHTWIRE_SESSIONS_DIR", str(tmp_path / "no-sessions"))  # never the live server's games
    monkeypatch.setattr("tools.review.__main__._fetch_images", lambda: {
        "a": {"verdict": "keep", "at": "2026-12-01"}, "b": {"verdict": "redo", "at": "2026-12-02", "note": "too stiff"}})
    assert main(["agreement"]) == 0
    out = capsys.readouterr().out
    assert "1 of the last 2 cards" in out and "too stiff" in out


def test_build_publishes_my_lean_for_every_card_including_ones_no_longer_built(tmp_path, monkeypatch):
    dd = tmp_path / "dd"
    (dd / "shorts" / "_site").mkdir(parents=True)
    (dd / "review").mkdir(parents=True)
    (dd / "review" / "opinions.json").write_text(json.dumps({"gone--card": {"lean": "keep", "why": "x"}, "p": {"lean": "pick", "pick": 1}}))
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(dd))
    monkeypatch.setenv("NIGHTWIRE_SESSIONS_DIR", str(tmp_path / "no-sessions"))  # never the live server's games
    monkeypatch.setenv("NIGHTWIRE_SHORTS_DIR", str(tmp_path / "no-shorts"))
    monkeypatch.setenv("NIGHTWIRE_PLATES_DIR", str(tmp_path / "no-plates"))
    monkeypatch.setattr("tools.review.__main__.load_designs", lambda: {})
    site = dd / "review" / "_site"
    site.mkdir(parents=True)
    (site / "leans.json").write_text(json.dumps({"leans": {}, "picks": {"retired-choice--1": "/review/media/a.jpg"}}))
    exp = dd / "review" / "experiments" / "choice"
    exp.mkdir(parents=True)
    for n in ("a.png", "b.png"):
        (exp / n).write_bytes(_png())
    (exp / "manifest.json").write_text(json.dumps({"title": "t", "files": ["a.png", "b.png"], "compare": []}))
    (exp / "pick").write_text("b.png")
    (exp / "layout.json").write_text(json.dumps({"choice": True}))
    best = dd / "review" / "experiments" / "best-take"  # a best take on a keep-them-all card is not a choice
    best.mkdir(parents=True)
    for n in ("a.png", "b.png"):
        (best / n).write_bytes(_png())
    (best / "manifest.json").write_text(json.dumps({"title": "u", "files": ["a.png", "b.png"], "compare": []}))
    (best / "pick").write_text("a.png")
    assert main(["build"]) == 0
    got = json.loads((site / "leans.json").read_text())
    assert got["leans"] == {"gone--card": "keep"}
    [(cid, url)] = [(k, v) for k, v in got["picks"].items() if k.startswith("test--choice--")]
    assert url.endswith("/b.jpg")
    assert not [k for k in got["picks"] if k.startswith("test--best-take--")]
    assert got["picks"]["retired-choice--1"] == "/review/media/a.jpg"  # a pick outlives its card, so a redone card still counts fairly
