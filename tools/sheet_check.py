"""Measured checks for one rendered character-sheet take (CPU only), judged by pure functions.

    ~/.cache/nightwire-qa/bin/python -c "from tools.sheet_check import measure; print(measure(Path(...)))"

`measure` needs the `qa` extra (imported lazily); `judge` takes a measurement and the design and returns plain notes,
numbers and the names of the checks that tripped. The thresholds come from the 2026-12-21 spike; calibration only
decides which checks may hold a take back, it doesn't change them.
"""

import re
import statistics
from pathlib import Path

from tools.design_check import COLOURS, FORBIDDEN_MIN, REQUIRED_MIN, TAG_MODEL, judge_tags
from tools.image_gate import required_for

FULL_BODY_MIN = FACING_AWAY_MIN = FACE_MIN = GENDER_MIN = EARS_MIN = 0.5
HEIGHT_TOL = 0.08  # person-box height vs the median of the five views
SHAPE_TOL = 0.25  # relative change of person-box width/height vs the start image's
VIEWS = ("front", "tqf", "side", "tqb", "back")
SYNONYMS = {"thick gold chain necklace": ["chain necklace", "gold chain"]}
HIDDEN_FROM_BEHIND = ("eyes", "eyebrows", "lips", "mouth", "beard", "goatee", "stubble", "glasses", "earring", "necktie",
                      "tie", "shirt", "necklace", "beauty mark", "mole")


def measure(path: Path) -> dict:
    from imgutils.detect import detect_faces, detect_person
    from imgutils.tagging import get_wd14_tags
    from PIL import Image
    im = Image.open(path).convert("RGB")
    tags = get_wd14_tags(im, model_name=TAG_MODEL, general_threshold=0.0, character_threshold=1.0, no_underline=True)[1]
    people = detect_person(im)
    best = max(people, key=lambda p: p[2])[0] if people else None
    return {"tags": dict(tags), "faces": [f[2] for f in detect_faces(im)], "person": list(best) if best else None,
            "size": list(im.size)}


def detail_words(d, state: str) -> list[str]:
    own = d.wardrobe[state].tags.split(",") if state in d.wardrobe else []
    words = [re.sub(r"[()]|:[\d.]+", "", w).strip() for w in [*required_for(d, state), *own]]
    return list(dict.fromkeys(x for w in words if w for x in [w, *SYNONYMS.get(w, [])]))


def view_of(path: Path) -> str:
    for part in (path.parent.name, path.stem):
        for v in VIEWS:
            if part == v or part.startswith("sheet-") and part.endswith("-" + v):
                return v
    raise ValueError(f"no view in {path}")


def judge(view: str, m: dict, d, state: str, start: dict | None = None, height: float | None = None) -> dict:
    tags, notes, flags, numbers = m["tags"], [], [], {}

    def flag(name: str, note: str) -> None:
        flags.append(name)
        notes.append(note)

    numbers["full_body"] = tags.get("full body", 0)
    if numbers["full_body"] < FULL_BODY_MIN:
        flag("full_body", "cropped, not full body")
    face = max(m["faces"], default=0)
    numbers["face"], numbers["facing_away"] = face, tags.get("facing away", 0)
    if view == "back" and (face >= FACE_MIN or numbers["facing_away"] < FACING_AWAY_MIN):
        flag("face_away", "back view is not facing away")
    if view == "tqb" and face >= FACE_MIN:
        flag("looking_back", "head turned back toward the camera")
    wrong = {"masculine": "1girl", "feminine": "1boy"}.get(d.presentation)
    if wrong and tags.get(wrong, 0) >= GENDER_MIN:
        flag("gender", f"reads {wrong}, design is {d.presentation}")
    if start and start.get("person") and m["person"]:
        ratio = lambda b: (b[2] - b[0]) / (b[3] - b[1])
        numbers["shape"] = ratio(m["person"]) / ratio(start["person"])
        if abs(numbers["shape"] - 1) > SHAPE_TOL:
            flag("shape", "body is squashed or stretched compared with the start image")
    if height is not None:
        numbers["height"] = height
        if abs(height - 1) > HEIGHT_TOL:
            flag("height", "figure height differs from the other views")
    if tags.get("animal ears", 0) >= EARS_MIN and "ears" not in d.tags:
        flag("ears", "animal ears drawn, not in the design")

    behind = view in ("back", "tqb")
    words = [w for w in detail_words(d, state) if not (behind and any(h in w for h in HIDDEN_FROM_BEHIND))]
    got = judge_tags(words, [], [tags])
    for base, alts in SYNONYMS.items():  # synonyms are alternatives: one of them seen is enough
        if any(tags.get(w, 0) >= REQUIRED_MIN for w in [base, *alts]):
            got["missing"] = {w: n for w, n in got["missing"].items() if w not in [base, *alts]}
    numbers["details_unchecked"] = len(got["unchecked"])
    colour = [w for w in got["missing"] if w.split()[0] in COLOURS and len(w.split()) > 1]
    for w in colour:
        noun = w.split(" ", 1)[1]
        other = [c for c in COLOURS if tags.get(f"{c} {noun}", 0) >= FORBIDDEN_MIN and f"{c} {noun}" != w]
        notes.append(f"{noun} reads {other[0]} {noun}, design says {w.split()[0]}" if other else f"{w} not seen")
    if colour:
        flags.append("colour")
    rest = [w for w in got["missing"] if w not in colour]
    if rest:
        flag("detail", "missing: " + ", ".join(rest))
    return {"notes": notes, "numbers": numbers, "flags": flags}
