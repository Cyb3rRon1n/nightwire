"""Pass a character's fresh set (owner 2026-12-22: "start fresh on the characters"). Writes design-data/<slug>/fresh.json,
which is what lets a character card reach the owner, only when the Cast checker finds no borrowed face and no
reviewer on the named panel cards found an identity or learned problem.
Every reviewer on those cards must have sat three times (the NUC second opinion sits once); --sittings 1 relaxes that for a
working round.
Run: python -m tools.fresh_set <slug> <panel card> [<panel card> ...] [--sittings 1|2|3]"""
import argparse
import json
import sys
import time
from pathlib import Path

from narrator.designs import load_designs
from tools.cast_check import clashes
from tools.review import where
from tools.review.producers import SEVERE, reviewers
from tools.review_panel import sittings as sat

DD = Path("design-data")


def blockers(slug: str, cards: list[str], dd: Path = DD, designs: dict | None = None,
             sittings: int = 1) -> list[str]:
    out = [f"face '{lab}' reads like {o} '{olab}'" for _, lab, o, olab, _ in clashes(designs or load_designs(), [slug])]
    for card in cards:
        folder = dd / "review" / "experiments" / card
        panel = dd / "review" / "panel" / f"{card}.json"
        if not panel.exists():
            out.append(f"{card}: no reviewer panel ran")
        elif sittings > 1:
            short = [f"{who} ({sat(e)} of {sittings})" for who, e in json.loads(panel.read_text()).items()
                     if not who.startswith("nuc-") and sat(e) < sittings]
            if short:
                out.append(f"{card}: needs more sittings: {', '.join(short)}")
        for r in reviewers(folder, []):
            out += [f"{card}: {r['name']}: {i['what']}" for i in r["issues"] if i["severity"] in SEVERE]
    return out


def main(argv: list[str], dd: Path = DD) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.fresh_set")
    ap.add_argument("slug")
    ap.add_argument("cards", nargs="*")
    ap.add_argument("--sittings", type=int, choices=(1, 2, 3), default=3, help="sittings each reviewer needs (the gate: 3, two of three must agree)")
    a = ap.parse_args(argv)
    slug, cards = a.slug, a.cards
    if not cards:
        print("name the panel cards of the fresh set")
        return 2
    if found := blockers(slug, cards, dd, sittings=a.sittings):
        print("\n".join(["not fresh yet:", *found]))
        where.note(slug, "Design", "lead artist", "fixing what the reviewers held", dd)
        return 1
    (dd / slug / "fresh.json").write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "panel": cards}) + "\n")
    where.note(slug, "You", "owner", "card waiting for your decision", dd)
    print(f"{slug}: fresh set passed; its character card can go to the owner")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
