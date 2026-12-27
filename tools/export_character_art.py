"""Write the play screen's NPC portraits into narrator/worlds/character_art/.

    python -m tools.export_character_art

Per approved character, from the signature outfit if its sheets are checked, else the first checked one in file order:
- <slug>.jpg: the 256px line icon, from that state's portrait.png
- <slug>/<mood>.jpg: six stage portraits (neutral, smile, angry, surprised, sad, smirk) cut from its expressions.png;
  the narrator gives each line a mood and the play screen shows that face (stage portraits, 2026-12-02)
A character with no checked state keeps whatever was exported before. Needs Pillow (the design extra). The server
serves them at /character-art/, and frontend/src/lib/nightwire/npcPalettes.ts (tools/export_npc_palettes.py) maps
names to slugs.
"""
import io
import shutil
import tomllib
from pathlib import Path

from PIL import Image

from narrator.design_sheets import AI_EXPRESSIONS, EXPRESSIONS
from narrator.designs import MOODS, parse_expression

ART_DIR = Path(__file__).resolve().parents[1] / "narrator" / "worlds" / "character_art"
FACE = 384
# An android's sheet shows restraint instead of full moods (design_sheets.AI_EXPRESSIONS): the nearest face each.
_ANDROID = {"neutral": "Neutral", "smile": "Polite", "angry": "Attentive", "surprised": "Confused", "sad": "Almost sad",
            "smirk": "Polite"}
_HUMAN = {m: label for m, (label, _) in zip(MOODS, EXPRESSIONS)}


def faces(sheet_png: bytes, d: dict) -> dict[str, bytes]:
    """The six mood crops (FACE px JPG) from a 3-column expression sheet, label band cut off. `d` is the design dict:
    its own `expressions` say which panel shows each mood, else the shared lists above."""
    sheet = Image.open(io.BytesIO(sheet_png)).convert("RGB")
    own = {}
    for entry in d.get("expressions", []):
        moods, label, _ = parse_expression(entry)
        own.update({m: label for m in moods})
    android = "android" in d.get("tags", "")
    labels = [e[1] for e in map(parse_expression, d["expressions"])] if own else [label for label, _ in (AI_EXPRESSIONS if android else EXPRESSIONS)]
    w, h = sheet.width // 3, sheet.height // -(-len(labels) // 3)
    top = 12 + max(18, h // 24) + 10  # below expression_grid's label (drawn at y+12, font max(18, h//24), stroke 3)
    side = h - top
    out = {}
    for mood in MOODS:
        i = labels.index(own[mood] if own else (_ANDROID if android else _HUMAN)[mood])
        x, y = (i % 3) * w + (w - side) // 2, (i // 3) * h + top
        buf = io.BytesIO()
        sheet.crop((x, y, x + side, y + side)).resize((FACE, FACE), Image.LANCZOS).save(buf, "JPEG", quality=85, optimize=True)
        out[mood] = buf.getvalue()
    return out


def _checked(slug: str, state: str, folder: Path) -> bool:
    from tools.review.producers import sheet_set_id
    mark = folder / "checked"
    return mark.exists() and mark.read_text().strip() == sheet_set_id(slug, state, folder)


def export(designs_dir: Path, design_data: Path, art_dir: Path, is_checked=_checked, fresh_only: bool = False,
           backup: Path | None = None) -> dict[str, str]:
    """{slug: state used} for every approved character exported. fresh_only: only characters whose fresh set passed
    (fresh.json); the others keep their earlier export. backup: the earlier export of each character goes there first."""
    done = {}
    for toml in sorted(designs_dir.glob("*.toml")):
        d = tomllib.loads(toml.read_text())
        if d.get("kind") != "character" or d.get("status") != "approved":
            continue
        slug = toml.stem
        if fresh_only and not (design_data / slug / "fresh.json").exists():
            continue
        for state in sorted(d.get("wardrobe", {}), key=lambda s: s != "signature"):  # the signature look first, then file order
            folder = design_data / slug / "wardrobe" / state
            if (folder / "expressions.png").exists() and (folder / "portrait.png").exists() and is_checked(slug, state, folder):
                break
        else:
            continue
        if backup and (art_dir / f"{slug}.jpg").exists():
            (backup / slug).mkdir(parents=True, exist_ok=True)
            shutil.copy2(art_dir / f"{slug}.jpg", backup / f"{slug}.jpg")
            shutil.copytree(art_dir / slug, backup / slug, dirs_exist_ok=True)
        (art_dir / slug).mkdir(parents=True, exist_ok=True)
        Image.open(folder / "portrait.png").convert("RGB").resize((256, 256), Image.LANCZOS).save(
            art_dir / f"{slug}.jpg", quality=85, optimize=True)
        for mood, jpg in faces((folder / "expressions.png").read_bytes(), d).items():
            (art_dir / slug / f"{mood}.jpg").write_bytes(jpg)
        done[slug] = state
    return done


def main() -> None:
    """Delivery (owner 2026-12-27): after the owner keeps a character card, its new portrait and faces go to the game.
    Only fresh-start characters; the earlier export is backed up to design-data/lab-archive/<date>-game-art/."""
    import datetime as dt
    backup = Path("design-data/lab-archive") / f"{dt.date.today().isoformat()}-game-art"
    for slug, state in export(Path("narrator/worlds/designs"), Path("design-data"), ART_DIR, fresh_only=True, backup=backup).items():
        print(slug, state)
    print(f"earlier pictures backed up to {backup}")


if __name__ == "__main__":
    main()
