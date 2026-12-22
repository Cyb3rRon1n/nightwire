"""Pass a character's fresh set (owner 2026-12-22: "start fresh on the characters"). Writes design-data/<slug>/fresh.json,
which is what lets a character card reach the owner, only when the Cast checker finds no borrowed face and no
reviewer on the named panel cards found an identity or learned problem.
Run: python -m tools.fresh_set <slug> <panel card> [<panel card> ...]"""
import json
import sys
import time
from pathlib import Path

from narrator.designs import load_designs
from tools.cast_check import clashes
from tools.review.producers import SEVERE, reviewers

DD = Path("design-data")


def blockers(slug: str, cards: list[str], dd: Path = DD, designs: dict | None = None) -> list[str]:
    out = [f"face '{lab}' reads like {o} '{olab}'" for _, lab, o, olab, _ in clashes(designs or load_designs(), [slug])]
    for card in cards:
        folder = dd / "review" / "experiments" / card
        if not (dd / "review" / "panel" / f"{card}.json").exists():
            out.append(f"{card}: no reviewer panel ran")
        for r in reviewers(folder, []):
            out += [f"{card}: {r['name']}: {i['what']}" for i in r["issues"] if i["severity"] in SEVERE]
    return out


def main(argv: list[str], dd: Path = DD) -> int:
    slug, cards = argv[0], argv[1:]
    if not cards:
        print("name the panel cards of the fresh set")
        return 2
    if found := blockers(slug, cards, dd):
        print("\n".join(["not fresh yet:", *found]))
        return 1
    (dd / slug / "fresh.json").write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "panel": cards}) + "\n")
    print(f"{slug}: fresh set passed; its character card can go to the owner")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
