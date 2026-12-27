"""Producer: how the studio is doing, in one place (owner 2026-12-25: "should there be a department and staff for
overseeing the studio when i ask things like how is the studio doing?"). Reads only what the studio already writes:
where.json, fresh.json, the reviewer panels and their history (design-data/review/panel/history/, kept by
review_panel.save), and design-data/review/decisions.json, the questions waiting on the owner.

    python -m tools.studio_status              the report
    python -m tools.studio_status ask TEXT     add a question waiting on the owner
    python -m tools.studio_status settle N     the owner answered question N
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from tools.review import where
from tools.review.cast import cards_for, panel_summary
from tools.review_panel import HOLDING, PLAIN

STUCK = 5  # review rounds in 7 days without passing the gate


def _dd() -> Path:
    return where.design_dir()


def decisions(dd: Path) -> list[dict]:
    p = dd / "review" / "decisions.json"
    return json.loads(p.read_text()) if p.exists() else []


def _write(dd: Path, rows: list[dict]) -> None:
    (dd / "review").mkdir(parents=True, exist_ok=True)
    (dd / "review" / "decisions.json").write_text(json.dumps(rows, indent=1) + "\n")


def ask(dd: Path, text: str) -> int:
    rows = decisions(dd)
    rows.append({"asked": dt.date.today().isoformat(), "what": text, "settled": ""})
    _write(dd, rows)
    return len(rows)


def settle(dd: Path, n: int) -> None:
    rows = decisions(dd)
    rows[n - 1]["settled"] = dt.date.today().isoformat()
    _write(dd, rows)


def _sittings(dd: Path, card: str) -> list[tuple[str, dict]]:
    """(reviewer, entry) for every sitting ever saved on the card: the current round and the history."""
    panel = dd / "review" / "panel"
    out = []
    for who, e in json.loads((panel / f"{card}.json").read_text()).items():
        if isinstance(e.get("answer"), dict):
            out += [(who, e), *((who, m) for m in (e.get("more") or {}).values())]
    h = panel / "history" / f"{card}.jsonl"
    for line in h.read_text().splitlines() if h.exists() else []:
        e = json.loads(line)
        out += [(e["reviewer"], e), *((e["reviewer"], m) for m in (e.get("more") or {}).values())]
    return out


def flips(dd: Path, cards: list[str]) -> dict[str, list[int]]:
    """{reviewer: [pictures judged more than once, of those the ones given both a pass and a hold]}, counting only
    sittings that recorded picture hashes, so the same picture is known to be unchanged."""
    seen: dict[tuple, list] = {}
    for card in cards:
        for who, e in _sittings(dd, card):
            for view, a in e["answer"].items():
                if h := (e.get("hashes") or {}).get(view):
                    s = seen.setdefault((who, view, h), [])
                    s.append(any(i["severity"] in HOLDING for i in a["issues"]))
    out: dict[str, list[int]] = {}
    for (who, _, _), verdicts in seen.items():
        if len(verdicts) > 1:
            r = out.setdefault(who, [0, 0])
            r[0] += 1
            r[1] += len(set(verdicts)) == 2
    return out


def rounds(dd: Path, card: str, since: str) -> int:
    """Review rounds on a card started on or after `since`: the most sitting-1 saves any one reviewer has."""
    panel = dd / "review" / "panel"
    firsts = [(who, e) for who, e in json.loads((panel / f"{card}.json").read_text()).items()]
    h = panel / "history" / f"{card}.jsonl"
    firsts += [(e["reviewer"], e) for e in map(json.loads, h.read_text().splitlines() if h.exists() else [])]
    per: dict[str, int] = {}
    for who, e in firsts:
        if e.get("at", "") >= since:
            per[who] = per.get(who, 0) + 1
    return max(per.values(), default=0)


def stage(folder: Path, panel: dict | None, w: dict | None = None) -> str:
    if (folder / "fresh.json").exists():
        return "passed the gate" + ("; more work in progress" if w and w["dept"] != "You" else "")
    if panel:
        return "sheet with reviewers"
    return "detail list" if any(folder.glob("inventory/*.json")) else "main picture"


def _age(at: str) -> str:
    try:
        d = dt.datetime.now().astimezone() - dt.datetime.fromisoformat(at)
    except ValueError:
        return ""
    return f"{d.days} d" if d.days else f"{d.seconds // 3600} h"


def status(dd: Path) -> dict:
    """Everything the report says, as data (also written to the review site as status.json for the Studio home)."""
    slugs = sorted(f.parent.name for f in dd.glob("*/main-reference.png"))
    panel_dir = dd / "review" / "panel"
    cards = sorted(f.stem for f in panel_dir.glob("*.json")) if panel_dir.exists() else []
    week = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    chars, idle = [], []
    for slug in slugs:
        folder = dd / slug
        mine = cards_for(slug, slugs, cards) + [c for c in cards if c.startswith(slug + ":")]  # WHO:OUTFIT cards
        p, w = panel_summary(dd, mine), where.read(folder)
        if not (p or w):
            idle.append(slug)
            continue
        n = max((rounds(dd, c, week) for c in mine), default=0)
        chars.append({"slug": slug, "stage": stage(folder, p, w), "where": w, "for": _age(w["at"]) if w else "",
                      "panel": p, "stuck": n if n >= STUCK and not (folder / "fresh.json").exists() else 0})
    flip = {PLAIN.get(k, k): v for k, v in flips(dd, cards).items() if v[0]}
    questions = [{"n": n, "what": r["what"], "asked": r["asked"]} for n, r in enumerate(decisions(dd), 1) if not r["settled"]]
    return {"characters": chars, "idle": idle, "flips": flip, "questions": questions}


def report(dd: Path) -> str:
    s = status(dd)
    lines = ["STUDIO STATUS", ""]
    for c in s["characters"]:
        lines.append(f"{c['slug']}: {c['stage']}")
        if w := c["where"]:
            lines.append(f"  now: {w['dept']} - {', '.join(x for x in (w['who'], w['what']) if x)} ({c['for']})")
        if p := c["panel"]:
            lines.append(f"  last panel {p['card']}: {p['passed']} passed, {p['held']} held")
            lines += [f"    - {r}" for r in p["reasons"]]
        if c["stuck"]:
            lines.append(f"  STUCK? {c['stuck']} review rounds in 7 days without passing")
    if s["idle"]:
        lines += ["", f"not started: {len(s['idle'])} ({', '.join(s['idle'])})"]
    if s["flips"]:
        lines += ["", "reviewer consistency (same picture judged again, verdict changed):"]
        lines += [f"  {who}: {b} of {a} pictures" for who, (a, b) in sorted(s["flips"].items())]
    lines += ["", f"waiting on you: {len(s['questions'])}"] + [f"  {q['n']}. {q['what']} (asked {q['asked']})" for q in s["questions"]]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.studio_status")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("ask").add_argument("text")
    sub.add_parser("settle").add_argument("n", type=int)
    a = ap.parse_args(argv)
    dd = _dd()
    if a.cmd == "ask":
        print(f"question {ask(dd, a.text)} added")
    elif a.cmd == "settle":
        settle(dd, a.n)
        print(f"question {a.n} settled")
    else:
        print(report(dd))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
