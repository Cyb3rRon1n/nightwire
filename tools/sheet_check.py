"""Measured checks for one rendered character-sheet take (CPU only), judged by pure functions.

    ~/.cache/nightwire-qa/bin/python -c "from tools.sheet_check import measure; print(measure(Path(...)))"

`measure` needs the `qa` extra (imported lazily); `judge` takes a measurement and the design and returns plain notes,
numbers and the names of the checks that tripped. The thresholds come from the 2026-12-21 spike; calibration only
decides which checks may hold a take back, it doesn't change them.
"""

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets `python tools/sheet_check.py` find tools/
from tools.design_check import COLOURS, FORBIDDEN_MIN, REQUIRED_MIN, TAG_MODEL, judge_tags
from tools.image_gate import required_for

FULL_BODY_MIN = FACING_AWAY_MIN = FACE_MIN = GENDER_MIN = EARS_MIN = 0.5
HEIGHT_TOL = 0.08  # person-box height vs the median of the five views
SHAPE_TOL = 0.25  # relative change of person-box width/height vs the start image's
VIEWS = ("front", "tqf", "side", "tqb", "back")
SYNONYMS = {"thick gold chain necklace": ["chain necklace", "gold chain"]}
STORE_URL = "http://192.168.10.41:8080/designs/api/images"
EXPERIMENTS = Path(__file__).resolve().parent.parent / "design-data" / "review" / "experiments"
PICKS = Path.home() / ".cache/nightwire-heads-2026-12-05/turn-1216/sheet-picks-2026-12-21.json"
MEASURE_CACHE = Path.home() / ".cache/nightwire-qa/sheet-measure.json"
HOLDS_FILE = Path(__file__).with_name("sheet_check_holds.json")
QUIET_FILE = Path(__file__).with_name("sheet_check_quiet.json")  # checks that flag owner-kept views: off the card line
MIN_KEPT = 10  # kept views of one view type, all clean, before a check may hold a take
CHECKS = ("full_body", "face_away", "looking_back", "gender", "shape", "height", "ears", "colour", "detail")
PIER_CARDS = ("hachi-both-sheets", "hachi-both-sheets-2", "hachi-pier-sheet", "jun-sheet-white")
FLAG_ONLY = ("looking_back", "shape")  # shape needs a start image, which card pictures don't have
PIER_ONLY = ("colour", "detail")
KEPT = ("keep", "original")
HIDDEN_FROM_BEHIND = ("eyes", "eyebrows", "lips", "mouth", "beard", "goatee", "stubble", "glasses", "earring", "necktie",
                      "shirt", "necklace", "beauty mark", "mole")  # whole words; no bare "tie": a hair tie shows from behind


def hidden_from_behind(word: str) -> bool:
    return any(re.search(rf"\b{re.escape(h)}s?\b", word) for h in HIDDEN_FROM_BEHIND)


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
            if part == v or part.endswith("-" + v) or part.startswith(v + "-"):  # "signature-front", "tqb-41-pink"
                return v
    raise ValueError(f"no view ({', '.join(VIEWS)}) in the file name {path.name}")


def judge(view: str, m: dict, d, state: str, start: dict | None = None, height: float | None = None, head: bool = False) -> dict:
    """`head`: an expression panel (head crop): face, gender and ears only; body words are out of frame.
    `why` pairs each note with the check that wrote it."""
    tags, why, flags, numbers = m["tags"], [], [], {}

    def flag(name: str, note: str) -> None:
        flags.append(name)
        why.append((name, note))

    face = max(m["faces"], default=0)
    if head:
        numbers["face"] = face
        if face < FACE_MIN:
            flag("face", "no face found")
    else:
        numbers["full_body"] = tags.get("full body", 0)
        if numbers["full_body"] < FULL_BODY_MIN:
            flag("full_body", "cropped, not full body")
        numbers["face"], numbers["facing_away"] = face, tags.get("facing away", 0)
        if view == "back" and (face >= FACE_MIN or numbers["facing_away"] < FACING_AWAY_MIN):
            flag("face_away", "back view is not facing away")
        if view == "tqb" and face >= FACE_MIN:
            flag("looking_back", "head turned back toward the camera")
    wrong = {"masculine": "1girl", "feminine": "1boy"}.get(d.presentation)
    if wrong and tags.get(wrong, 0) >= GENDER_MIN:
        flag("gender", f"reads {wrong}, design is {d.presentation}")
    if start and start.get("person") and m["person"] and not head:
        ratio = lambda b: (b[2] - b[0]) / (b[3] - b[1])
        numbers["shape"] = ratio(m["person"]) / ratio(start["person"])
        if abs(numbers["shape"] - 1) > SHAPE_TOL:
            flag("shape", "body is squashed or stretched compared with the start image")
    if height is not None and not head:
        numbers["height"] = height
        if abs(height - 1) > HEIGHT_TOL:
            flag("height", "figure height differs from the other views")
    if tags.get("animal ears", 0) >= EARS_MIN and "ears" not in d.tags:
        flag("ears", "animal ears drawn, not in the design")
    if head:
        return {"notes": [n for _, n in why], "why": why, "numbers": numbers, "flags": flags,
                "details": {"checked": [], "missing": [], "unchecked": []}}

    behind = view in ("back", "tqb")
    words = [w for w in detail_words(d, state) if not (behind and hidden_from_behind(w))]
    got = judge_tags(words, [], [tags])
    for base, alts in SYNONYMS.items():  # synonyms are alternatives: one of them seen is enough
        if any(tags.get(w, 0) >= REQUIRED_MIN for w in [base, *alts]):
            got["missing"] = {w: n for w, n in got["missing"].items() if w not in [base, *alts]}
    seen = {"checked": [w for w in words if w not in got["unchecked"]], "missing": list(got["missing"]), "unchecked": list(got["unchecked"])}
    for base, alts in SYNONYMS.items():  # a synonym group is one word, named by its base
        if base not in words:
            continue
        group = [base, *alts]
        ok = any(tags.get(w, 0) >= REQUIRED_MIN for w in group)
        known = ok or any(w in seen["checked"] for w in group)
        for key in seen:
            seen[key] = [w for w in seen[key] if w not in group]
        if known:
            seen["checked"].append(base)
        else:
            seen["unchecked"].append(base)
        if known and not ok:
            seen["missing"].append(base)
    numbers["details_unchecked"] = len(seen["unchecked"])
    colour = [w for w in got["missing"] if w.split()[0] in COLOURS and len(w.split()) > 1]
    for w in colour:
        noun = w.split(" ", 1)[1]
        other = [c for c in COLOURS if tags.get(f"{c} {noun}", 0) >= FORBIDDEN_MIN and f"{c} {noun}" != w]
        why.append(("colour", f"{noun} reads {other[0]} {noun}, design says {w.split()[0]}" if other else f"{w} not seen"))
    if colour:
        flags.append("colour")
    rest = [w for w in got["missing"] if w not in colour]
    if rest:
        flag("detail", "missing: " + ", ".join(rest))
    return {"notes": [n for _, n in why], "why": why, "numbers": numbers, "flags": flags, "details": seen}


def design_for(card: str, stem: str, designs: dict, picks: dict) -> tuple[str, str] | None:
    """(slug, state) a card picture shows: stem prefix, else the picks file, else the card's first token."""
    pick = next((k.split(":", 1) for k, p in picks.items() if p.get("card") == card), None)
    first = card.split("-")[0]
    slug = pick[0] if pick else next((s for s, d in designs.items() if d.wardrobe and (s == first or s.startswith(first + "-"))), None)
    if slug not in designs:
        return None
    prefix = stem.split("-")[0]
    return slug, prefix if "-" in stem and prefix in designs[slug].wardrobe else pick[1] if pick else "signature"


def calibration_rows(store: dict, exp_dir: Path) -> list[dict]:
    """One row per card picture with a readable view: kept or not, from its own verdict else the card's."""
    rows, newest = [], {}
    for card_id, rec in store.items():  # the folder's pictures today belong to its newest answer only (as in agreement)
        parts = card_id.split("--")
        if "sheet" not in card_id or len(parts) < 3 or not rec.get("verdict") or not (exp_dir / parts[1] / "manifest.json").exists():
            continue
        if parts[1] not in newest or rec.get("at", "") > newest[parts[1]].get("at", ""):
            newest[parts[1]] = rec
    for folder, rec in newest.items():
        verdicts = {Path(u).stem: p for u, p in rec.get("parts", {}).items()}
        for f in json.loads((exp_dir / folder / "manifest.json").read_text())["files"]:
            path, part = exp_dir / folder / f, verdicts.get(Path(f).stem, {})
            try:
                view = view_of(path)
            except ValueError:
                continue
            if part.get("marks"):
                continue
            # pier recipe: by name, plus Hachi's sheets and jun-sheet-white (controller ruling 2026-12-22)
            pier = "pier" in folder or folder in PIER_CARDS
            rows.append({"card": folder, "file": f, "path": str(path), "view": view, "pier": pier,
                         "kept": part.get("verdict", rec.get("verdict")) in KEPT})
    return rows


def eligible(results: list[dict], check: str, view: str | None = None) -> list[dict]:
    """Rows a check is judged on: its view type(s), pier rows for colour/detail, only rows where it was evaluated.
    A row without "checked" counts as evaluated for every check."""
    only = {"face_away": "back", "looking_back": "tqb"}.get(check)
    return [r for r in results if (view or r["view"]) == r["view"] and only in (None, r["view"]) and check in r.get("checked", CHECKS)
            and (r["pier"] or check not in PIER_ONLY)]


def may_hold(results: list[dict]) -> dict[str, list[str]]:
    """check -> views where it may hold: enough kept views of that type, none of them flagged."""
    out = {}
    for check in CHECKS:
        for view in VIEWS:
            kept = [r for r in eligible(results, check, view) if r["kept"]]
            if check not in FLAG_ONLY and len(kept) >= MIN_KEPT and not any(check in r["flags"] for r in kept):
                out.setdefault(check, []).append(view)
    return out


def holds() -> dict[str, list[str]]:
    return json.loads(HOLDS_FILE.read_text()) if HOLDS_FILE.exists() else {}


def merge_card_checks(path: Path, per_file: dict[str, dict]) -> None:
    """Set one producer's keys per file in a checks.json ({file: {key: value}}; None removes the key). Each producer owns
    its keys (sheet_check: notes/numbers/held, review_panel: panel); every other key and file stays."""
    data = json.loads(path.read_text()) if path.exists() else {}
    for name, keys in per_file.items():
        entry = data.get(name, {})
        for k, v in keys.items():
            if v is None:
                entry.pop(k, None)
            else:
                entry[k] = v
        if entry:
            data[name] = entry
        else:
            data.pop(name, None)
    path.write_text(json.dumps(data, indent=1) + "\n")


def check_takes(paths: list[Path], d, state: str, start_dir: Path | None, measure=measure, head: bool = False) -> dict[str, dict]:
    """{take path: notes, numbers, held, plus flags/details/view/why for the strip}. Heights are compared across views.
    `head`: expression panels, each keyed by its stem as its "view"; no start images, no heights."""
    views = [p.stem if head else view_of(p) for p in paths]
    ms = [measure(p) for p in paths]
    starts = {}
    for f in sorted(start_dir.iterdir()) if start_dir and not head else []:
        try:
            starts[view_of(f)] = measure(f)
        except Exception as e:  # not an image, or no view in its name
            print(f"start image skipped: {f.name} ({e})")
    boxes = {}
    for v, m in zip(views, ms) if not head else []:
        if m["person"]:
            boxes.setdefault(v, []).append(m["person"][3] - m["person"][1])
    mid = statistics.median(statistics.median(b) for b in boxes.values()) if len(boxes) >= 3 else None
    out, held = {}, holds()
    for p, v, m in zip(paths, views, ms):
        h = (m["person"][3] - m["person"][1]) / mid if mid and m["person"] else None
        r = judge(v, m, d, state, start=starts.get(v), height=h, head=head)
        stop = [c for c in r["flags"] if c not in FLAG_ONLY and v in held.get(c, [])]
        out[str(p)] = {"notes": r["notes"], "numbers": r["numbers"], "held": bool(stop), "flags": r["flags"], "details": r["details"],
                       "view": v, "why": r["why"]}
    return out


PHRASES = {"full_body": "is not full body", "face_away": "shows a face", "looking_back": "looks back",
           "gender": "drawn as the wrong gender", "shape": "body shape changed", "height": "height differs",
           "ears": "has animal ears", "colour": "colour off", "face": "shows no face"}
VIEW_WORDS = {"front": "front", "tqf": "three-quarter front", "side": "side", "tqb": "three-quarter back", "back": "back"}


def strip_line(results: dict[str, dict]) -> str:
    """One card line. Quiet checks (they flag views the owner kept) stay off it; a detail seen on any view is present."""
    flags = list(dict.fromkeys((r["view"], f) for r in results.values() for f in r["flags"] if f in PHRASES and f not in quiet()))
    group = lambda name, hit: f"{name} {'flagged' if hit else 'ok'}"
    seen = {k: {w for r in results.values() for w in r["details"][k]} for k in ("checked", "unchecked")}
    present = {w for r in results.values() for w in r["details"]["checked"] if w not in r["details"]["missing"]}
    left = len(seen["unchecked"] - seen["checked"])
    line = group('Model', any(f != 'colour' for _, f in flags))
    if seen["checked"] or seen["unchecked"]:  # head panels check no colour or detail words
        line += (f", {group('colour', any(f == 'colour' for _, f in flags))}, "
                 f"details {len(present)}/{len(seen['checked'])}" + (f" ({left} unchecked)" if left else ""))
    line += "; flagged: " + ", ".join(f"{VIEW_WORDS.get(v, v)} {PHRASES[f]}" for v, f in flags) if flags else ""
    return line + ("" if holds() else "; all checks are flags only")


def check(args) -> None:
    from narrator.designs import load_designs
    slug, state = args.design.split(":")
    paths = [Path(t) for t in args.takes]
    out = args.out or paths[0].parent / "checks.json"
    res = check_takes(paths, load_designs()[slug], state, args.start, measure=measure, head=args.head)
    for name, r in res.items():
        print(f"{os.path.basename(name)}: {'HELD ' if r['held'] else ''}{'; '.join(r['notes']) or 'ok'}")
    print(strip_line(res))
    if args.card and len({r["view"] for r in res.values()}) != len(res):
        sys.exit("--card needs exactly one take per view; these takes repeat a view")
    keep = {os.path.relpath(Path(n).resolve(), out.resolve().parent): {k: r[k] for k in ("notes", "numbers", "held")} for n, r in res.items()}
    merge_card_checks(out, keep)  # only our keys: a card folder's panel notes stay
    print(f"wrote {out}")
    if args.card:  # the card gets notes only, and none from quiet checks (they flag views the owner kept)
        by_view, q = {r["view"]: r for r in res.values()}, quiet()
        key = (lambda f: Path(f).stem) if args.head else (lambda f: view_of_or_none(args.card / f))
        files = json.loads((args.card / "manifest.json").read_text())["files"]
        merge_card_checks(args.card / "checks.json", {f: {"notes": [n for c, n in by_view[key(f)]["why"] if c not in q] or None}
                                                      for f in files if key(f) in by_view})


def view_of_or_none(path: Path) -> str | None:
    try:
        return view_of(path)
    except ValueError:
        return None


def quiet() -> list[str]:
    return json.loads(QUIET_FILE.read_text()) if QUIET_FILE.exists() else []


def calibrate() -> None:
    from narrator.designs import load_designs
    designs, picks = load_designs(), json.loads(PICKS.read_text()) if PICKS.exists() else {}
    store = json.load(urllib.request.urlopen(STORE_URL, timeout=30))
    rows = calibration_rows(store.get("images", store), EXPERIMENTS)
    cache = json.loads(MEASURE_CACHE.read_text()) if MEASURE_CACHE.exists() else {}
    found = []
    for r in rows:
        who = design_for(r["card"], Path(r["file"]).stem, designs, picks)
        if not who:
            print(f"skipped {r['card']}/{r['file']}: no design found")
            continue
        key = hashlib.sha256(Path(r["path"]).read_bytes()).hexdigest()
        if key not in cache:
            cache[key] = measure(Path(r["path"]))
            MEASURE_CACHE.write_text(json.dumps(cache))
        found.append({**r, "slug": who[0], "state": who[1], "m": cache[key]})
    boxes = {}
    for r in found:
        if r["m"]["person"]:
            boxes.setdefault((r["card"], r["slug"], r["state"]), []).append(r["m"]["person"][3] - r["m"]["person"][1])
    for r in found:
        mid = statistics.median(boxes.get((r["card"], r["slug"], r["state"]), [0]) or [0])
        h = (r["m"]["person"][3] - r["m"]["person"][1]) / mid if r["m"]["person"] and mid and len(boxes[(r["card"], r["slug"], r["state"])]) >= 3 else None
        r["flags"] = judge(r["view"], r["m"], designs[r["slug"]], r["state"], height=h)["flags"]
        r["checked"] = [c for c in CHECKS if c != "shape" and (c != "height" or h is not None)]
    HOLDS_FILE.write_text(json.dumps(may_hold(found), indent=1) + "\n")
    QUIET_FILE.write_text(json.dumps([c for c in CHECKS if any(c in r["flags"] for r in eligible(found, c) if r["kept"])]) + "\n")
    print(f"{'check':<13}{'eligible kept':>14}{'per view (front/tqf/side/tqb/back)':>36}{'flags on kept':>15}{'flags on not kept':>19}")
    for c in CHECKS:
        kept = [r for r in eligible(found, c) if r["kept"]]
        per = "/".join(str(sum(r["view"] == v for r in kept)) for v in VIEWS)
        miss = [r for r in eligible(found, c) if not r["kept"]]
        note = "  (flag only" + (": not measurable on card pictures)" if c == "shape" else ")") if c in FLAG_ONLY else ""
        print(f"{c:<13}{len(kept):>14}{per:>36}{sum(c in r['flags'] for r in kept):>15}{sum(c in r['flags'] for r in miss):>19}{note}")
    print("holds:", may_hold(found) or "{} (all checks are flags only)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("calibrate", help="measure kept/not-kept sheet views and write the holds file").set_defaults(run=calibrate)
    c = sub.add_parser("check", help="check takes of one design, print the one-line result")
    c.add_argument("takes", nargs="+")
    c.add_argument("--design", required=True, help="SLUG:OUTFIT")
    c.add_argument("--start", type=Path, help="folder of start images named by view")
    c.add_argument("--card", type=Path, help="card folder: set the notes (not numbers, not quiet checks) in its checks.json")
    c.add_argument("--head", action="store_true", help="expression panels (head crops): face, gender and ears only, by file stem")
    c.add_argument("--out", type=Path, help="where to write {file: notes, numbers, held} (default: checks.json beside the first take)")
    c.set_defaults(run=check)
    args = parser.parse_args()
    args.run(args) if args.cmd == "check" else args.run()
