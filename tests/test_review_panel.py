from pathlib import Path

import pytest

from tools import review_panel
from tools.review_panel import brief, card_notes, held_views, parse_answer, save


def test_brief_is_blind(tmp_path):
    b = brief("model", "jun-arakawa", "signature", {"front": tmp_path / "front.png"}, {"front": ["full body 0.91"]})
    for leak in ("lean", "I lean", "opinions.json", "pier recipe", "INIT"):
        assert leak not in b
    assert str(tmp_path / "front.png") in b and "full body 0.91" in b


def test_continuity_brief_names_one_sided_details():
    b = brief("continuity", "captain-ide", "work", {"side": Path("/x/side.png")}, {})
    assert "armband" in b and "left" in b


def test_acting_brief_carries_the_characters_own_set():
    assert "a smile that stops at the mouth" in brief("acting", "hachi", "signature", {"Neutral": Path("/x/n.png")}, {})


def test_parse_answer_rejects_bad_json_and_unknown_views():
    with pytest.raises(ValueError, match="JSON"):
        parse_answer("looks fine to me", ["front"])
    with pytest.raises(ValueError, match="back"):
        parse_answer('{"front": {"ok": true, "issues": []}, "back": {"ok": true, "issues": []}}', ["front"])
    with pytest.raises(ValueError, match="severity"):
        parse_answer('{"front": {"ok": false, "issues": [{"what": "x", "where": "y", "severity": "big"}]}}', ["front"])


def test_parse_answer_accepts_fenced_block():
    got = parse_answer('Here:\n```json\n{"front": {"ok": true, "issues": []}}\n```', ["front"])
    assert got == {"front": {"ok": True, "issues": []}}


def test_only_identity_and_learned_become_notes_and_holds(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    save("c1", "model", {"front": {"ok": False, "issues": [{"what": "long bangs", "where": "hair", "severity": "identity"}]},
                         "side": {"ok": False, "issues": [{"what": "earring glow", "where": "ear", "severity": "cosmetic"}]}})
    assert card_notes("c1") == {"front": ["Model: long bangs (hair)"]} and held_views("c1") == {"front"}


def test_parse_answer_requires_every_view():
    with pytest.raises(ValueError, match="missing views: back"):
        parse_answer('{"front": {"ok": true, "issues": []}}', ["front", "back"])
    with pytest.raises(ValueError, match="missing"):
        parse_answer("{}", ["front"])


def _panels(tmp_path):
    for n in ("Neutral", "Polite"):
        (tmp_path / f"{n}.png").write_bytes(b"x")
    return tmp_path


def test_cli_save_needs_views_and_rejects_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _panels(tmp_path)
    ans = tmp_path / "a.json"
    ans.write_text('{"Neutral": {"ok": true, "issues": []}}')
    with pytest.raises(SystemExit, match="Polite"):
        review_panel.main(["save", "c", "acting", str(ans), "--views", str(d)])
    with pytest.raises(SystemExit):
        review_panel.main(["save", "c", "acting", str(ans)])
    assert not (tmp_path / "panel").exists()


def test_notes_reach_expression_panel_files(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path / "panel")
    d = _panels(tmp_path)
    save("c", "acting", {"Neutral": {"ok": True, "issues": []}, "Polite": {"ok": False, "issues": [
        {"what": "grin", "where": "mouth", "severity": "identity"}]}})
    review_panel.main(["notes", "c", "--card", str(d)])
    import json
    assert json.loads((d / "checks.json").read_text()) == {"Polite.png": {"notes": ["Acting: grin (mouth)"]}}


def test_brief_cli_reads_checks_json_and_facts_override(tmp_path, capsys):
    d = _panels(tmp_path)
    (d / "checks.json").write_text('{"x/Neutral.png": {"notes": ["no face"], "numbers": {"full body": 0.91}, "held": false}}')
    review_panel.main(["brief", "acting", "hachi:signature", "--views", str(d)])
    out = capsys.readouterr().out
    assert "full body 0.91" in out and "no face" in out
    f = tmp_path / "f.json"
    f.write_text('{"Polite": ["custom fact"]}')
    review_panel.main(["brief", "acting", "hachi:signature", "--views", str(d), "--facts", str(f)])
    out = capsys.readouterr().out
    assert "custom fact" in out and "full body 0.91" not in out
