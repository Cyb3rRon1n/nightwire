"""Turn the owner's verdicts on Train cards into lasting gains (spec 2026-12-01-train-practice-runs, "Getting better").

    python -m tools.train.learn          # after reviewing Train cards; review the diff, commit, push, and pull on gpu-box

- kept outfit finding: its negative words go into the character's design, and the shot becomes a regression check
- kept game finding: it goes to design-data/train/needs-code.jsonl for a Claude session (skill train-fixes), and its
  moves become a replay regression
- rejected finding: its signature goes to suppress.json, so runs stop carding the same false alarm
Idempotent: a finding already handled is skipped.
"""
import argparse
import json
from pathlib import Path

from narrator.designs import load_design, save_design
from tools.review.producers import train_findings, train_signature


def _load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def learn(design_dir: Path, designs_dir: Path, verdicts: dict[str, dict]) -> dict:
    root = design_dir / "train"
    done = set(_load(root / "learned.json", []))
    suppress = set(_load(root / "suppress.json", []))
    regressions = _load(root / "regressions.json", [])
    report = {"designs": [], "needs_code": 0, "suppressed": 0, "regressions": 0}
    for fid, f, run in train_findings(design_dir):
        verdict = (verdicts.get(fid) or {}).get("verdict")
        if fid in done or verdict not in ("keep", "reject"):
            continue
        done.add(fid)
        if verdict == "reject":
            suppress.add(train_signature(f))
            report["suppressed"] += 1
            continue
        if f["kind"] == "outfit":
            path = designs_dir / f"{f['unit']['character']}.toml"
            d = load_design(path)
            new = [w for w in f["proposal"] if w not in d.negative]
            if new:
                d.negative = ", ".join([*new, d.negative] if d.negative else new)
                save_design(d, path)
                report["designs"].append(f"{f['unit']['character']}: {', '.join(new)}")
            if not f["unit"].get("regression"):  # a failed regression is already in the suite
                regressions.append({"kind": "shot", "unit": f["unit"], "card": fid})
        elif f["kind"] in ("game", "contradiction"):
            with (root / "needs-code.jsonl").open("a") as q:
                q.write(json.dumps({"card": fid, "run": run.name, "kind": f["kind"], "area": f.get("area"),
                                    "problem": f["flags"], "actions": f.get("actions", []), "status": "open",
                                    "note": (verdicts.get(fid) or {}).get("note", "")}) + "\n")
            report["needs_code"] += 1
            if not f["unit"].get("regression"):
                regressions.append({"kind": "replay", "actions": f.get("actions", []), "persona": f["unit"].get("persona"),
                                    "card": fid})
        if not f["unit"].get("regression"):
            report["regressions"] += 1
    root.mkdir(parents=True, exist_ok=True)
    (root / "learned.json").write_text(json.dumps(sorted(done), indent=1))
    (root / "suppress.json").write_text(json.dumps(sorted(suppress), indent=1))
    (root / "regressions.json").write_text(json.dumps(regressions, indent=1))
    return report


def open_fixes(design_dir: Path) -> int:
    q = design_dir / "train" / "needs-code.jsonl"
    return sum(json.loads(x).get("status") == "open" for x in q.read_text().splitlines()) if q.exists() else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design-dir", type=Path, default=Path("design-data"))
    ap.add_argument("--designs-dir", type=Path, default=Path("narrator/worlds/designs"))
    ap.add_argument("--count", action="store_true", help="only print how many Train fixes wait for code (the hook)")
    a = ap.parse_args(argv)
    if a.count:
        if n := open_fixes(a.design_dir):
            print(f"{n} Train fix{'es' if n != 1 else ''} waiting: say \"look at the Train fixes\" (skill train-fixes)")
        return 0
    from tools.shorts.__main__ import _images_or_warn
    print(json.dumps(learn(a.design_dir, a.designs_dir, _images_or_warn()), indent=1))
    from tools.train import sync
    sync.push(a.design_dir)  # the runner on gpu-box reads the new regressions and suppressions
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
