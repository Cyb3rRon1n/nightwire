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
        parse_answer('{"back": {"ok": true, "issues": []}}', ["front"])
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
