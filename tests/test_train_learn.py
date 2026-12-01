import json

from narrator.designs import Design, load_design, save_design
from tools.review.producers import train_findings
from tools.train.learn import learn, open_fixes


def _setup(tmp_path):
    dd, designs = tmp_path / "dd", tmp_path / "designs"
    designs.mkdir()
    save_design(Design(name="Daichi", kind="character", source="npc:Daichi", tags="buzz cut", negative="tattoo"),
                designs / "daichi-tanabe.toml")
    run = dd / "train" / "20261202-pictures"
    run.mkdir(parents=True)
    shot = {"id": "daichi-tanabe/signature/headangle-front", "character": "daichi-tanabe", "state": "signature",
            "kind": "headangle", "label": "Front"}
    outfit = {"kind": "outfit", "unit": shot, "flags": ["brown jacket (0.68), sheet has black jacket"],
              "proposal": ["brown jacket"], "after_flags": [], "fixed": True, "before": "b.png", "after": "a.png"}
    game = {"kind": "game", "unit": {"id": "s0-t2", "persona": "abuser"}, "flags": ["tool error: bad json"],
            "area": "money and items", "actions": ["I haggle.", "I steal it."]}
    hands = {"kind": "hands", "unit": shot, "flags": ["hands: 5 for 1 heads"], "before": "c.png"}
    (run / "log.jsonl").write_text("\n".join(json.dumps({"id": str(n), "finding": f}) for n, f in enumerate([outfit, game, hands])))
    ids = {f["kind"]: fid for fid, f, _ in train_findings(dd)}
    return dd, designs, ids


def test_kept_and_rejected_cards_become_design_fixes_code_queue_regressions_and_suppressions(tmp_path):
    dd, designs, ids = _setup(tmp_path)
    verdicts = {ids["outfit"]: {"verdict": "keep"}, ids["game"]: {"verdict": "keep", "note": "money check"},
                ids["hands"]: {"verdict": "reject"}}
    r = learn(dd, designs, verdicts)
    assert r == {"designs": ["daichi-tanabe: brown jacket"], "needs_code": 1, "suppressed": 1, "regressions": 2}
    assert load_design(designs / "daichi-tanabe.toml").negative == "brown jacket, tattoo"
    queue = [json.loads(x) for x in (dd / "train" / "needs-code.jsonl").read_text().splitlines()]
    assert queue[0]["actions"] == ["I haggle.", "I steal it."] and queue[0]["note"] == "money check"
    assert open_fixes(dd) == 1
    assert json.loads((dd / "train" / "suppress.json").read_text()) == ["daichi-tanabe/signature/headangle-front|hands: 5 for 1 heads"]
    assert learn(dd, designs, verdicts) == {"designs": [], "needs_code": 0, "suppressed": 0, "regressions": 0}  # idempotent


def test_cards_without_a_verdict_wait(tmp_path):
    dd, designs, ids = _setup(tmp_path)
    assert learn(dd, designs, {})["regressions"] == 0 and open_fixes(dd) == 0


def test_regressions_run_first_and_held_out_shots_are_never_tuned(tmp_path):
    from tools.train.shots import heldout, with_regressions
    units = [{"id": "a"}]
    regs = [{"kind": "shot", "unit": {"id": "daichi/sig/front", "character": "daichi"}, "card": "train--1"},
            {"kind": "replay", "actions": ["I haggle."], "persona": "abuser", "card": "train--2"}]
    pics = with_regressions(units, regs, "shot")
    assert pics[0]["id"] == "regression-daichi/sig/front" and pics[0]["regression"] == "train--1" and pics[1] == {"id": "a"}
    game = with_regressions([], regs, "replay")
    assert game == [{"id": "regression-r0", "kind": "replay", "session": "r0", "persona": "abuser", "actions": ["I haggle."],
                     "regression": "train--2"}]
    marked = sum(heldout(f"x/{n}") for n in range(1000))
    assert 60 < marked < 140  # about a tenth, fixed per shot


def test_a_run_summary_gives_the_pass_rate_and_failed_regressions(tmp_path):
    from tools.train.history import record
    run = tmp_path / "r"
    run.mkdir()
    rows = [{"id": "regression-x", "flags": ["f"], "finding": {"kind": "outfit"}}, {"id": "a", "flags": []},
            {"id": "b", "flags": []}, {"id": "c", "flags": ["g"], "finding": None}]
    (run / "log.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    e = record(tmp_path, run, "pictures", ["qwen3:8b"], "done")
    assert (e["units"], e["clean"], e["pass_rate"], e["findings"], e["regressions_failed"]) == (4, 2, 0.5, 1, 1)
    assert json.loads((tmp_path / "runs.jsonl").read_text())["mode"] == "pictures"


def test_keeping_a_failed_regression_card_does_not_add_it_to_the_suite_again(tmp_path):
    dd, designs = tmp_path / "dd", tmp_path / "designs"
    designs.mkdir()
    save_design(Design(name="D", kind="character", source="npc:D", tags="x"), designs / "d.toml")
    run = dd / "train" / "r"
    run.mkdir(parents=True)
    unit = {"id": "regression-d/s/front", "character": "d", "state": "s", "kind": "headangle", "label": "Front",
            "regression": "train--1"}
    f = {"kind": "outfit", "unit": unit, "flags": ["regression: brown jacket (0.7), sheet has black jacket"],
         "proposal": ["brown jacket"], "after_flags": [], "fixed": False, "before": "b.png", "after": "b.png"}
    (run / "log.jsonl").write_text(json.dumps({"id": "x", "finding": f}) + "\n" + json.dumps({"id": "x", "finding": f}))
    (fid, _, _), = train_findings(dd)  # the crash-duplicated log line counts once
    r = learn(dd, designs, {fid: {"verdict": "keep"}})
    assert r["regressions"] == 0 and json.loads((dd / "train" / "regressions.json").read_text()) == []
