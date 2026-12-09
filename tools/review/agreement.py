"""How often my lean on a card matched the owner's answer (owner 2026-12-09 approved "a score of how often my opinion
matches yours" plus a weekly look at the misses). The Review page shows the same count live; this is the review list.

python -m tools.review agreement [--recent N]"""

from tools.review.registry import opinion_key

ANSWER = {"keep": "keep", "original": "keep", "fix": "fix", "redo": "redo", "reject": "reject"}


def _choice(rec: dict, picked: str) -> str:
    """On a card where I picked one picture, "keep" means keep that one: agreed when it was kept. Keeping both says nothing
    about which (the store has no separate choice), so my pick stands; keeping only the other one is a miss."""
    kept = {u for u, q in (rec.get("parts") or {}).items() if isinstance(q, dict) and ANSWER.get(q.get("verdict")) == "keep"}
    return "keep" if picked in kept else ANSWER[rec["verdict"]] if ANSWER[rec["verdict"]] != "keep" else "fix"


def pairs(opinions: dict, store: dict, picks: dict | None = None) -> list[dict]:
    """One row per answered card that has my keep/fix/redo/reject lean, oldest first. `picks` {card id: picture url} marks
    choice cards (nightwire-aa 2026-12-09: the card summary says "fix" when one of two is kept, which is my pick working)."""
    picks = picks or {}
    out = []
    for cid, rec in store.items():
        key = opinion_key(cid, opinions)
        if not key or not isinstance(rec, dict) or rec.get("verdict") not in ANSWER:
            continue
        lean = opinions[key].get("lean")
        if lean in ANSWER:
            verdict = _choice(rec, picks[cid]) if lean == "keep" and cid in picks else ANSWER[rec["verdict"]]
            out.append({"id": cid, "at": rec.get("at", ""), "lean": lean, "verdict": verdict,
                        "note": " · ".join(n for n in [rec.get("note") or ""] + [(q.get("note") or "") for q in (rec.get("parts") or {}).values()
                                                                               if isinstance(q, dict)] if n)})
    return sorted(out, key=lambda p: p["at"])


def summary(rows: list[dict], recent: int = 20) -> dict:
    last = rows[-recent:]
    return {"answered": len(rows), "agreed": sum(p["lean"] == p["verdict"] for p in rows),
            "always_keep": sum(p["verdict"] == "keep" for p in rows),
            "recent": len(last), "recent_agreed": sum(p["lean"] == p["verdict"] for p in last),
            "misses": [p for p in reversed(rows) if p["lean"] != p["verdict"]]}


def report(s: dict, show: int = 15) -> str:
    lines = [f"Matched your answer on {s['recent_agreed']} of the last {s['recent']} cards; "
             f"{s['agreed']} of {s['answered']} overall (saying Keep every time would match {s['always_keep']}).",
             "", "Misses, newest first (turn each pattern into a rule, check it against past cards):"]
    lines += [f"  {m['at'][:10]}  me {m['lean']:<6} you {m['verdict']:<6} {m['id'][:60]}" + (f"  \"{m['note'][:80]}\"" if m["note"] else "")
              for m in s["misses"][:show]]
    return "\n".join(lines)
