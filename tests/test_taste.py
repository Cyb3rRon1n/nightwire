from tools.taste import checklist, summary


def test_summary_splits_likes_and_carries_notes():
    taste = {"a": {"like": True, "at": "1"}, "b": {"like": False, "at": "2"}, "c": {"like": True, "at": "3"}}
    text = summary(taste, {"b": {"note": "too flat"}})
    assert text == "Liked (2):\n  c\n  a\nDisliked (1):\n  b: too flat"


def test_keep_counts_as_like_and_reject_as_dislike_unless_a_thumb_says_otherwise():
    images = {"k": {"verdict": "keep", "at": "1"}, "r": {"verdict": "reject", "at": "2"},
              "f": {"verdict": "fix", "at": "3", "note": "legs"}, "t": {"verdict": "keep", "at": "4"}}
    text = summary({"t": {"like": False, "at": "5"}}, images)
    assert text == "Liked (1):\n  k\nDisliked (2):\n  t\n  r"


def test_checklist_counts_fix_and_reject_notes_per_rule_newest_first():
    images = {"a": {"verdict": "fix", "at": "1", "note": "try a different cmaera shot"},
              "b": {"verdict": "reject", "at": "2", "note": "More dramatic CAMERA shot"},
              "c": {"verdict": "keep", "at": "3", "note": "great camera"},             # a keep is not a complaint
              "d": {"verdict": "fix", "at": "4", "note": "still feels like she was pasted on"},
              "e": {"verdict": "fix", "at": "5", "note": "a clean join"},              # not "lean"
              "sheet--x": {"verdict": "fix", "at": "6", "note": "the camera"}}           # a sheet, not a shot
    lines = checklist(images).splitlines()
    assert lines[1].startswith("  [2] A dramatic camera") and lines[2].strip() == "newest: b: More dramatic CAMERA shot"
    assert lines[3].startswith("  [1] Blend the character") and "[0] The whole head" in lines[-1]
