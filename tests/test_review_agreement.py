from tools.review import agreement as A


OPINIONS = {"card-a": {"lean": "keep"}, "card-b": {"lean": "fix"}, "test--loop-": {"lean": "keep"}, "pick-x": {"lean": "pick", "pick": 2}}
STORE = {
    "card-a": {"verdict": "original", "at": "2026-12-01T00:00:00"},          # original counts as keep: agree
    "card-b": {"verdict": "keep", "at": "2026-12-02T00:00:00"},              # I leaned fix: miss
    "test--loop-x--1": {"verdict": "reject", "at": "2026-12-03T00:00:00", "note": "looks fake"},  # prefix opinion: miss
    "pick-x": {"verdict": "keep", "at": "2026-12-04T00:00:00"},              # a pick lean is not a verdict: left out
    "nobody": {"verdict": "keep", "at": "2026-12-05T00:00:00"},              # no opinion: left out
    "card-c": "junk",
}


def test_pairs_match_my_lean_to_the_owner_answer_by_exact_id_or_prefix_and_skip_the_rest():
    got = [(p["id"], p["lean"], p["verdict"]) for p in A.pairs(OPINIONS, STORE)]
    assert got == [("card-a", "keep", "keep"), ("card-b", "fix", "keep"), ("test--loop-x--1", "keep", "reject")]


def test_summary_counts_agreement_overall_and_recently_against_always_saying_keep():
    s = A.summary(A.pairs(OPINIONS, STORE), recent=2)
    assert (s["answered"], s["agreed"], s["always_keep"]) == (3, 1, 2)
    assert (s["recent"], s["recent_agreed"]) == (2, 0)
    assert [m["id"] for m in s["misses"]] == ["test--loop-x--1", "card-b"]  # newest first
    assert s["misses"][0]["note"] == "looks fake"


def test_a_miss_carries_the_owner_words_on_each_picture_not_just_the_card_summary():
    store = {"card-a": {"verdict": "fix", "at": "1", "note": "1 of 2 pictures need a fix",
                        "parts": {"/x.mp4": {"verdict": "fix", "note": "stands like a mannequin"}, "/y.mp4": {"verdict": "keep"}}}}
    [p] = A.pairs({"card-a": {"lean": "keep"}}, store)
    assert p["note"] == "1 of 2 pictures need a fix · stands like a mannequin"


def test_on_a_choice_card_keeping_the_picture_i_picked_is_agreement_and_keeping_only_the_other_is_not():
    ops = {"choice": {"lean": "keep"}}
    picks = {"choice-1": "/a.jpg", "choice-2": "/a.jpg", "choice-3": "/a.jpg"}
    store = {  # the card summary says "fix" whenever one picture is kept and the other is not
        "choice-1": {"verdict": "fix", "at": "1", "parts": {"/a.jpg": {"verdict": "keep"}, "/b.jpg": {"verdict": "reject"}}},
        "choice-2": {"verdict": "fix", "at": "2", "parts": {"/a.jpg": {"verdict": "reject"}, "/b.jpg": {"verdict": "keep"}}},
        "choice-3": {"verdict": "keep", "at": "3", "parts": {"/a.jpg": {"verdict": "keep"}, "/b.jpg": {"verdict": "keep"}}},
    }
    got = {p["id"]: p["lean"] == p["verdict"] for p in A.pairs(ops, store, picks)}
    assert got == {"choice-1": True, "choice-2": False, "choice-3": True}  # both kept: my pick stands (nothing says which)
