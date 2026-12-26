"""Gate office: the clerk work of a full gate (7 roles x 3 sittings), so a round is two commands.

  briefs WHO:OUTFIT --views DIR --round NAME   write every role's brief and dispatch.txt (one reviewer prompt a line)
  tally  WHO:OUTFIT --views DIR --round NAME   save the answers not saved yet, then print what the gate holds

The rule lives in tools.review_panel (_combine): a view holds when two of three sittings hold it, or one sitting raises
an identity issue. Run with the main venv; part briefs run with the qa venv on their own."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from tools import review_panel

ROLES = ("model", "continuity", "style", "colour")
PART_ROLES = tuple(review_panel.PART_REVIEWERS)
QA_PY = Path.home() / ".cache/nightwire-qa/bin/python"
PROMPT = ("You are one blind reviewer on an art studio's review panel. Read your brief and follow it exactly: {b}/{r}.md . "
          "Look at every picture it lists with the Read tool, at full size. Answer for every view the brief lists, none "
          "skipped. Do not read any other file, do not edit anything except your answer file, do not dispatch subagents. "
          "Write your answer, exactly in the JSON shape the brief asks for, to {b}/{r}.s{s}.answer.json and return only "
          "that JSON.")


def briefs(target: str, views: Path, folder: Path, roles=ROLES + PART_ROLES) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    for r in roles:
        part = r in PART_ROLES
        cmd = [str(QA_PY if part else sys.executable), "-m", "tools.review_panel", "partbrief" if part else "brief",
               r, target, "--views", str(views)]
        (folder / f"{r}.md").write_text(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout)
    lines = [f"{r} s{s}\t" + PROMPT.format(b=folder, r=r, s=s) for r in roles for s in (1, 2, 3)]
    (folder / "dispatch.txt").write_text("\n".join(lines) + "\n")
    return lines


def tally(target: str, views: Path, folder: Path) -> tuple[list[str], dict[str, list[str]]]:
    """Saves new answers (marker .saved-ROLE-S beside them); returns (missing sittings, held notes per view)."""
    missing = []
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
    a = ap.parse_args(argv)
    folder = review_panel.BRIEFS / a.round
    if a.cmd == "briefs":
        lines = briefs(a.target, a.views, folder, tuple(a.roles) if a.roles else ROLES + PART_ROLES)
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
