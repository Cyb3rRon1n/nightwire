"""Install an outfit's kept five-view sheet (step 7 of docs/character-pipeline.md), backing up what it replaces.

    python -m tools.install_sheet WHO OUTFIT FRONT TQF SIDE TQB BACK [--day YYYY-MM-DD]

Writes design-data/WHO/wardrobe/OUTFIT/: turnaround.png (front, side, back in three equal panels), views/three-quarter-
{front,back}.png + views.png, angles/{side,back}.png, sheet/{front,tqf,side,tqb,back}.png (full size, what training
reads), and `checked`. The old files go to before/DAY/ first; it refuses if that backup already exists.
Portrait, expressions and head angles are not part of this sheet: they stay, and lora_data leaves them out of training
for a design with a main_reference until they are redrawn from it.
"""

import argparse
import datetime
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, ".")
from narrator.design_sheets import join_strip  # noqa: E402
from tools.review.producers import SET_ORDER, sheet_set_id  # noqa: E402

PANEL = (1216, 2496)   # one turnaround figure, as the existing sheets
VIEW = (832, 1216)     # views/ singles
ANGLE = (832, 1248)    # angles/ singles
NAMES = ("front", "tqf", "side", "tqb", "back")
REPLACED = ("turnaround.png", "views.png", "checked", "views", "angles", "sheet")


def fit(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Centre-crop to the target's shape (the figure stands in the middle), then resize."""
    w, h = size
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def install(who: str, outfit: str, views: dict[str, Path], day: str, root: Path = Path("design-data")) -> Path:
    F = root / who / "wardrobe" / outfit
    B = F / "before" / day
    if B.exists():
        raise SystemExit(f"{B} exists: one install per day, move it aside first")
    B.mkdir(parents=True)
    for name in REPLACED:
        if (F / name).is_dir():
            shutil.copytree(F / name, B / name)
        elif (F / name).exists():
            shutil.copy2(F / name, B / name)
    im = {k: Image.open(p).convert("RGB") for k, p in views.items()}
    turn = Image.new("RGB", (PANEL[0] * 3, PANEL[1]))
    for i, k in enumerate(("front", "side", "back")):
        turn.paste(fit(im[k], PANEL), (i * PANEL[0], 0))
    turn.save(F / "turnaround.png")
    for d in ("views", "angles", "sheet"):
        (F / d).mkdir(exist_ok=True)
    for k, label in (("tqf", "three-quarter-front"), ("tqb", "three-quarter-back")):
        fit(im[k], VIEW).save(F / "views" / f"{label}.png")
    (F / "views.png").write_bytes(join_strip([(F / "views" / f"three-quarter-{x}.png").read_bytes() for x in ("front", "back")]))
    for k in ("side", "back"):
        fit(im[k], ANGLE).save(F / "angles" / f"{k}.png")
    for k in NAMES:
        im[k].save(F / "sheet" / f"{k}.png")
    if all((F / f"{s}.png").exists() for s in SET_ORDER):
        (F / "checked").write_text(sheet_set_id(who, outfit, F))
    return F


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("who"); ap.add_argument("outfit")
    ap.add_argument("views", nargs=5, type=Path, metavar="VIEW", help="front tqf side tqb back")
    ap.add_argument("--day", default=datetime.date.today().isoformat())
    a = ap.parse_args(argv)
    print(install(a.who, a.outfit, dict(zip(NAMES, a.views)), a.day))
    return 0


if __name__ == "__main__":
    sys.exit(main())
