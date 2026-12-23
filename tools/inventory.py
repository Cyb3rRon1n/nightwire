"""The model-sheet keeper's list: every detail of one character's outfit, with its side in the character's own terms.

design-data/<slug>/inventory/<state>.json  {"rows": [{"id", "part", "item", "side", "colour", "source", "absent"}]}
Every checker works from this list (spec 2026-12-22-studio-departments); every detail the owner catches becomes a row.
Sides are the character's own (right, left, both, centre); `expected_side` turns one into what a view should show, so
no reviewer has to work out left and right (VLMs score near chance on it).
"""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parent.parent / "design-data"
PARTS = ("hair", "face", "top", "bottom", "feet", "hands", "accessory")
SIDES = ("right", "left", "both", "centre")
PROFILES = ("side",)


@dataclass(frozen=True)
class Row:
    id: str
    part: str
    item: str
    side: str
    colour: str | None
    source: str
    absent: bool = False  # must NOT appear in this outfit (an item from another outfit, a prop): an extra is a fail


def _file(slug: str, state: str, root: Path) -> Path:
    return root / slug / "inventory" / f"{state}.json"


def load(slug: str, state: str, root: Path = DESIGN_DIR) -> list[Row]:
    rows = [Row(**r) for r in json.loads(_file(slug, state, root).read_text())["rows"]]
    for r in rows:
        if r.part not in PARTS or r.side not in SIDES:
            raise ValueError(f"inventory row {r.id}: part {r.part!r} or side {r.side!r} unknown")
    return rows


def save(slug: str, state: str, rows: list[Row], root: Path = DESIGN_DIR) -> Path:
    f = _file(slug, state, root)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"rows": [asdict(r) for r in rows]}, indent=1, ensure_ascii=False) + "\n")
    return f


# Words a reviewer turns into a guess: Tadamori's "round" crests are oval in his main picture and his "extremely pale"
# skin measured the same as the main picture's warm beige; both rows held a whole panel round (2026-12-23).
LOOSE = ("extremely", "very", "slightly", "somewhat", "quite", "pale", "round")


def lint(rows: list[Row]) -> list[str]:
    """"id: words" for each present row that leans on a loose word without its source saying it was measured or
    checked against the main picture. "main reference" alone is not enough: both rows that failed said that."""
    out = []
    for r in rows:
        src = r.source.lower()
        if r.absent or "measured" in src or "checked" in src:
            continue
        if hits := [w for w in LOOSE if w in r.item.lower().replace(",", " ").split()]:
            out.append(f"{r.id}: {', '.join(hits)}")
    return out


def expected_side(side: str, view: str, facing: str | None = None) -> str | None:
    """What `view` should show of a detail on the character's `side`.
    Front and tqf face the camera, so the character's right is image-left; back and tqb flip that. A profile facing
    image-left shows the character's LEFT side (turning the nose to image-left swings the right shoulder away), so a
    profile answers "visible" or "hidden", and None when the facing is unknown."""
    if side == "centre":
        return None
    if view in PROFILES:
        if facing not in ("image-left", "image-right"):
            return None
        shown = "left" if facing == "image-left" else "right"
        return "visible" if side in ("both", shown) else "hidden"
    if side == "both":
        return "both"
    front = view in ("front", "tqf")
    return "image-left" if (side == "right") == front else "image-right"
