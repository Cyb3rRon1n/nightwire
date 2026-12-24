"""Where each character is right now (owner: a "currently at" tag): design-data/<slug>/where.json,
{"dept", "who", "what", "at"}. Shown on the Cast page and in studio.json.

    python -m tools.review where SLUG DEPT WHO [WHAT]
"""

import datetime as dt
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Design = lead artist (detail list, front, fixes); Drawing = graphics card; Checking = measured check and blind
# reviewers; Gate; You = waiting for the owner's decision.
DEPTS = ("Design", "Drawing", "Checking", "Gate", "You")


def design_dir() -> Path:
    return Path(os.environ.get("NIGHTWIRE_DESIGN_DIR") or ROOT / "design-data")


def write(slug: str, dept: str, who: str, what: str = "", dd: Path | None = None) -> Path:
    if dept not in DEPTS:
        raise ValueError(f"department must be one of {', '.join(DEPTS)}, got {dept!r}")
    folder = (dd or design_dir()) / slug
    if Path(slug).name != slug or not folder.is_dir():
        raise ValueError(f"no character folder: {folder}")
    p = folder / "where.json"
    p.write_text(json.dumps({"dept": dept, "who": who, "what": what,
                             "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}) + "\n")
    return p


def note(slug: str, dept: str, who: str, what: str, dd: Path | None = None) -> None:
    """The automatic write: best effort, a tag must never break the command that sets it."""
    try:
        write(slug, dept, who, what, dd)
    except (OSError, ValueError):
        pass


def read(folder: Path) -> dict | None:
    try:
        d = json.loads((folder / "where.json").read_text())
        return {k: str(d.get(k) or "") for k in ("dept", "who", "what", "at")} if d["dept"] and d["who"] else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
