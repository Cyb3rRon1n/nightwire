"""The starter wardrobe players pick from in the creator: items, palettes, looks, role pieces, wear.
Standard library only (the creator runs in a bare python:3.12-alpine) and no tools.* imports: tools/character_answers
imports this module. Spec: docs/superpowers/specs/2026-12-02-player-character-prep-design.md section 1."""

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ruleset.lifepaths import LIFEPATHS
from ruleset.roles import ROLES

SLOTS = ("head", "outer", "top", "bottom", "onepiece", "legwear", "footwear", "accessory1", "accessory2")
ITEM_SLOTS = {*SLOTS[:7], "accessory"}  # an accessory item fits either accessory slot
COLOURS = ("black", "white", "grey", "red", "pink", "purple", "blue", "aqua", "green", "yellow", "orange", "brown")
TESTS = ("untested", "pass", "fail")
DEFAULT_PATH = Path(__file__).resolve().parent / "worlds" / "wardrobe.toml"
# A small filter of its own (character_answers' screening is tested against it, not imported); the creator also
# screens every catalog tag. ponytail: two lists can drift, test_tags_pass_the_creator_screening catches it.
_BLOCKED = re.compile(
    r"\b(revealing|see ?through|sheer|lingerie|cleavage|nude|nudity|bikinis?|swimsuits?|underwear|panties|bra|miniskirts?|"
    r"midriff|backless|sexy|lewd|skimpy|seductive|suggestive|breasts?|busty|curvy|petite|school ?uniforms?|young|"
    r"topless|bottomless|unclothed|erotic)\b")
_BANNED_WEAR = {"bloody clothes", "ragged clothes", "tattered clothes"}


@dataclass(frozen=True)
class Item:
    id: str
    slot: str
    tags: str
    styles: tuple[str, ...]
    danbooru_count: int = 0
    test: str = "untested"
    card: str = ""


@dataclass(frozen=True)
class Palette:
    id: str
    colours: list[str]
    accent: str


@dataclass(frozen=True)
class Look:
    id: str
    lifepath: str
    slots: dict[str, str]
    palette: str


@dataclass(frozen=True)
class Catalog:
    items: dict[str, Item]
    palettes: dict[str, Palette]
    looks: dict[str, Look]
    role_pieces: dict[str, str]
    wear: dict[str, str]
    wear_test: dict[str, str]


def _bad_tag(tag: str) -> bool:
    for part in tag.lower().replace("{colour}", "").split(","):
        plain = re.sub(r"[^a-z0-9]+", " ", part).strip()
        if _BLOCKED.search(plain) or plain in _BANNED_WEAR:
            return True
    return False


def load_catalog(path: Path | None = None) -> Catalog:
    path = Path(path or os.environ.get("NIGHTWIRE_WARDROBE") or DEFAULT_PATH)
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    items, palettes, looks = {}, {}, {}
    for iid, d in raw.get("items", {}).items():
        slot, styles, test = d.get("slot"), tuple(d.get("styles", ())), d.get("test", "untested")
        if slot not in ITEM_SLOTS:
            raise ValueError(f"item {iid}: unknown slot {slot!r}")
        if not styles or any(s not in LIFEPATHS for s in styles):
            raise ValueError(f"item {iid}: styles must be lifepaths, got {list(styles)}")
        if test not in TESTS:
            raise ValueError(f"item {iid}: test must be one of {TESTS}, got {test!r}")
        if not d.get("tags") or _bad_tag(d["tags"]):
            raise ValueError(f"item {iid}: tag {d.get('tags')!r} is empty or not allowed")
        items[iid] = Item(iid, slot, d["tags"], styles, int(d.get("danbooru_count", 0)), test, d.get("card", ""))
    for pid, d in raw.get("palettes", {}).items():
        cols, accent = list(d.get("colours", ())), d.get("accent")
        if not 2 <= len(cols) <= 3 or any(c not in COLOURS for c in [*cols, accent]):
            raise ValueError(f"palette {pid}: needs 2-3 colours plus an accent, all from {COLOURS}")
        palettes[pid] = Palette(pid, cols, accent)
    for lid, d in raw.get("looks", {}).items():
        slots = dict(d.get("slots", {}))
        if d.get("lifepath") not in LIFEPATHS:
            raise ValueError(f"look {lid}: unknown lifepath {d.get('lifepath')!r}")
        if d.get("palette") not in palettes:
            raise ValueError(f"look {lid}: unknown palette {d.get('palette')!r}")
        for slot, iid in slots.items():
            if slot not in SLOTS:
                raise ValueError(f"look {lid}: unknown slot {slot!r}")
            if iid not in items:
                raise ValueError(f"look {lid}: slot {slot} names missing item {iid!r}")
            if items[iid].slot != (slot if not slot.startswith("accessory") else "accessory"):
                raise ValueError(f"look {lid}: item {iid} is a {items[iid].slot}, not a {slot}")
        looks[lid] = Look(lid, d["lifepath"], slots, d["palette"])
    role_pieces = dict(raw.get("role_pieces", {}))
    for role, iid in role_pieces.items():
        if role not in ROLES or iid not in items:
            raise ValueError(f"role piece {role}: unknown role or missing item {iid!r}")
    wear = {k: v["tags"] for k, v in raw.get("wear", {}).items()}
    for k, tag in wear.items():
        if _bad_tag(tag):
            raise ValueError(f"wear {k}: tag {tag!r} is not allowed")
    wear_test = {k: v.get("test", "untested") for k, v in raw.get("wear", {}).items()}
    return Catalog(items, palettes, looks, role_pieces, wear, wear_test)


def item_tags(item: Item, colour: str) -> str:
    return item.tags.replace("{colour}", colour)


def look_tags(cat: Catalog, look_id: str, palette_id: str, role: str | None, swaps: dict[str, str] | None = None) -> str:
    """The look's slots in SLOTS order. Palette colours go to recolourable items in turn, the accent to the role piece."""
    look, pal = cat.looks[look_id], cat.palettes[palette_id]
    slots = {**look.slots, **(swaps or {})}
    piece = cat.items[cat.role_pieces[role]] if role in cat.role_pieces else None
    if piece and piece.slot != "accessory":
        slots[piece.slot] = piece.id
    if "onepiece" in slots:
        slots.pop("top", None)
        slots.pop("bottom", None)
    out, n = [], 0
    for slot in SLOTS:
        if slot not in slots:
            continue
        item = cat.items[slots[slot]]
        if piece and item is piece:
            out.append(item_tags(item, pal.accent))
        else:
            out.append(item_tags(item, pal.colours[n % len(pal.colours)]))
            n += "{colour}" in item.tags
    if piece and piece.slot == "accessory":
        out.append(item_tags(piece, pal.accent))
    return ", ".join(out)


def _ready(cat: Catalog, ids) -> bool:
    return all(cat.items[i].test == "pass" for i in ids)


def ready_looks(cat: Catalog, lifepath: str) -> list[Look]:
    """Looks whose own items are all tested and passed (role pieces are judged per role)."""
    return [lk for lk in cat.looks.values() if lk.lifepath == lifepath and _ready(cat, lk.slots.values())]


def swap_choices(cat: Catalog, lifepath: str, slot: str) -> list[Item]:
    want = "accessory" if slot.startswith("accessory") else slot
    return [i for i in cat.items.values() if i.slot == want and i.test == "pass" and lifepath in i.styles]


def catalog_tags(cat: Catalog) -> list[str]:
    """Every item with each palette colour filled in, plus the wear tags, one tag each."""
    colours = {c for p in cat.palettes.values() for c in [*p.colours, p.accent]}
    filled = [item_tags(i, c) for i in cat.items.values() for c in (sorted(colours) if "{colour}" in i.tags else [""])]
    return list(dict.fromkeys(t.strip() for line in [*filled, *cat.wear.values()] for t in line.split(",")))
