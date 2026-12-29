"""Cast checker (owner 2026-12-22: "no uniqueness to each character for expressions"). Compares every character's
written expressions with the rest of the cast and names the ones another character could wear word for word.
Run: python -m tools.cast_check [slug ...]   (exit 1 when something is too close)"""
import sys
from difflib import SequenceMatcher

from narrator.designs import load_designs, parse_expression

TOO_CLOSE = 0.72  # word-level likeness; above it the two faces would be drawn the same


def _words(text: str) -> list[str]:
    return [w.strip(".,;:()").lower() for w in text.split() if len(w) > 2]


def clashes(designs: dict, only: list[str] | None = None) -> list[tuple[str, str, str, str, float]]:
    """(slug, label, other slug, other label, likeness) for each expression too close to another character's."""
    cast = {s: [(lab, _words(w)) for _, lab, w in map(parse_expression, d.expressions)]
            for s, d in designs.items() if d.kind == "character" and d.expressions}
    out = []
    for s in only or sorted(cast):
        for lab, w in cast.get(s, []):
            for o, theirs in cast.items():
                if o == s:
                    continue
                for olab, ow in theirs:
                    if (r := SequenceMatcher(None, w, ow).ratio()) >= TOO_CLOSE:
                        out.append((s, lab, o, olab, round(r, 2)))
    return out


# An expression sheet keeps one head angle, so the faces compare (Ide 2026-12-26: "chin raised high" took four gate
# rounds: small tilts read as level, big ones broke the style). The face carries the acting; head moves belong in scenes.
# A small turn toward a glance is fine (Hachi 2026-12-28: her irises fill the eye, so four rounds of eyes-only glances never read).
POSE = ("tipped back", "tips back", "chin raised", "chin high", "chin up", "head turned", "turns away", "bow", "bows",
        "down his nose", "down her nose", "head thrown", "looks away", "looking away", "head down", "chin down")


def posed(designs: dict, only: list[str] | None = None) -> list[tuple[str, str, str]]:
    """(slug, label, pose words) for each expression that asks for a big head move."""
    out = []
    for s, d in sorted(designs.items()):
        if d.kind != "character" or not d.expressions or (only and s not in only):
            continue
        for _, lab, w in map(parse_expression, d.expressions):
            text = " " + " ".join(_words(w)) + " "
            if hits := [p for p in POSE if f" {p} " in text]:
                out.append((s, lab, ", ".join(hits)))
    return out


def main(argv: list[str]) -> int:
    designs = load_designs()
    found = clashes(designs, argv or None)
    for s, lab, o, olab, r in found:
        print(f"{s} '{lab}' reads like {o} '{olab}' ({r})")
    print(f"{len(found)} too close" if found else "every expression is the character's own")
    moves = posed(designs, argv or None)
    for s, lab, w in moves:
        print(f"{s} '{lab}' moves the head ({w}): keep the head as in Neutral, act with eyes, brows, mouth and jaw")
    return 1 if found or moves else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
