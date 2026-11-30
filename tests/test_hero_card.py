import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "tools" / "photo_first"))
from hero_card import best


def test_best_take_is_the_right_person_then_fewest_missing_then_closest_face():
    r = {"a": {"rank": 2, "difference": 0.05, "flags": []},
         "b": {"rank": 1, "difference": 0.10, "flags": ["missing: stubble, undercut"]},
         "c": {"rank": 1, "difference": 0.15, "flags": ["missing: stubble"]},
         "d": {"rank": 1, "difference": 0.12, "flags": ["lettering: 1 regions", "missing: stubble"]}}
    assert best(r) == "d"
