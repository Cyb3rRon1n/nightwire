import json

from tests.test_review_producers import char, ctx, png
from tools.review.cast import build_cast, cards_for, panel_summary


def answer(views: dict) -> dict:
    """{view: [(severity, what)]} -> one stored reviewer entry."""
    return {"at": "2026-12-22T10:00:00+00:00",
            "answer": {v: {"ok": not i, "issues": [{"severity": s, "what": w, "where": "head"} for s, w in i]} for v, i in views.items()}}


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def studio(c) -> dict:
    build_cast(c)
    return {x["slug"]: x for x in json.loads((c["site"] / "studio.json").read_text())["characters"]}


def test_cards_match_by_a_name_token_no_other_character_shares():
    slugs = ["hoshikawa-rei", "hoshikawa-tadamori", "captain-ide", "rin-kageyama"]
    cards = ["rin-sheet-angles", "tadamori-sheet-4", "ide-sheet-pier", "hoshikawa-sheet", "hoshikawa-rei-sheet", "cal-rin-pier-5"]
    assert cards_for("rin-kageyama", slugs, cards) == ["rin-sheet-angles"]  # cal-* are calibration runs, not her cards
    assert cards_for("hoshikawa-tadamori", slugs, cards) == ["tadamori-sheet-4"]
    assert cards_for("captain-ide", slugs, cards) == ["ide-sheet-pier"]
    assert cards_for("hoshikawa-tadamori", slugs, ["hoshikawa-tadamori:signature"]) == ["hoshikawa-tadamori:signature"]  # gate office cards
    assert cards_for("hoshikawa-rei", slugs, cards) == ["hoshikawa-rei-sheet"]  # the shared surname alone picks nobody


def test_panel_summary_takes_the_latest_fresh_card_and_top_holding_reasons(tmp_path):
    pd = tmp_path / "review" / "panel"
    old = answer({"front": []}) | {"at": "2026-12-01T00:00:00+00:00"}
    put(pd / "rin-sheet-1.json", {"model": old})
    assert panel_summary(tmp_path, ["rin-sheet-1"]) is None  # from before the fresh start
    put(pd / "rin-sheet-2.json", {
        "model": answer({"front": [("identity", "wrong face"), ("cosmetic", "tiny stitch")], "side": [], "back": []}),
        "hair": answer({"front": [("learned", "[streak] missing")], "side": [("learned", "[streak] different (red)")]}),
        "clothes": answer({"side": [("learned", "extra strap"), ("learned", "odd cuff")]}),
        "nuc-model": answer({"back": [("identity", "nuc says no")]})})
    p = panel_summary(tmp_path, ["rin-sheet-1", "rin-sheet-2"])
    assert p == {"card": "rin-sheet-2", "passed": 1, "held": 2, "reasons": ["wrong face", "streak: missing", "extra strap"]}


def test_each_step_note_and_json(tmp_path):
    names = ["aa-one", "bb-two", "cc-three", "dd-four", "ee-five", "ff-none"]
    designs = {s: char(s) for s in names}
    designs["aa-one"].name = "Aa <One>"
    designs["bar"] = char("bar")
    designs["bar"].kind = "location"
    c = ctx(tmp_path, designs)
    dd = c["design_dir"]
    for s in [*names[:5], "bar"]:
        png(dd / s / "main-reference.png", (900, 1200))
    for s in names[1:5]:
        put(dd / s / "inventory" / "signature.json", {"rows": []})
    for s in ("cc", "dd", "ee"):
        put(dd / "review" / "panel" / f"{s}-sheet-1.json", {"model": answer({"front": []})})
    for s in ("dd-four", "ee-five"):
        put(dd / s / "fresh.json", {"at": "2026-12-23T00:00:00", "panel": []})
    put(c["site"] / "items.json", {"items": [{"kind": "character", "project": "ee-five", "id": "character--ee-five--a--b"},
                                            {"kind": "sheet-set", "project": "dd-four", "id": "x"}]})
    put(dd / "aa-one" / "fresh-note.txt", "Parked: <restart>\nsecond line\n")
    got = studio(c)
    assert list(got) == names[:5]  # no main picture, or a place: not shown
    assert [got[s]["step"] for s in got] == [0, 1, 2, 3, 4]
    one = got["aa-one"]
    assert one["note"] == "Parked: <restart>" and one["panel"] is None and len(one["steps"]) == 5
    assert one["image"] == "media/cast/aa-one/main-thumb.jpg" and (c["site"] / one["image"]).exists()
    assert got["cc-three"]["panel"] == {"card": "cc-sheet-1", "passed": 1, "held": 0, "reasons": []}
    html = (c["site"] / "cast" / "index.html").read_text()
    assert "Cast — fresh start" in html and "Aa &lt;One&gt;" in html and "Parked: &lt;restart&gt;" in html
    assert "/review/media/cast/aa-one/main-thumb.jpg" in html and "1 view passed · 0 held" in html
    assert "ff-none" not in html and "Proposals" not in html
    assert 'mountTopBar("cast", {fixed: true})' in html and '<article id="aa-one">' in html  # /review/cast/#slug


def test_a_card_already_answered_since_the_fresh_start_still_counts(tmp_path):
    c = ctx(tmp_path, {"aa-one": char("aa-one")})
    dd = c["design_dir"]
    png(dd / "aa-one" / "main-reference.png")
    put(dd / "aa-one" / "inventory" / "signature.json", {"rows": []})
    put(dd / "review" / "panel" / "aa-sheet-1.json", {"model": answer({"front": []})})
    put(dd / "aa-one" / "fresh.json", {"at": "2026-12-23T00:00:00", "panel": []})
    c["images"] = {"character--aa-one--a--b": {"verdict": "keep", "at": "2026-12-23T01:00:00"},
                   "character--aa-one--c--d": {"verdict": "keep", "at": "2026-12-02T01:00:00"}}
    assert studio(c)["aa-one"]["step"] == 4
    del c["images"]["character--aa-one--a--b"]
    assert studio(c)["aa-one"]["step"] == 3


def test_a_step_counts_only_after_every_earlier_step(tmp_path):
    from tools.review.cast import _character
    d = tmp_path / "dd"; (d / "aa-one").mkdir(parents=True)
    from PIL import Image
    Image.new("RGB", (8, 8)).save(d / "aa-one" / "main-reference.png")
    (d / "review" / "panel").mkdir(parents=True)
    (d / "review" / "panel" / "aa-one-sheet.json").write_text('{"model": {"at": "2026-12-23T00:00:00", "answer": {"front": {"ok": true, "issues": []}}}}')
    site = tmp_path / "site"; site.mkdir()
    c = _character("aa-one", "Aa One", ["aa-one"], ["aa-one-sheet"], set(), {"design_dir": d, "site": site, "images": {}})
    assert c["done"] == [True, False, False, False, False] and c["step"] == 0
