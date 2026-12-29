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


def _panel(**who):
    return {"jun-sheet": {r: {v: {"ok": ok, "issues": []} for v, ok in views.items()} for r, views in who.items()}}


P_STORE = {"test--jun-sheet--ab12": {"verdict": "redo", "at": "x", "parts": {
    "/review/media/experiments/jun-sheet/front.jpg": {"verdict": "keep"},
    "/review/media/experiments/jun-sheet/signature-side.jpg": {"verdict": "redo"}}},
    "test--none--1": {"verdict": None}}
P_OPS = {"test--jun-sheet-": {"lean": "keep"}}


def test_panel_rows_use_part_verdict_else_card_verdict_and_skip_unanswered():
    panels = _panel(model={"front": True, "signature-side": True, "back": False}) | {"none": {"model": {"front": True}}}
    rows = {(r["view"]): r for r in A.panel_rows(panels, P_STORE, P_OPS)}
    assert set(rows) == {"front", "signature-side", "back"}
    assert rows["front"]["owner_ok"] and not rows["signature-side"]["owner_ok"] and not rows["back"]["owner_ok"]  # back: card verdict redo
    assert rows["signature-side"]["said_ok"] and rows["signature-side"]["lead_ok"] and rows["signature-side"]["card"] == "jun-sheet"


def test_panel_summary_counts_a_catch_when_reviewer_flags_what_the_owner_redid_and_lead_missed():
    s = A.panel_summary(A.panel_rows(_panel(model={"front": True, "signature-side": False}), P_STORE, P_OPS))["model"]
    assert (s["answered"], s["agreed"], s["lead_agreed"], s["caught"]) == (2, 2, 1, 1)
    assert s["verdict"] == "too few"


def _rows(n, agree, lead_agree, caught=0):
    return [{"reviewer": "r", "said_ok": i < agree, "owner_ok": True, "lead_ok": i < lead_agree} for i in range(n)]


def test_panel_summary_drops_after_20_when_no_better_than_lead_and_nothing_caught():
    assert A.panel_summary(_rows(20, 10, 15))["r"]["verdict"] == "drop"
    assert A.panel_summary(_rows(19, 10, 15))["r"]["verdict"] == "too few"
    assert A.panel_summary(_rows(20, 16, 15))["r"]["verdict"] == "keep"
    assert "too few" in A.panel_report(A.panel_summary(_rows(3, 1, 1)))


def test_panel_rows_count_only_the_newest_take_of_a_folder():
    store = {"test--jun-sheet--old": {"verdict": "redo", "at": "2026-12-01"}, "test--jun-sheet--new": {"verdict": "keep", "at": "2026-12-05"}}
    rows = A.panel_rows(_panel(model={"front": True}), store, P_OPS)
    assert len(rows) == 1 and rows[0]["owner_ok"]


def test_panel_rows_never_count_a_boxed_view_as_kept():
    store = {"test--jun-sheet--a": {"verdict": "keep", "at": "x", "parts": {
        "/review/media/experiments/jun-sheet/front.jpg": {"verdict": "keep", "marks": [{"box": [0, 0, 1, 1]}]}}}}
    rows = A.panel_rows(_panel(model={"front": True, "back": True}), store, P_OPS)
    assert {r["view"]: r["owner_ok"] for r in rows} == {"front": False, "back": True}


def test_panel_rows_key_parts_by_stem_so_two_outfits_stay_apart():  # I2
    store = {"test--jun-sheet--a": {"verdict": "fix", "at": "2026-12-05", "parts": {
        "/review/media/experiments/jun-sheet/signature-front.jpg": {"verdict": "keep"},
        "/review/media/experiments/jun-sheet/offduty-front.jpg": {"verdict": "redo"}}}}
    rows = A.panel_rows(_panel(model={"signature-front": True, "offduty-front": True}), store, P_OPS)
    assert {r["view"]: r["owner_ok"] for r in rows} == {"signature-front": True, "offduty-front": False}


def test_panel_rows_count_an_answer_only_when_the_owner_answered_after_the_reviewer_judged():  # I9
    store = {"test--jun-sheet--a": {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    stamped = lambda at: {"jun-sheet": {"model": {"at": at, "answer": {"front": {"ok": True, "issues": []}}}}}
    assert len(A.panel_rows(stamped("2026-12-05T09:00:00+00:00"), store, P_OPS)) == 1
    assert A.panel_rows(stamped("2026-12-05T11:00:00+00:00"), store, P_OPS) == []  # judged a newer take, not answered yet
    assert len(A.panel_rows(_panel(model={"front": True}), store, P_OPS)) == 1  # old flat shape: no time, still counts
