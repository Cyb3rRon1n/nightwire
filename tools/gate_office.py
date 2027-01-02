"""Gate office: the clerk work of a full gate (7 roles x 3 sittings), so a round is two commands.

  briefs WHO:OUTFIT --views DIR --round NAME   write every role's brief and dispatch.txt (one reviewer prompt a line)
  tally  WHO:OUTFIT --views DIR --round NAME   save the answers not saved yet, then print what the gate holds

The rule lives in tools.review_panel (_combine): a view holds when two of three sittings hold it, or one sitting raises
an identity issue. Run with the main venv; part briefs run with the qa venv on their own.

Frozen verdicts (research round 1, proposal 1): a view whose picture is byte-identical to the one a role judged in all
three of its stored sittings is not judged again by that role; its three old answers are merged back in at tally. Style
always sees every view (it judges the set as a whole). A rerun of an unchanged view only adds noise: 35 cells at a 10%
false-hold rate give about a 63% chance of one false 2-of-3 hold per full rerun."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

from tools import review_panel

ROLES = ("model", "continuity", "style", "colour", "figure")
PART_ROLES = tuple(review_panel.PART_REVIEWERS)
QA_PY = Path.home() / ".cache/nightwire-qa/bin/python"
PROMPT = ("You are one blind reviewer on an art studio's review panel. Read your brief and follow it exactly: {b}/{r}.md . "
          "Look at every picture it lists with the Read tool, at full size. Answer for every view the brief lists, none "
          "skipped. Do not read any other file, do not edit anything except your answer file, do not dispatch subagents. "
          "Write your answer, exactly in the JSON shape the brief asks for, to {b}/{r}.s{s}.answer.json and return only "
          "that JSON.")


def _sha(f: Path) -> str:
    return hashlib.sha1(f.read_bytes()).hexdigest()[:12]


def _stored(card: str, role: str) -> list[tuple[dict, dict]]:
    """[(answer, hashes)] of the role's stored sittings, in order."""
    e = review_panel._load(card).get(role)
    if not e or not isinstance(e.get("answer"), dict):
        return []
    return [(x["answer"], x.get("hashes") or {}) for x in (e, *(e.get("more") or {}).values())]


def frozen(card: str, role: str, files: dict[str, Path]) -> dict[str, list[dict]]:
    """{view: [answer of sitting 1, 2, 3]} for views this role already judged three times on this very picture."""
    if role == "style":
        return {}
    got = _stored(card, role)
    if len(got) < 3:
        return {}
    return {v: [a[v] for a, _ in got] for v, f in files.items() if all(h.get(v) == _sha(f) and v in a for a, h in got)}


def _subset(views: Path, keep: list[str], folder: Path) -> Path:
    """A views folder holding only the pictures still to judge, plus the side files briefs read."""
    d = Path(tempfile.mkdtemp(dir=folder, prefix="views-"))
    files = review_panel._view_files(views)
    for v in keep:
        (d / files[v].name).symlink_to(files[v].resolve())
    for side in ("checks.json", "facing.json"):
        if (views / side).exists():
            shutil.copy(views / side, d / side)
    return d


def briefs(target: str, views: Path, folder: Path, roles=ROLES + PART_ROLES, rejudge=()) -> list[str]:
    """rejudge: roles whose brief changed since their stored verdicts (new facts, new words): nothing frozen for them."""
    folder.mkdir(parents=True, exist_ok=True)
    files = review_panel._view_files(views)
    froze, sent = {}, []
    for r in roles:
        f = {} if r in rejudge else frozen(target, r, files)
        keep = [v for v in files if v not in f]
        if not keep:
            froze[r] = {v: a for v, a in f.items()}
            continue
        if f:
            froze[r] = f
        part = r in PART_ROLES
        cmd = [str(QA_PY if part else sys.executable), "-m", "tools.review_panel", "partbrief" if part else "brief",
               r, target, "--views", str(_subset(views, keep, folder) if f else views)]
        (folder / f"{r}.md").write_text(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout)
        sent.append(r)
    (folder / "frozen.json").write_text(json.dumps(froze, indent=1) + "\n")
    lines = [f"{r} s{s}\t" + PROMPT.format(b=folder, r=r, s=s) for r in sent for s in (1, 2, 3)]
    (folder / "dispatch.txt").write_text("\n".join(lines) + "\n")
    return lines


def tally(target: str, views: Path, folder: Path) -> tuple[list[str], dict[str, list[str]]]:
    """Saves new answers (marker .saved-ROLE-S beside them), frozen views merged back in; returns (missing sittings,
    held notes per view). Roles with every view frozen keep their stored entry untouched."""
    missing = []
    fz = folder / "frozen.json"
    froze = json.loads(fz.read_text()) if fz.exists() else {}
    roles = sorted({p.name.split(".")[0] for p in folder.glob("*.md")})
    for r in roles:
        for s in (1, 2, 3):
            ans, mark = folder / f"{r}.s{s}.answer.json", folder / f".saved-{r}-{s}"
            if not ans.exists():
                missing.append(f"{r} s{s}")
            elif not mark.exists():
                if s > 1 and not (folder / f".saved-{r}-1").exists():
                    missing.append(f"{r} s{s} (waits for s1)")
                    continue
                if r in froze:
                    answer = review_panel.parse_answer(ans.read_text(), None)
                    merged = folder / f".{r}.s{s}.merged.json"
                    merged.write_text(json.dumps({**{v: a[s - 1] for v, a in froze[r].items()}, **answer}))
                    ans = merged
                subprocess.run([sys.executable, "-m", "tools.review_panel", "save", target, r, str(ans),
                                "--views", str(views), "--sitting", str(s)], check=True, capture_output=True, text=True)
                mark.touch()
    return missing, review_panel.card_notes(target)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("briefs", "tally"))
    ap.add_argument("target", help="WHO:OUTFIT")
    ap.add_argument("--views", required=True, type=Path)
    ap.add_argument("--round", required=True, help="brief folder name under the qa briefs folder, e.g. ide-head-1")
    ap.add_argument("--roles", nargs="*", help="only these roles (default: all seven)")
    ap.add_argument("--rejudge", nargs="*", default=[], help="roles whose brief changed: judge every view again")
    a = ap.parse_args(argv)
    folder = review_panel.BRIEFS / a.round
    if a.cmd == "briefs":
        lines = briefs(a.target, a.views, folder, tuple(a.roles) if a.roles else ROLES + PART_ROLES, a.rejudge)
        froze = json.loads((folder / "frozen.json").read_text())
        for r, f in froze.items():
            print(f"frozen {r}: {', '.join(f)}")
        print(f"{len(lines)} sittings -> {folder / 'dispatch.txt'}")
        return
    missing, held = tally(a.target, a.views, folder)
    if missing:
        print("waiting on: " + ", ".join(missing))
    for v, notes in sorted(held.items()):
        print(f"HELD {v}:\n  " + "\n  ".join(notes))
    if not missing:
        print("GATE PASSES" if not held else f"GATE HOLDS {len(held)} view(s)")


if __name__ == "__main__":
    main()
