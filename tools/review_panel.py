"""Review panel: one blind brief per reviewer, answer checks, and card notes from the answers.

    python -m tools.review_panel brief continuity captain-ide:work --views DIR
    python -m tools.review_panel save CARD continuity answer.json
    python -m tools.review_panel notes CARD --card DIR

A brief holds only what that reviewer may see: never the lead artist's lean, notes or method, a card's judge/next, or
another reviewer's answer; the CLI brief points at copies of the pictures, never into the card folder. Pictures are keyed
by file stem ("signature-front", "Neutral"). Answers are `{stem: {"ok": bool, "issues": [{"what", "where", "severity"}]}}`,
stored per card as `{reviewer: {"at": time, "answer": answer}}` (older files: `{reviewer: answer}`).

Sittings: one reviewer may answer the same card up to three times (`save --sitting N`). Sitting 1 is the entry above;
sittings 2 and 3 sit beside it, `{"at", "answer", "more": {"2": {"at", "answer"}, "3": {...}}}`. Saving sitting 1 again
starts over (the others judged the older pictures). With 2+ sittings a view is held only if a strict majority held it;
an identity issue in any one sitting still holds. `entry` gives every reader that combined answer.
"""

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from narrator.designs import load_designs, negative_for, parse_expression
from tools.image_gate import required_for
from tools.review import where

ROOT = Path(__file__).resolve().parent.parent
PANEL_DIR = ROOT / "design-data" / "review" / "panel"
BRIEFS = Path.home() / ".cache/nightwire-qa/briefs"  # picture copies a brief points at, away from the card's other files
PIER = ROOT / "design-data/lab-archive/2026-11-06/world-page/ed-hachi-92-full.jpg"
DESIGN = ROOT / "design-data"
WHOLE_SET = "whole set"  # a Style issue about the set as a whole; holds like any other: two of three sittings (owner, 2026-12-26)
SEVERITIES = ("identity", "learned", "cosmetic")
HOLDING = ("identity", "learned")  # cosmetic is never a note or a hold
PLAIN = {"layout": "Layout", "model": "Model", "colour": "Colour", "continuity": "Continuity", "acting": "Acting", "style": "Style",
         "figure": "Figure", "hair": "Hair", "clothes": "Clothes", "accessories": "Accessories", "retouch": "Retouch"}
# Part checkers (spec 2026-12-22-studio-departments): each sees only its parts' crops, beside the main reference, and
# answers item by item from the inventory. Sides come from code (tools.inventory.expected_side), never from them.
PART_REVIEWERS = {"hair": ("hair", "face"), "clothes": ("top", "bottom", "feet", "hands"), "accessories": ("accessory",)}
# Accessories sit anywhere (an earpiece, a hip pouch, cuff trim): the Accessories checker saw only the head until
# 2026-12-27, so Hachi's pouch and sleeve rows were never judged.
SHOWN_IN = {"hair": ("head",), "face": ("head",), "accessory": ("head", "top", "bottom", "feet"), "top": ("top",),
            "hands": ("top",), "bottom": ("bottom",), "feet": ("feet",)}
WHERE = {"image-left": "on the LEFT of the picture", "image-right": "on the RIGHT of the picture", "both": "on both sides",
         "visible": "visible in this view", "hidden": "hidden in this view (it is on the far side)",
         "image-left-maybe": "on the LEFT of the picture, or hidden from this angle",
         "image-right-maybe": "on the RIGHT of the picture, or hidden from this angle"}


def may_hide(view: str, side: str | None, facing: str | None) -> str | None:
    """`side` with "-maybe" where the view can hide it: the back (the bob may cover a shave), a tqf's far side (the way
    the face points) and a tqb's far side (away from the face)."""
    if side not in ("image-left", "image-right"):
        return side
    far = (view == "tqf" and side == facing) or (view == "tqb" and facing in ("image-left", "image-right") and side != facing)
    return side + "-maybe" if view == "back" or far else side

REVIEWERS = {
    "layout": {"asks": "full body head to toe, one figure, right view angle, start image portrait 2:3, same height",
               "sees": ["views", "reference"]},
    "model": {"asks": "same face, age, gender, build, hair shape as the reference; nothing grown or lost; "
                      "the head and face shape the same in every view; a back view shows no face at all; a three-quarter back may show "
                      "the cheek's outline and the tip of glasses past it, never an eye, nose or lips (owner 2026-12-23)",
              "sees": ["views", "reference", "identity"]},
    "colour": {"asks": "each named colour present at neutral reading, no forbidden colour (white shirt not blue)",
               "sees": ["views", "colours"]},
    "continuity": {"asks": "every locked detail in every view where it should show, on the correct side; "
                           "no invented extras (text, lights, props); a sheet holds no props at all (no cigarette, "
                           "drink or phone: props are added per scene); hair, skin and clothes colours the same in every view",
                   "sees": ["views", "locked", "sides"]},
    "acting": {"asks": "each panel matches its named expression and the character's tell; no `never` face; each "
                       "panel is THIS character's own version of the feeling: a stock anime face that any character "
                       "could wear fails (severity learned), and name what would make it theirs",
               "sees": ["views", "expressions"]},
    # owner 2027-01-01: Hachi's off-duty sheet passed 21 reviewers with a loose cardigan that hid her waist and widened
    # her hips; every role compared the views with each other, none the body with the main reference
    "figure": {"asks": "the body in every view is the main reference's body and matches the figure words: height in heads, "
                       "torso and leg length, shoulders, bust, waist, hips; clothes may cover the body but never hide or "
                       "change its shape (a loose, boxy or flared garment that hides the waist or widens the hips or "
                       "shoulders fails, severity learned); every view the same figure, none shorter, wider or stockier",
               "sees": ["views", "reference", "figure"]},
    "style": {"asks": "same line weight, shading and light as the pier artist and as the character's kept sheet when "
                      "one is given; every picture of this set drawn by the same hand as its siblings (face construction, "
                      "line, colouring): name the one that stands out. If the whole set shares a finish that differs from "
                      f"the kept sheet (heavier or darker lines, harder shading, flatter colour), say so on every picture "
                      f"with where \"{WHOLE_SET}\" and severity learned",
              "sees": ["views", "pier", "kept"]},
}

ART_FIGURE = {  # docs/art-direction.md proportions, for a character with no figure words of their own
    "feminine": ["idol proportions: mature female, slender, narrow waist, large breasts, long legs, toned; not wide hips"],
    "masculine": ["tall, lean idol-model figure: tall, slim, lean, long legs, broad shoulders (the big men and the old stay as drawn)"],
}

FORMAT = """Answer with JSON only, in a ```json block, one entry per picture named above:
{"<view>": {"ok": true or false, "issues": [{"what": "...", "where": "...", "severity": "identity" | "learned" | "cosmetic"}]}}
Severity: identity = changes who the character is; learned = would teach an image model something wrong;
cosmetic = small difference that does not matter. The owner's rule: earrings and their colour, which hand holds a
cigarette or prop, small hair differences or colours that change with the angle or light, and embroidery are cosmetic
in a scene. On a character sheet (owner 2026-12-22) the views teach every future picture: any prop, a colour that
differs between views, a head or face shape that differs between views, or a face seen from behind (in a three-quarter back: an eye, nose
or lips; the cheek's outline and a glasses tip are allowed) is learned.
Say ok true with an empty issues list when a picture passes. Judge only what you were asked."""


def _abs(p) -> str:
    p = Path(p)
    return str(p if p.is_absolute() else ROOT / p)


# "Locked details (work): ..." holds for that outfit only (Ide's armband reached his off-duty brief, 2026-12-27)
_OUTFIT = re.compile(r"locked details \(([\w-]+)\)", re.I)


def _for_state(lines, state) -> list[str]:
    return [x for x in lines if not (m := _OUTFIT.search(x)) or state is None or m.group(1) == state]


def _sides(d, state=None) -> list[str]:
    lines = [*d.identity, *_for_state(d.look_logic, state)]
    return [x for x in lines if re.search(r"\b(left|right)\b", x, re.I)]


def _locked(d, state=None) -> list[str]:
    return [x for x in _for_state(d.look_logic, state) if "locked" in x.lower()]


def _label(stem: str) -> str:
    from tools.sheet_check import view_of_or_none
    v = view_of_or_none(Path(stem))
    return f"{stem} ({v} view)" if v and v != stem else stem


FRESH_START = 1766361600  # 2026-12-22 00:00 UTC: sheets checked before the fresh start are retired pictures


def kept_look(who: str, state: str = "signature") -> Path | None:
    """The look a head set or redraw must match: the outfit's turnaround once its fresh body sheet passed and was
    installed (owner 2026-12-25: a head set drawn heavier than the kept body passed Style, which only compared the heads
    with each other). Signature counts after the character's fresh set (fresh.json); any outfit counts when its
    checked mark was written after the fresh start (Ide's work heads were judged against the pier alone, 2026-12-26)."""
    from tools.review.producers import FRESH, checked
    folder = DESIGN / who / "wardrobe" / state
    if not checked(who, state, folder):  # a first head set: its outfit's body sheet, once that body gate passed (fresh_set)
        try:
            passed = f"{who}:{state}" in json.loads((DESIGN / who / FRESH).read_text()).get("panel", [])
        except (OSError, ValueError, AttributeError):
            passed = False
        return folder / "turnaround.png" if passed and (folder / "turnaround.png").exists() else None
    fresh = (DESIGN / who / FRESH).exists() if state == "signature" else (folder / "checked").stat().st_mtime >= FRESH_START
    return folder / "turnaround.png" if fresh else None


def view_sides(rows, views, facing: dict[str, str]) -> dict[str, list[str]]:
    """Per view, where each one-sided inventory item should show (code-given, as the part checkers get it)."""
    from tools.inventory import expected_side
    out = {}
    for v in views:
        f = facing.get(v)
        lines = [f"[{r.id}] {r.item}: should be {WHERE[e]}" for r in rows if not r.absent and r.side in ("left", "right")
                 and (e := may_hide(v, expected_side(r.side, v, f), f)) not in (None, "both")]
        if lines:
            out[v] = lines
    return out


def brief(reviewer: str, who: str, state: str, views: dict[str, Path], facts: dict[str, list[str]], attached: bool = False,
          where: dict[str, list[str]] | None = None) -> str:
    """`attached`: the pictures go with the message (the NUC), so no paths and no Read tool. `where`: view_sides lines,
    shown to the reviewers that judge locked details, sides or colours."""
    r, d = REVIEWERS[reviewer], load_designs()[who]
    sees, out = r["sees"], [f"You are the {PLAIN[reviewer]} reviewer for a character sheet of {d.name} ({state} outfit).",
                            f"Your one question: {r['asks']}.", ""]
    if attached:
        out += ["The picture is attached:", *[f"- {_label(v)}" for v in views]]
    else:
        out += ["Read each picture below (use the Read tool on the path):", *[f"- {_label(v)}: {_abs(p)}" for v, p in views.items()]]
    if "reference" in sees and d.main_reference:
        out += ["", f"The main reference (the truth for this character's look): {_abs(d.main_reference)}"]
    if "pier" in sees:
        out += ["", f"The style reference (the pier picture): {_abs(PIER)}"]
    if "kept" in sees and (kept := kept_look(who, state)):
        out += [f"The character's kept sheet (passed and installed for this outfit; the look to match): {_abs(kept)}"]
    if "figure" in sees:
        out += ["", "Figure words (the owner's, for this character's body in every outfit):",
                *[f"- {x}" for x in d.figure or ART_FIGURE.get(d.presentation or "", ["as in the main reference"])]]
    if "identity" in sees:
        out += ["", "Identity (stays the same in every outfit):", *[f"- {x}" for x in d.identity]]
        out += ["Required: " + ", ".join(required_for(d, state))]
    if "colours" in sees:
        w = d.wardrobe.get(state)
        out += ["", "Colour words: " + (d.appearance or d.tags) + (", " + w.tags if w else ""),
                "Forbidden colours and things: " + (negative_for(d, state) or "none listed")]
    if "locked" in sees:
        out += ["", "Locked details (must show wherever that part of the body is visible):",
                *[f"- {x}" for x in _locked(d, state) or ["none listed"]]]
    if "sides" in sees:
        out += ["", "One-sided details and their side (check the side exactly; remember a back view flips what you see):",
                *[f"- {x}" for x in _sides(d, state) or ["none listed"]]]
    if where and {"locked", "sides", "colours"} & set(sees):
        out += ["", "Where each one-sided item should be in each view (worked out by code from the facing, trust it; "
                "'or hidden' means the body can cover it at that angle, so its absence there is no fault):"]
        out += [f"- {_label(v)}: {x}" for v, lines in where.items() for x in lines]
    elif where and "identity" in sees and (hid := [(v, x) for v, lines in where.items() for x in lines if "or hidden" in x]):
        # Model held Hachi's tqb for a pouch the far hip hides (2026-12-28): "nothing lost" needs to know what may hide
        out += ["", "Parts the body can hide at some angles (worked out by code, trust it; their absence there is no fault):"]
        out += [f"- {_label(v)}: {x}" for v, x in hid]
    if "expressions" in sees and d.soul:
        # owner 2026-12-28: you should feel who Hachi is from the pier picture; acting judges against the inner life too
        out += ["", "Who they are inside (a panel should feel like this person, not a stock face):"] + [f"- {x}" for x in d.soul]
    if "expressions" in sees:
        out += ["", f"The character's tell: {d.expression_tell or 'none recorded'}", "Their expression set:"]
        out += [f"- {label}: {words}" for _, label, words in map(parse_expression, d.expressions)] or ["- shared set"]
        out += ["Never (a panel showing any of these fails): " + (", ".join(d.expression_never) or "none listed")]
    if facts:
        out += ["", "Measurements (facts from a measuring tool; say so if you disagree with one):"]
        out += [f"- {v}: " + "; ".join(lines) for v, lines in facts.items()]
    return "\n".join(out + ["", FORMAT])


def part_brief(reviewer: str, who: str, state: str, crops: dict[str, dict[str, Path]], rows, expect: dict[str, dict[str, str | None]],
               ref: Path | None) -> str:
    """One part checker's brief: its inventory rows, each view's crops of its parts, and where code expects each item."""
    d = load_designs()[who]
    parts = PART_REVIEWERS[reviewer]
    mine = [r for r in rows if r.part in parts]
    out = [f"You are the {PLAIN[reviewer]} checker for a character sheet of {d.name} ({state} outfit). You look only at: "
           f"{', '.join(parts)}. Be strict: the owner notices every small difference between views.", ""]
    if ref:
        out += [f"The main reference (the truth for this character's look): {_abs(ref)}", ""]
    out += ["The list. Check every item in every view:"]
    out += [f"- [{r.id}] " + (f"must NOT appear: {r.item}" if r.absent else r.item + (f" (colour {r.colour})" if r.colour else ""))
            for r in mine]
    if others := [r for r in rows if r.part not in parts and not r.absent]:  # Hachi's harness straps read as "extra" to Accessories, 3/3
        out += ["", "Also in the outfit, checked by the other checkers (never report these as extra or unlisted):",
                *[f"- {r.item}" for r in others]]
    for view, files in crops.items():
        out += ["", f"{_label(view)}. Read each crop (Read tool; they are cut from the view at full size):"]
        out += [f"- {k}: {_abs(p)}" for k, p in files.items()]
        where = [f"  [{r.id}] should be {WHERE[expect[view][r.id]]}" for r in mine if not r.absent and expect[view].get(r.id) not in (None, "both")]
        if where:
            out += ["Where each one-sided item should be in this view (worked out for you, trust it):", *where]
    out += ["", "For every listed item in every view decide one of: present and matches / missing / different (say how) / "
            "extra (a must-NOT-appear item that is there) / not visible from this angle. Also name anything in these parts that "
            "is not on the list and differs between views (an extra strap, stripe, pocket, colour).",
            "Report each problem as an issue whose `what` starts with the item id in brackets, e.g. \"[streak] missing\". "
            "Hair and face problems are identity; clothes and accessory problems are learned; cosmetic only for a difference "
            "too small to teach anything.", "", FORMAT]
    return "\n".join(out)


def retouch_brief(name: str, views: dict[str, Path], areas: dict[str, list[list[int]]], crop_dir: Path) -> str:
    """The Retouch inspector (owner 2026-12-17: a correct fix still fails if it does not look part of the picture): each
    locally fixed spot, cut with its surroundings and enlarged, beside the whole view. Never the before picture: it judges
    whether the spot belongs, not whether it changed."""
    from PIL import Image
    crop_dir.mkdir(parents=True, exist_ok=True)
    out = [f"You are the Retouch inspector for a character sheet of {name}. Some small spots of these pictures were "
           "redrawn by hand. Your one question: does each spot look drawn by the same hand as the picture around it?", ""]
    for view, boxes in areas.items():
        im = Image.open(views[view]).convert("RGB")
        out += [f"{_label(view)}: the whole picture is {_abs(views[view])}. Its fixed spots, each cut with its surroundings "
                "(the spot sits in the middle third):"]
        for n, (x0, y0, x1, y1) in enumerate(boxes, 1):
            mx, my = max(x1 - x0, 32), max(y1 - y0, 32)
            c = im.crop((max(0, x0 - mx), max(0, y0 - my), min(im.width, x1 + mx), min(im.height, y1 + my)))
            k = max(1, -(-384 // c.width))
            f = crop_dir / f"{view}-{n}.png"
            c.resize((c.width * k, c.height * k), Image.LANCZOS).save(f)
            out.append(f"- spot {n}: {_abs(f)}")
        out.append("")
    out += ["Read every picture with the Read tool. For each spot look for: a seam or box edge, a blurred or smeared patch, "
            "line weight, shading, light direction or colour that differs from the area around it, or a shape that does not "
            "join up (a strap, rim or fold that breaks at the spot's edge). A spot that reads as pasted on is learned; a "
            "difference you only see when looking for it is cosmetic. Judge only how the spot sits in its picture.", "", FORMAT]
    return "\n".join(out)


def parse_answer(text: str, views: list[str] | None) -> dict:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    try:
        data = json.loads(m.group(1) if m else text)
    except json.JSONDecodeError as e:
        raise ValueError(f"answer is not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("answer must be a JSON object of views")
    if views is not None and (missing := [v for v in views if v not in data]):
        raise ValueError(f"answer is missing views: {', '.join(missing)}")
    for v, a in data.items():
        if views is not None and v not in views:
            raise ValueError(f"answer names a view that was not on the card: {v} (views: {', '.join(views)})")
        if not isinstance(a, dict) or not isinstance(a.get("ok"), bool) or not isinstance(a.get("issues"), list):
            raise ValueError(f"{v}: needs ok (true/false) and issues (a list)")
        for i in a["issues"]:
            if not isinstance(i, dict) or not all(isinstance(i.get(k), str) for k in ("what", "where")):
                raise ValueError(f"{v}: each issue needs what and where")
            if i.get("severity") not in SEVERITIES:
                raise ValueError(f"{v}: severity must be one of {', '.join(SEVERITIES)}, got {i.get('severity')!r}")
        if a["ok"] and any(i["severity"] in HOLDING for i in a["issues"]):
            raise ValueError(f"{v}: ok true but lists an identity/learned issue")
    return data


def _load(card: str) -> dict:
    p = PANEL_DIR / f"{card}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _combine(answers: list[dict]) -> dict:
    """Majority over the sittings that judged each view; issues come from the holding sittings (only the identity ones
    when the hold is a minority's), cosmetic ones from any."""
    out = {}
    for view in dict.fromkeys(v for a in answers for v in a):
        seen = [a[view]["issues"] for a in answers if view in a]
        holding = [[i for i in x if i["severity"] in HOLDING] for x in seen]
        majority = 2 * sum(map(bool, holding)) > len(seen)
        kept = [i for x in holding for i in x if majority or i["severity"] == "identity"]
        issues = kept + [i for x in seen for i in x if i["severity"] not in HOLDING]
        out[view] = {"ok": not kept, "issues": [i for n, i in enumerate(issues) if i not in issues[:n]]}
    return out


def entry(e: dict) -> tuple[str, dict]:
    """(at, answer) of one stored reviewer entry, its sittings combined; the old flat shape {view: answer} has no
    time ("")."""
    if not isinstance(e.get("answer"), dict):
        return "", e
    if not e.get("more"):
        return e.get("at", ""), e["answer"]
    all_ = [e, *e["more"].values()]
    return max(x.get("at", "") for x in all_), _combine([x["answer"] for x in all_])


def sittings(e: dict) -> int:
    return 1 + len(e.get("more") or {})


def save(card: str, reviewer: str, answer: dict, sitting: int = 1, hashes: dict | None = None) -> Path:
    """hashes: {view: short sha1 of the picture}, so the Producer can see a verdict change on a picture that did not."""
    PANEL_DIR.mkdir(parents=True, exist_ok=True)
    data = _load(card)
    new = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "answer": answer,
           **({"hashes": hashes} if hashes else {})}
    if sitting == 1:
        if reviewer in data:  # a new round starts: keep the old one for the Producer (tools.studio_status)
            (PANEL_DIR / "history").mkdir(exist_ok=True)
            with open(PANEL_DIR / "history" / f"{card}.jsonl", "a") as f:
                f.write(json.dumps({"reviewer": reviewer, **data[reviewer]}) + "\n")
        data[reviewer] = new
    else:
        if reviewer not in data:
            raise ValueError(f"save sitting 1 of {reviewer} on {card} first")
        e = data[reviewer]
        if not isinstance(e.get("answer"), dict):  # old flat shape becomes sitting 1
            e = data[reviewer] = {"at": "", "answer": e}
        e.setdefault("more", {})[str(sitting)] = new
    p = PANEL_DIR / f"{card}.json"
    p.write_text(json.dumps(data, indent=1) + "\n")
    return p


def card_notes(card: str) -> dict[str, list[str]]:
    """Identity/learned issues per picture. The NUC (nuc-*) is left out until it is calibrated; agreement still scores it."""
    notes: dict[str, list[str]] = {}
    for reviewer, e in _load(card).items():
        if reviewer.startswith("nuc-"):
            continue
        for view, a in entry(e)[1].items():
            for i in a["issues"]:
                if i["severity"] in HOLDING:
                    notes.setdefault(view, []).append(f"{PLAIN.get(reviewer, reviewer)}: {i['what']} ({i['where']})")
    return notes


def held_views(card: str) -> set[str]:
    return set(card_notes(card))


def _view_files(d: Path) -> dict[str, Path]:
    """{stem: picture} judged on a card: the manifest's "files" (never sheet-all, never compare pictures) when the folder
    has a manifest.json, else every image in the folder."""
    m = d / "manifest.json"
    paths = [d / f for f in json.loads(m.read_text())["files"]] if m.exists() else sorted(d.iterdir())
    out = {}
    for p in paths:
        if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and p.stem != "sheet-all":
            if p.stem in out:
                raise ValueError(f"two pictures share the name {p.stem}: {out[p.stem].name}, {p.name}")
            out[p.stem] = p
    return out


def measured_problems(d: Path) -> list[str]:
    """"view: note" for every problem the measured checks (tools.part_check parts, tools.finish_check finish) list in the
    checks.json beside the pictures."""
    p = d / "checks.json"
    data = json.loads(p.read_text()) if p.exists() else {}
    return [f"{s}: {n}" for s, f in _view_files(d).items()
            for k, e in data.items() if Path(k).name == f.name for n in [*(e.get("parts") or []), *(e.get("finish") or [])]]


def blind_copies(files: dict[str, Path]) -> dict[str, Path]:
    """Copies of the pictures in a fresh folder holding nothing else: one Read away from them is no card text."""
    BRIEFS.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=BRIEFS))
    return {s: Path(shutil.copy2(p, tmp / p.name)) for s, p in files.items()}


def card_facts(d: Path, files: dict[str, Path]) -> dict[str, list[str]]:
    """Measurement lines per stem from the checks.json beside the pictures: sheet_check's "numbers" and "notes" only,
    never the panel's notes."""
    p = d / "checks.json"
    data = json.loads(p.read_text()) if p.exists() else {}
    out = {}
    for stem, f in files.items():
        e = next((v for k, v in data.items() if Path(k).name == f.name), None)
        if e:
            out[stem] = [f"{k} {v}" for k, v in (e.get("numbers") or {}).items()] + list(e.get("notes") or [])
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pb = sub.add_parser("partbrief", help="a Hair/Clothes/Accessories brief; run with the qa venv (cuts the parts)")
    pb.add_argument("reviewer", choices=PART_REVIEWERS)
    pb.add_argument("target", help="WHO:OUTFIT")
    pb.add_argument("--views", required=True, type=Path)
    b = sub.add_parser("brief")
    b.add_argument("reviewer", choices=REVIEWERS)
    b.add_argument("target", help="WHO:OUTFIT")
    b.add_argument("--views", required=True, type=Path)
    b.add_argument("--facts", type=Path, help="JSON {view: [lines]}; default: checks.json beside the pictures")
    s = sub.add_parser("save")
    s.add_argument("card")
    s.add_argument("reviewer", choices=[*REVIEWERS, *PART_REVIEWERS, "retouch"])
    rb = sub.add_parser("retouchbrief", help="the Retouch inspector's brief for locally fixed spots")
    rb.add_argument("target", help="WHO:OUTFIT")
    rb.add_argument("--views", required=True, type=Path)
    rb.add_argument("--areas", required=True, type=Path, help='JSON {view: [[x0, y0, x1, y1], ...]} of the fixed spots')
    s.add_argument("answer_file", type=Path)
    s.add_argument("--sitting", type=int, choices=(1, 2, 3), default=1, help="which of the reviewer's three sittings")
    s.add_argument("--views", required=True, type=Path, help="the folder the brief was made from; names the pictures")
    n = sub.add_parser("notes")
    n.add_argument("card")
    n.add_argument("--card-dir", "--card", dest="card_dir", required=True, type=Path)
    for p in (pb, b, rb):
        p.add_argument("--anyway", metavar="REASON", help="write the brief although the measured check still lists problems")
    a = ap.parse_args(argv)
    # A full panel round costs eight reviewers; Tadamori's set 4 went out with the red lining already measured (2026-12-23).
    if a.cmd in ("partbrief", "brief", "retouchbrief") and not a.anyway and (probs := measured_problems(a.views)):
        sys.exit("the measured check still lists problems; fix them or pass --anyway REASON:\n" + "\n".join(probs))
    if a.cmd == "partbrief":
        from tools.inventory import expected_side, load
        from tools.parts import crop, cut
        from tools.sheet_check import VIEWS
        who, _, state = a.target.partition(":")
        rows = load(who, state)
        files = _view_files(a.views)
        if cannot := sorted(v for v in files if v not in VIEWS):  # save would reject every answer for the views left out
            sys.exit(f"the part cutter knows only {', '.join(VIEWS)}; it cannot cut: {', '.join(cannot)}")
        BRIEFS.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=BRIEFS))
        keys = list(dict.fromkeys(k for p in PART_REVIEWERS[a.reviewer] for k in SHOWN_IN[p]))
        crops, expect = {}, {}
        fj = a.views / "facing.json"  # known facings (one-canvas sheets): a hood behind a profile fools the head-box guess
        known = json.loads(fj.read_text()) if fj.exists() else {}
        for v, f in files.items():
            c = cut(f)
            c["facing"] = known.get(v) or c["facing"]
            crops[v] = {}
            for k in keys:
                out = tmp / f"{v}-{k}.png"
                crop(f, c["boxes"][k]).save(out)
                crops[v][k] = out
            expect[v] = {r.id: may_hide(v, expected_side(r.side, v, c["facing"]), c["facing"]) for r in rows}
        ref = load_designs()[who].main_reference
        print(part_brief(a.reviewer, who, state, crops, rows, expect, Path(ref) if ref else None))
    elif a.cmd == "retouchbrief":
        BRIEFS.mkdir(parents=True, exist_ok=True)
        files = blind_copies(_view_files(a.views))
        areas = json.loads(a.areas.read_text())
        print(retouch_brief(load_designs()[a.target.partition(":")[0]].name, {v: files[v] for v in areas}, areas,
                            Path(tempfile.mkdtemp(dir=BRIEFS))))
    elif a.cmd == "brief":
        who, _, state = a.target.partition(":")
        files = _view_files(a.views)
        facts = json.loads(a.facts.read_text()) if a.facts else card_facts(a.views, files)
        sides, fj = None, a.views / "facing.json"
        if fj.exists():  # shortcut: facing.json only; the part briefs' head-box guess is not run here
            from tools.inventory import load
            try:
                sides = view_sides(load(who, state), files, json.loads(fj.read_text()))
            except FileNotFoundError:
                pass
        print(brief(a.reviewer, who, state, blind_copies(files), facts, where=sides))
    elif a.cmd == "save":
        try:
            views = list(_view_files(a.views))
            answer = parse_answer(a.answer_file.read_text(), None if a.reviewer == "retouch" else views)
            if unknown := [v for v in answer if v not in views]:  # retouch answers only the views it was shown
                raise ValueError(f"unknown views: {', '.join(unknown)}")
            hashes = {v: hashlib.sha1(f.read_bytes()).hexdigest()[:12] for v, f in _view_files(a.views).items()}
            print(save(a.card, a.reviewer, answer, a.sitting, hashes))
        except ValueError as e:
            sys.exit(f"rejected, nothing stored: {e}")
    else:
        from tools.sheet_check import merge_card_checks
        notes = card_notes(a.card)  # replaces the whole "panel" list per picture: a retake's passes clear old complaints
        files = _view_files(a.card_dir)
        merge_card_checks(a.card_dir / "checks.json", {f.name: {"panel": notes.get(s) or None} for s, f in files.items()})
        print(f"{sum(s in notes for s in files)} card files got panel notes")
    if a.cmd in ("partbrief", "brief", "retouchbrief"):
        where.note(a.target.partition(":")[0], "Checking", "blind reviewers", "reviewing the sheet")


if __name__ == "__main__":
    main()
