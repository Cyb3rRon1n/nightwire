"""Write the lore the owner kept into the world bible (spec 2026-12-01-proposed-canon-lorebook).

    python -m tools.apply_lore [--sessions design-data/sessions] [--world narrator/worlds/kuroshio.toml]

Each kept lore-- card (tools/review/producers.py lore) becomes a [[lore]] entry with source = "play". Rejected and
fix cards are left alone: a rejected fact stays in its own session. Review the diff and commit it.
"""

import argparse
from pathlib import Path

from narrator.designs import _toml_value
from narrator.world import _KUROSHIO_PATH, _normalize, load_world


def kept_lore(sessions: Path, verdicts: dict[str, dict]) -> list[tuple[str, str]]:
    from tools.review.producers import lore
    items = lore({"sessions_dir": sessions})
    return [tuple(i.context.split("\n", 1)[0].split(": ", 1)) for i in items
            if (verdicts.get(i.id) or {}).get("verdict") == "keep"]


def append_lore(world_path: Path, facts: list[tuple[str, str]]) -> list[str]:
    """Appends the new ones and checks the world still loads (restoring the file if not). Returns the names added."""
    before = world_path.read_text()
    w = load_world(world_path)
    known = {_normalize(k) for e in w.districts + w.places + w.factions + w.npcs + w.lore for k in (e.name, *e.aliases)}
    added, text = [], before
    for name, fact in facts:
        if _normalize(name) in known:
            continue
        known.add(_normalize(name))
        card = f"{name}: {fact}"
        text += (f"\n[[lore]]\nname = {_toml_value(name)}\naliases = []\nsource = \"play\"\n"
                 f"card = {_toml_value(card)}\n")
        added.append(name)
    world_path.write_text(text)
    try:
        load_world(world_path)
    except ValueError:
        world_path.write_text(before)
        raise
    return added


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sessions", type=Path, default=Path("design-data/sessions"))
    ap.add_argument("--world", type=Path, default=_KUROSHIO_PATH)
    a = ap.parse_args(argv)
    from tools.shorts.__main__ import _images_or_warn
    added = append_lore(a.world, kept_lore(a.sessions, _images_or_warn()))
    print(f"added {len(added)} lore entr{'y' if len(added) == 1 else 'ies'}: {', '.join(added) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
