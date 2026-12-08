"""The owner's likes and dislikes from the World Gallery, with their notes. Read it before planning new Nightwire renders:
it starts with the shot-plan checklist built from the owner's recurring fix and reject notes, each with how many notes
asked for it.

    python -m tools.taste
"""

import json
import re
import urllib.request

LAB = "http://192.168.10.41:8080/designs/api"

# The owner's recurring notes (2026-12-08 narrow-checks card: they ask for a different shot, not a fixed defect), as
# rules for the shot plan. Each rule counts the fix/reject notes on shots (not sheets, bibles, music or loops) with a
# word starting like one of its words.
CHECKLIST = [
    ("Blend the character into the scene: lit by the scene's own lights and colours, contact shadows, never a "
     "pasted-on cut-out.", ("blend", "pasted", "lighting", "natural feel")),
    ("A dramatic camera that suits the role (low or high angle, over the shoulder, wide establishing), not eye-level "
     "frontal.", ("camera", "cmaera", "angle", "landscape")),
    ("An action that tells a story in this place: anyone looking can say what they are doing and why.",
     ("action", "doing", "story", "something else", "brooming")),
    ("Scale and contact: sized against the furniture and their own height, feet on the floor, hands on what they hold, "
     "nothing through tables or props, set dressing where it would really hang.",
     ("scale", "in the table", "ride", "legs", "lean", "lantern", "spacious")),
    ("Cyberpunk at a glance: neon, tech, signage; not a traditional shrine or a post-apocalyptic ruin.",
     ("cyberpunk", "apocalyptic", "shrine")),
    ("The same art style as the kept stills.", ("art style", "style is off", "same style")),
    ("The whole head in frame, and no see-through bodies or objects.", ("cutoff", "cut off", "transparent")),
]


def likes(taste: dict, images: dict) -> dict:
    """id -> (like, at). Keep counts as a like and Reject as a dislike; an explicit thumb wins."""
    out = {i: (r["verdict"] == "keep", r["at"]) for i, r in images.items() if r.get("verdict") in ("keep", "reject")}
    out.update({i: (r["like"], r["at"]) for i, r in taste.items()})
    return out


def summary(taste: dict, images: dict) -> str:
    """Liked and disliked image ids, newest first, each with the owner's note when there is one."""
    out, seen = [], likes(taste, images)
    for like, title in ((True, "Liked"), (False, "Disliked")):
        rows = sorted((at, i) for i, (l, at) in seen.items() if l is like)
        out.append(f"{title} ({len(rows)}):")
        for _, i in reversed(rows):
            note = images.get(i, {}).get("note")
            out.append(f"  {i}" + (f": {note}" if note else ""))
    return "\n".join(out)


NOT_SHOTS = ("sheet--", "bible--", "music--", "loop--")


def checklist(images: dict) -> str:
    """The shot-plan rules, most asked-for first, each with its count and the newest matching note."""

    notes = sorted(((r.get("at") or "", i, r["note"].strip()) for i, r in images.items()
                    if r.get("verdict") in ("fix", "reject", "redo") and (r.get("note") or "").strip()
                    and not i.startswith(NOT_SHOTS)), reverse=True)
    rows = []
    for rule, words in CHECKLIST:
        pattern = re.compile(r"\b(" + "|".join(map(re.escape, words)) + ")", re.I)
        hits = [(i, note) for _, i, note in notes if pattern.search(note)]
        rows.append((len(hits), rule, hits[:1]))
    out = ["Shot plan checklist (from your fix and reject notes):"]
    for count, rule, newest in sorted(rows, key=lambda row: -row[0]):
        out.append(f"  [{count}] {rule}" + "".join(f"\n        newest: {i}: {note[:100]}" for i, note in newest))
    return "\n".join(out)


def main() -> int:
    get = lambda p: json.load(urllib.request.urlopen(f"{LAB}/{p}", timeout=10))
    images = get("images")
    print(checklist(images) + "\n")
    print(summary(get("taste"), images))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
