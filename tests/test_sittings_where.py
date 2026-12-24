import json

import pytest

from tests.test_review_cast import answer, put, studio
from tests.test_review_producers import char, ctx, png
from tools import fresh_set, review_panel as rp
from tools.review.__main__ import main as review_main
from tools.review.producers import reviewers


@pytest.fixture(autouse=True)
def _tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "PANEL_DIR", tmp_path / "review" / "panel")
    monkeypatch.setattr(rp, "BRIEFS", tmp_path / "briefs")
    monkeypatch.setenv("NIGHTWIRE_DESIGN_DIR", str(tmp_path))


def said(*severities, what="x"):
    return {"front": {"ok": not set(severities) & set(rp.HOLDING),
                      "issues": [{"what": f"{what} {s}", "where": "head", "severity": s} for s in severities]}}


def sit(card, *answers):
    for n, a in enumerate(answers, 1):
        rp.save(card, "model", a, n)


def test_old_files_read_as_before():
    put(rp.PANEL_DIR / "a.json", {"model": said("learned"), "hair": {"at": "t", "answer": said()}})
    assert rp.card_notes("a") == {"front": ["Model: x learned (head)"]}
    rp.save("a", "model", said(), 2)  # an old flat entry becomes sitting 1
    assert rp.held_views("a") == set()  # 1 of 2 is no majority


@pytest.mark.parametrize("answers, held", [
    ([said("learned"), said("learned"), said()], True),
    ([said("learned"), said(), said()], False),
    ([said("learned"), said("learned")], True),
    ([said("learned"), said()], False),
    ([said(), said(), said("identity")], True),
])
def test_majority_holds(tmp_path, answers, held):
    sit("a", *answers)
    assert bool(rp.held_views("a")) is held
    assert (reviewers(tmp_path / "review" / "experiments" / "a", [])[0]["verdict"] == "problem") is held


def test_identity_alone_does_not_bring_outvoted_issues():
    sit("a", said("learned", what="a"), said(), said("identity", what="b"))
    assert rp.card_notes("a") == {"front": ["Model: a learned (head)", "Model: b identity (head)"]}  # 2 of 3 held
    sit("b", said(), said(), said("identity", "learned"))
    assert rp.card_notes("b") == {"front": ["Model: x identity (head)"]}


def test_sitting_order_and_restart():
    with pytest.raises(ValueError):
        rp.save("a", "model", said(), 2)
    sit("a", said("learned"), said("learned"))
    rp.save("a", "model", said())  # sitting 1 again starts over
    assert rp.sittings(rp._load("a")["model"]) == 1 and not rp.held_views("a")


def test_gate_wants_three_sittings_and_sets_where(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fresh_set, "clashes", lambda *a: [])
    monkeypatch.setattr(fresh_set, "load_designs", dict)
    (tmp_path / "mei").mkdir()
    sit("mei-sheet", said(), said())
    rp.save("mei-sheet", "nuc-model", said())  # the second opinion sits once
    assert fresh_set.main(["mei", "mei-sheet", "--sittings", "3"], tmp_path) == 1
    assert "needs more sittings: model (2 of 3)" in capsys.readouterr().out
    assert json.loads((tmp_path / "mei" / "where.json").read_text())["dept"] == "Design"
    rp.save("mei-sheet", "model", said(), 3)
    assert fresh_set.main(["mei", "mei-sheet", "--sittings", "3"], tmp_path) == 0
    assert json.loads((tmp_path / "mei" / "where.json").read_text())["who"] == "owner"


def test_where_cli_validates(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.review.__main__.design_dir", lambda: tmp_path)
    (tmp_path / "mei").mkdir()
    for bad in (["where", "mei", "Kitchen", "x"], ["where", "nobody", "Design", "x"]):
        with pytest.raises(SystemExit):
            review_main(bad)
    assert not (tmp_path / "nobody").exists()
    assert review_main(["where", "mei", "Drawing", "graphics card"]) == 0
    w = json.loads((tmp_path / "mei" / "where.json").read_text())
    assert (w["dept"], w["who"], w["what"]) == ("Drawing", "graphics card", "") and w["at"]


def test_a_brief_sets_checking_and_a_failed_write_is_ignored(tmp_path, capsys):
    views = tmp_path / "views"
    png(views / "front.png")
    args = ["brief", "model", "captain-ide:work", "--views", str(views)]
    rp.main(args)  # no character folder: the brief still comes out
    assert "reviewer" in capsys.readouterr().out
    (tmp_path / "captain-ide").mkdir()
    rp.main(args)
    w = json.loads((tmp_path / "captain-ide" / "where.json").read_text())
    assert (w["dept"], w["who"]) == ("Checking", "blind reviewers")


def test_studio_json_carries_where(tmp_path):
    c = ctx(tmp_path, {"aa-one": char("aa-one"), "bb-two": char("bb-two")})
    for s in ("aa-one", "bb-two"):
        png(c["design_dir"] / s / "main-reference.png")
    put(c["design_dir"] / "aa-one" / "where.json", {"dept": "Checking", "who": "blind reviewers", "what": "reviewing the sheet", "at": "t"})
    got = studio(c)
    assert got["aa-one"]["where"]["dept"] == "Checking" and got["bb-two"]["where"] is None
    assert "Now: Checking — blind reviewers, reviewing the sheet" in (c["site"] / "cast" / "index.html").read_text()
