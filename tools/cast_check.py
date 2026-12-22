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


def main(argv: list[str]) -> int:
    found = clashes(load_designs(), argv or None)
    for s, lab, o, olab, r in found:
        print(f"{s} '{lab}' reads like {o} '{olab}' ({r})")
    print(f"{len(found)} too close" if found else "every expression is the character's own")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
