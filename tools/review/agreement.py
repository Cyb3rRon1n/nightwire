"""How often my lean on a card matched the owner's answer (owner 2026-12-09 approved "a score of how often my opinion
matches yours" plus a weekly look at the misses). The Review page shows the same count live; this is the review list.

python -m tools.review agreement [--recent N]"""

from pathlib import Path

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


# --- the review panel's reviewers, scored the same way (spec 2026-12-21-studio-checks, goal 5) ---
def panel_rows(panels: dict, store: dict, opinions: dict) -> list[dict]:
    """One row per (card folder, reviewer, picture stem) the owner answered. `panels` {folder: {reviewer: {"at", "answer":
    {stem: {"ok": bool}}}}} (old files: {reviewer: {stem: ...}}, no time); a store id "test--<folder>--<hash>" belongs to its
    folder. Owner ok = the picture's own Keep/Original, else the card verdict when that picture has none; cards with no
    owner verdict or no lean of mine are left out, and so is an answer judged after the owner's newest answer (a newer take)."""
    from tools.review_panel import entry
    out, newest = [], {}
    for cid, rec in store.items():  # panel answers are per folder: only the newest answered take of a folder counts
        folder = cid.split("--")[1] if cid.count("--") >= 2 else None
        key = opinion_key(cid, opinions)
        if folder not in panels or not key or not isinstance(rec, dict) or rec.get("verdict") not in ANSWER \
                or opinions[key].get("lean") not in ANSWER:
            continue
        if folder not in newest or rec.get("at", "") > newest[folder][1].get("at", ""):
            newest[folder] = (cid, rec, key)
    for folder, (cid, rec, key) in newest.items():
        # a boxed picture (marks) is a fix whatever its verdict says, never a keep
        parts = {Path(u).stem: "fix" if q.get("marks") else q.get("verdict")
                 for u, q in (rec.get("parts") or {}).items() if isinstance(q, dict) and (q.get("marks") or q.get("verdict") in ANSWER)}
        for reviewer, e in panels[folder].items():
            at, answer = entry(e)
            if at and rec.get("at", "") <= at:
                continue
            for view, a in answer.items():
                owner = parts.get(view, rec["verdict"])
                out.append({"card": folder, "reviewer": reviewer, "view": view, "said_ok": bool(a["ok"]),
                            "owner_ok": ANSWER[owner] == "keep", "lead_ok": opinions[key]["lean"] == "keep"})
    return out


def panel_summary(rows: list[dict], need: int = 20) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        s = out.setdefault(r["reviewer"], {"answered": 0, "agreed": 0, "lead_agreed": 0, "caught": 0})
        s["answered"] += 1
        s["agreed"] += r["said_ok"] == r["owner_ok"]
        s["lead_agreed"] += r["lead_ok"] == r["owner_ok"]
        s["caught"] += (not r["owner_ok"]) and r["lead_ok"] and not r["said_ok"]
    for s in out.values():
        s["verdict"] = "too few" if s["answered"] < need else "drop" if s["agreed"] <= s["lead_agreed"] and s["caught"] == 0 else "keep"
    return out


def panel_report(summ: dict[str, dict]) -> str:
    if not summ:
        return "No panel answers scored yet (no reviewed card has both a panel file and your verdict)."
    return "\n".join(f"{r}: agreed with you on {s['agreed']} of {s['answered']} views (lead artist {s['lead_agreed']} of {s['answered']}), "
                     f"caught {s['caught']} misses — {s['verdict']}" for r, s in sorted(summ.items()))
