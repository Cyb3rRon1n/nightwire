"""Review panel: one blind brief per reviewer, answer checks, and card notes from the answers.

    python -m tools.review_panel brief continuity captain-ide:work --views DIR
    python -m tools.review_panel save CARD continuity answer.json
    python -m tools.review_panel notes CARD --card DIR

A brief holds only what that reviewer may see: never the lead artist's lean, notes or method, a card's judge/next, or
another reviewer's answer; the CLI brief points at copies of the pictures, never into the card folder. Pictures are keyed
by file stem ("signature-front", "Neutral"). Answers are `{stem: {"ok": bool, "issues": [{"what", "where", "severity"}]}}`,
stored per card as `{reviewer: {"at": time, "answer": answer}}` (older files: `{reviewer: answer}`).
"""

import argparse
import datetime as dt
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from narrator.designs import load_designs, parse_expression
from tools.image_gate import required_for

ROOT = Path(__file__).resolve().parent.parent
PANEL_DIR = ROOT / "design-data" / "review" / "panel"
BRIEFS = Path.home() / ".cache/nightwire-qa/briefs"  # picture copies a brief points at, away from the card's other files
PIER = ROOT / "design-data/lab-archive/2026-11-06/world-page/ed-hachi-92-full.jpg"
SEVERITIES = ("identity", "learned", "cosmetic")
HOLDING = ("identity", "learned")  # cosmetic is never a note or a hold
PLAIN = {"layout": "Layout", "model": "Model", "colour": "Colour", "continuity": "Continuity", "acting": "Acting", "style": "Style"}

REVIEWERS = {
    "layout": {"asks": "full body head to toe, one figure, right view angle, start image portrait 2:3, same height",
               "sees": ["views", "reference"]},
    "model": {"asks": "same face, age, gender, build, hair shape as the reference; nothing grown or lost; "
                      "the head and face shape the same in every view; a back view shows no cheek or face",
              "sees": ["views", "reference", "identity"]},
    "colour": {"asks": "each named colour present at neutral reading, no forbidden colour (white shirt not blue)",
               "sees": ["views", "colours"]},
    "continuity": {"asks": "every locked detail in every view where it should show, on the correct side; "
                           "no invented extras (text, lights, props); a sheet holds no props at all (no cigarette, "
                           "drink or phone: props are added per scene); hair, skin and clothes colours the same in every view",
                   "sees": ["views", "locked", "sides"]},
    "acting": {"asks": "each panel matches its named expression and the character's tell; no `never` face",
               "sees": ["views", "expressions"]},
    "style": {"asks": "same line weight, shading and light as the pier artist; every picture of this set drawn by the "
                      "same hand as its siblings (face construction, line, colouring): name the one that stands out",
              "sees": ["views", "pier"]},
}

FORMAT = """Answer with JSON only, in a ```json block, one entry per picture named above:
{"<view>": {"ok": true or false, "issues": [{"what": "...", "where": "...", "severity": "identity" | "learned" | "cosmetic"}]}}
Severity: identity = changes who the character is; learned = would teach an image model something wrong;
cosmetic = small difference that does not matter. The owner's rule: earrings and their colour, which hand holds a
cigarette or prop, small hair differences or colours that change with the angle or light, and embroidery are cosmetic
in a scene. On a character sheet (owner 2026-12-22) the views teach every future picture: any prop, a colour that
differs between views, a head or face shape that differs between views, or a cheek seen from behind is learned.
Say ok true with an empty issues list when a picture passes. Judge only what you were asked."""


def _abs(p) -> str:
    p = Path(p)
    return str(p if p.is_absolute() else ROOT / p)


def _sides(d) -> list[str]:
    lines = [*d.identity, *d.look_logic]
    return [x for x in lines if re.search(r"\b(left|right)\b", x, re.I)]


def _locked(d) -> list[str]:
    return [x for x in d.look_logic if "locked" in x.lower()]


def _label(stem: str) -> str:
    from tools.sheet_check import view_of_or_none
    v = view_of_or_none(Path(stem))
    return f"{stem} ({v} view)" if v and v != stem else stem


def brief(reviewer: str, who: str, state: str, views: dict[str, Path], facts: dict[str, list[str]], attached: bool = False) -> str:
    """`attached`: the pictures go with the message (the NUC), so no paths and no Read tool."""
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
    if "identity" in sees:
        out += ["", "Identity (stays the same in every outfit):", *[f"- {x}" for x in d.identity]]
        out += ["Required: " + ", ".join(required_for(d, state))]
    if "colours" in sees:
        w = d.wardrobe.get(state)
        out += ["", "Colour words: " + (d.appearance or d.tags) + (", " + w.tags if w else ""),
                "Forbidden colours and things: " + (d.negative or "none listed")]
    if "locked" in sees:
        out += ["", "Locked details (must show wherever that part of the body is visible):",
                *[f"- {x}" for x in _locked(d) or ["none listed"]]]
    if "sides" in sees:
        out += ["", "One-sided details and their side (check the side exactly; remember a back view flips what you see):",
                *[f"- {x}" for x in _sides(d) or ["none listed"]]]
    if "expressions" in sees:
        out += ["", f"The character's tell: {d.expression_tell or 'none recorded'}", "Their expression set:"]
        out += [f"- {label}: {words}" for _, label, words in map(parse_expression, d.expressions)] or ["- shared set"]
        out += ["Never (a panel showing any of these fails): " + (", ".join(d.expression_never) or "none listed")]
    if facts:
        out += ["", "Measurements (facts from a measuring tool; say so if you disagree with one):"]
        out += [f"- {v}: " + "; ".join(lines) for v, lines in facts.items()]
    return "\n".join(out + ["", FORMAT])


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


def entry(e: dict) -> tuple[str, dict]:
    """(at, answer) of one stored reviewer entry; the old flat shape {view: answer} has no time ("")."""
    return (e["at"], e["answer"]) if isinstance(e.get("answer"), dict) and "at" in e else ("", e)


def save(card: str, reviewer: str, answer: dict) -> Path:
    PANEL_DIR.mkdir(parents=True, exist_ok=True)
    data = _load(card)
    data[reviewer] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "answer": answer}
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
    b = sub.add_parser("brief")
    b.add_argument("reviewer", choices=REVIEWERS)
    b.add_argument("target", help="WHO:OUTFIT")
    b.add_argument("--views", required=True, type=Path)
    b.add_argument("--facts", type=Path, help="JSON {view: [lines]}; default: checks.json beside the pictures")
    s = sub.add_parser("save")
    s.add_argument("card")
    s.add_argument("reviewer", choices=REVIEWERS)
    s.add_argument("answer_file", type=Path)
    s.add_argument("--views", required=True, type=Path, help="the folder the brief was made from; names the pictures")
    n = sub.add_parser("notes")
    n.add_argument("card")
    n.add_argument("--card-dir", "--card", dest="card_dir", required=True, type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "brief":
        who, _, state = a.target.partition(":")
        files = _view_files(a.views)
        facts = json.loads(a.facts.read_text()) if a.facts else card_facts(a.views, files)
        print(brief(a.reviewer, who, state, blind_copies(files), facts))
    elif a.cmd == "save":
        try:
            answer = parse_answer(a.answer_file.read_text(), list(_view_files(a.views)))
        except ValueError as e:
            sys.exit(f"rejected, nothing stored: {e}")
        print(save(a.card, a.reviewer, answer))
    else:
        from tools.sheet_check import merge_card_checks
        notes = card_notes(a.card)  # replaces the whole "panel" list per picture: a retake's passes clear old complaints
        files = _view_files(a.card_dir)
        merge_card_checks(a.card_dir / "checks.json", {f.name: {"panel": notes.get(s) or None} for s, f in files.items()})
        print(f"{sum(s in notes for s in files)} card files got panel notes")


if __name__ == "__main__":
    main()
