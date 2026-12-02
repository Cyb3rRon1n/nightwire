"""Add the cast members the owner kept on "New in the game" cards to the world bible.

    python -m tools.apply_npcs [--proposed narrator/worlds/proposed_npcs.toml] [--world narrator/worlds/kuroshio.toml]

Kept npc-- cards (tools/review/producers.py npc_proposals) become [[npc]] entries in kuroshio.toml; the world is
re-validated and the file restored if it no longer loads. Their designs' source becomes npc:Name. Review the diff, commit, and redeploy the game server.
"""
import argparse
import tomllib
from pathlib import Path

from narrator.designs import DESIGNS_DIR, _toml_value
from narrator.world import _KUROSHIO_PATH, _normalize, load_world
from tools.review.producers import PROPOSED_NPCS, npc_id


def kept_npcs(proposed: Path, verdicts: dict[str, dict]) -> list[dict]:
    return [e for e in tomllib.loads(proposed.read_text()).get("npc", [])
            if (verdicts.get(npc_id(e["name"], e["card"])) or {}).get("verdict") == "keep"]


def append_npcs(world_path: Path, entries: list[dict]) -> list[str]:
    before = world_path.read_text()
    known = {_normalize(n.name) for n in load_world(world_path).npcs}
    text, added = before, []
    for e in entries:
        if _normalize(e["name"]) in known:
            continue
        aliases = ", ".join(_toml_value(a) for a in e.get("aliases", []))
        home = f"home = {_toml_value(e['home'])}\n" if e.get("home") else ""
        text += f"\n[[npc]]\nname = {_toml_value(e['name'])}\naliases = [{aliases}]\n{home}card = {_toml_value(e['card'])}\n"
        added.append(e["name"])
    world_path.write_text(text)
    try:
        load_world(world_path)
    except ValueError:
        world_path.write_text(before)
        raise
    return added


def mark_designs_npc(designs_dir: Path, names: list[str]) -> list[str]:
    """A cast member now in the world: their design's source goes from "new:Name" to "npc:Name", so the game uses it."""
    changed = []
    for name in names:
        for f in sorted(designs_dir.glob("*.toml")):
            text = f.read_text()
            old = f"source = {_toml_value('new:' + name)}"
            if old in text:
                f.write_text(text.replace(old, f"source = {_toml_value('npc:' + name)}", 1))
                changed.append(f.name)
    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--proposed", type=Path, default=PROPOSED_NPCS)
    ap.add_argument("--world", type=Path, default=_KUROSHIO_PATH)
    a = ap.parse_args(argv)
    from tools.shorts.__main__ import _images_or_warn
    added = append_npcs(a.world, kept_npcs(a.proposed, _images_or_warn()))
    print(f"added {len(added)} NPC(s): {', '.join(added) or 'none'}")
    in_world = [n.name for n in load_world(a.world).npcs]
    print(f"designs now npc: {', '.join(mark_designs_npc(DESIGNS_DIR, in_world)) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
