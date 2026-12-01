import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "tools" / "photo_first"))
from hero_card import best, features


def test_best_take_is_the_right_person_then_fewest_missing_then_closest_face():
    r = {"a": {"rank": 2, "difference": 0.05, "flags": []},
         "b": {"rank": 1, "difference": 0.10, "flags": ["missing: stubble, undercut"]},
         "c": {"rank": 1, "difference": 0.15, "flags": ["missing: stubble"]},
         "d": {"rank": 1, "difference": 0.12, "flags": ["lettering: 1 regions", "missing: stubble"]}}
    assert best(r) == "d"


def test_features_writes_one_check_per_mark_without_calling_ollama(monkeypatch):
    from types import SimpleNamespace
    from tools import feature_check
    monkeypatch.setattr("narrator.designs.load_design", lambda p: SimpleNamespace(identity=["scar", "chrome arm"], wardrobe={}))
    asked = {}
    def ask(path, qs, model):
        asked["qs"] = qs
        return {"scar": {"answer": "Yes", "why": "left eye"}, "chrome arm": {"answer": "no"}}
    monkeypatch.setattr(feature_check, "ask", ask)
    got = features(Path("finished.png"), "rin-kageyama", "work")
    assert asked["qs"] == ["scar", "chrome arm"]
    assert got == {"finished.png": {"checks": [{"mark": "scar", "answer": "yes"}, {"mark": "chrome arm", "answer": "no"}]}}
