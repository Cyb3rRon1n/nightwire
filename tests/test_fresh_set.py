import json
from types import SimpleNamespace as N

from tools import fresh_set


def test_fresh_set_needs_a_clean_panel_and_its_own_faces(tmp_path):
    d = {"mei": N(kind="character", expressions=["smile/Stage: half-closed eyes, lips in a knowing curve"]),
         "jun": N(kind="character", expressions=["smile/Charming: lopsided grin, one brow up"])}
    (tmp_path / "review" / "panel").mkdir(parents=True)
    assert fresh_set.blockers("mei", ["mei-sheet"], tmp_path, d) == ["mei-sheet: no reviewer panel ran"]
    bad = {"model": {"answer": {"front": {"ok": False, "issues": [{"what": "hair too short", "severity": "identity"}]}}},
           "style": {"answer": {"front": {"ok": False, "issues": [{"what": "line a bit thin", "severity": "cosmetic"}]}}}}
    (tmp_path / "review" / "panel" / "mei-sheet.json").write_text(json.dumps(bad))
    assert fresh_set.blockers("mei", ["mei-sheet"], tmp_path, d) == ["mei-sheet: Model reviewer: hair too short"]
    bad["model"]["answer"]["front"]["issues"] = []
    (tmp_path / "review" / "panel" / "mei-sheet.json").write_text(json.dumps(bad))
    assert fresh_set.blockers("mei", ["mei-sheet"], tmp_path, d) == []  # a cosmetic note does not hold the set
    d["jun"].expressions = ["smile/Stage: half-closed eyes, lips in a knowing curve"]
    assert fresh_set.blockers("mei", ["mei-sheet"], tmp_path, d)[0].startswith("face 'Stage' reads like jun")
