"""Nightwire's world bible: an always-on primer plus district/place/faction/NPC cards
selected per turn - see docs/superpowers/specs/2026-10-26-world-bible-design.md."""

import functools
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

from engine.session import Session

_KUROSHIO_PATH = Path(__file__).parent / "worlds" / "kuroshio.toml"
# Heuristic sizes for an 8B narrator (no published authoritative numbers -
# see the spec's research section); live verification is the real check.
_MAX_CARD_CHARS = 400
_MAX_SYSTEM_BLOCK_CHARS = 1900
_MAX_CARDS = 4
# Approved design canon added to an NPC's card (spec 2026-12-01-proposed-canon-lorebook): one or two facts.
_MAX_CANON_CHARS = 240
_SCAN_LINES = 6
_FIRST = re.compile(r"^.*?[.:](?:\s|$)")


@dataclass(frozen=True)
class WorldEntry:
    name: str
    aliases: tuple[str, ...]
    card: str
    # NPCs and places: the district they're in (an existing district name; required for places).
    home: str | None = None


@dataclass(frozen=True)
class World:
    primer: str
    glossary: dict[str, str]
    districts: tuple[WorldEntry, ...]
    factions: tuple[WorldEntry, ...]
    npcs: tuple[WorldEntry, ...] = ()
    # Spots inside a district (the precinct, a family house, a workplace), so the world can grow without growing the primer.
    places: tuple[WorldEntry, ...] = ()
    # NPC name -> the approved design's canon facts (narrator/designs.py), filled in by kuroshio().
    canon: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # [[lore]]: anything else the narrator should know when it is named - player inventions the owner kept
    # (source = "play", tools/apply_lore.py) or the owner's own notes.
    lore: tuple[WorldEntry, ...] = ()

    def system_block(self) -> str:
        terms = "\n".join(f"{term}: {definition}" for term, definition in self.glossary.items())
        return f"{self.primer}\nGlossary:\n{terms}"


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _entries(raw: dict, kind: str) -> tuple[WorldEntry, ...]:
    entries = []
    for item in raw.get(kind, []):
        for key in ("name", "card"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f"world {kind} entry {item.get('name', item)!r} is missing '{key}'")
        card = item["card"].strip()
        if len(card) > _MAX_CARD_CHARS:
            raise ValueError(f"world {kind} {item['name']!r} card is {len(card)} chars (max {_MAX_CARD_CHARS})")
        aliases = item.get("aliases", [])
        # An empty alias would compile to \b\b and match every text.
        if not isinstance(aliases, list) or not all(isinstance(a, str) and a.strip() for a in aliases):
            raise ValueError(f"world {kind} {item['name']!r} aliases must be a list of non-empty strings")
        home = item.get("home")
        if home is not None and (not isinstance(home, str) or not home.strip()):
            raise ValueError(f"world {kind} {item['name']!r} home must be a district name")
        entries.append(WorldEntry(item["name"], tuple(aliases), card, home))
    return tuple(entries)


def parse_world(raw: dict) -> World:
    primer = raw.get("primer")
    if not isinstance(primer, str) or not primer.strip():
        raise ValueError("world is missing 'primer'")
    world = World(
        primer.strip(),
        dict(raw.get("glossary", {})),
        _entries(raw, "district"),
        _entries(raw, "faction"),
        _entries(raw, "npc"),
        _entries(raw, "place"),
        lore=_entries(raw, "lore"),
    )
    block_len = len(world.system_block())
    if block_len > _MAX_SYSTEM_BLOCK_CHARS:
        raise ValueError(f"world primer + glossary is {block_len} chars (max {_MAX_SYSTEM_BLOCK_CHARS})")
    district_names = {d.name for d in world.districts}
    for npc in world.npcs:
        if npc.home is not None and npc.home not in district_names:
            raise ValueError(f"world npc {npc.name!r} home {npc.home!r} is not a district")
    for place in world.places:
        if place.home not in district_names:
            raise ValueError(f"world place {place.name!r} home {place.home!r} is not a district")
    seen: dict[str, str] = {}
    for entry in world.districts + world.places + world.factions + world.npcs + world.lore:
        for key in (entry.name, *entry.aliases):
            normalized = _normalize(key)
            if normalized in seen:
                raise ValueError(f"world name/alias {key!r} ({entry.name}) duplicates one used by {seen[normalized]}")
            seen[normalized] = entry.name
    return world


def load_world(path: Path) -> World:
    with path.open("rb") as f:
        return parse_world(tomllib.load(f))


def _npc_canon(world: World) -> dict[str, tuple[str, ...]]:
    from narrator.designs import load_designs
    approved = {_normalize(d.name): d for d in load_designs().values() if d.status == "approved" and d.canon}
    return {n.name: tuple(d.canon) for n in world.npcs
            for d in [next((approved[k] for k in map(_normalize, (n.name, *n.aliases)) if k in approved), None)] if d}


@functools.cache
def kuroshio() -> World:
    world = load_world(_KUROSHIO_PATH)
    return replace(world, canon=_npc_canon(world))


def _card(entry: WorldEntry) -> str:
    """ "Rin Kageyama (she/her) is a netrunner": without it she was "a man in a faded hoodie" on a player's first screen (live, 2026-12-31)."""
    from narrator.speakers import _known  # lazy: it reads this
    said = {"female": "she/her", "male": "he/him"}.get(_known().get(entry.name, ""))
    return entry.card if not said or f"({said})" in entry.card else entry.card.replace(entry.name, f"{entry.name} ({said})", 1)


def card_text(world: World, entry: WorldEntry) -> str:
    """The entry's card plus, for an NPC with an approved design, as many canon facts as fit in _MAX_CANON_CHARS
    (in the order written; a fact too long to fit is skipped)."""
    facts: list[str] = []
    for fact in world.canon.get(entry.name, ()):
        fact = fact.strip().rstrip(".") + "."  # design canon is written without full stops
        if len(" ".join(facts + [fact])) <= _MAX_CANON_CHARS:
            facts.append(fact)
    return f"{_card(entry)} Known: {' '.join(facts)}" if facts else _card(entry)


def _mentions(entry: WorldEntry, normalized_text: str) -> bool:
    return any(
        re.search(rf"\b{re.escape(_normalize(key))}\b", normalized_text)
        for key in (entry.name, *entry.aliases)
    )


def _where(world: World, location: str | None) -> tuple[WorldEntry | None, WorldEntry | None]:
    """The world place and district for a location. A place named after its owner ("Mama Sato's izakaya", an
    approved design rather than a world place) is in the owner's home district."""
    loc = _normalize((location or "").split(" · ")[-1])  # a player's own place is in its district (narrator/own.py)
    if not loc:
        return None, None
    place = next((p for p in world.places if _mentions(p, loc)), None)
    if place:
        return place, next((d for d in world.districts if d.name == place.home), None)
    district = next((d for d in world.districts if _mentions(d, loc)), None)
    owner = next((n for n in world.npcs if n.home and _mentions(n, loc)), None)
    return None, district or (next((d for d in world.districts if d.name == owner.home), None) if owner else None)


@functools.cache
def _design_places() -> tuple[str, ...]:
    from narrator.place_art import _slugs, design_name  # place_art imports this module
    return tuple(_normalize(n) for n in map(design_name, _slugs()) if n)


def _venues(world: World) -> dict[str, str]:
    """Each NPC who keeps a venue named after them, with the venue's last word: Mama Sato -> "izakaya"."""
    return {npc.name: name.split()[-1] for npc in world.npcs for name in _design_places() if _mentions(npc, name)}


_HOOK = re.compile(r"\s*\bHook:\s[^.!?]*[.!?]")


def _hook_due(session: Session, card: str, action_text: str) -> bool:
    """A place's hook is something you come across once. It went to the storyteller every turn: 40 of 88 games at the docks had
    "something inside is still running", tea on a rooftop included (counted 2027-01-01). Asking about it brings it back."""
    hook = _HOOK.search(card)
    if not hook:
        return True
    if "Engine: opening scene" in action_text:
        return False
    words = {w[:5] for w in re.findall(r"[a-z]{4,}", hook[0].lower())} - {"hook", "someo", "somet", "nobod", "every", "that", "with", "from", "last", "same", "keeps", "insid", "still"}
    hits = lambda text: len(words & {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())})
    told = any(hits(line) > 1 for line in session.log if not line.startswith("["))
    return not told or hits(action_text.split("Engine:")[0]) > 0


_OWN_KEEPER = {"Second Sleeve"}  # kept by somebody on its card: Mitsu, an idol, stood behind the counter as the tailor (live, 2027-01-02)


def select_cards(world: World, session: Session, action_text: str, budget_chars: int) -> list[str]:
    """Cards for this turn, in priority order: the current location's place, if any;
    the current location's district;
    then one NPC who lives there (skipped if a local NPC is already mentioned);
    then districts/places/factions/NPCs/lore mentioned in the action or recent narrative,
    most recent first. Capped by count and by budget_chars."""
    place, district = _where(world, session.location)
    # [image: ...]-style lines are UI annotations, not narrative (same filter
    # server/narration.py applies).
    narrative = [line for line in session.log if not line.startswith("[")][-_SCAN_LINES:]
    from narrator.lore import session_lore  # lore imports this module
    mentions: list[WorldEntry] = []
    for i, text in enumerate((action_text, *reversed(narrative))):
        normalized = _normalize(text)
        for entry in world.districts + world.places + world.factions + world.npcs + world.lore + session_lore(session):
            if i and entry in world.npcs and entry.name not in session.present:
                continue  # someone from earlier story who isn't here (narrator/cast.py)
            if entry not in (district, place) and entry not in mentions and _mentions(entry, normalized):
                mentions.append(entry)
    # Put someone on stage even when nobody was named, ahead of older mentions
    # so stale faction chatter can't crowd them out of the card cap.
    # ponytail: first resident in file order always wins; rotate or pick the
    # least-recently-shown resident if scenes start to feel samey.
    # One local face per scene: skip if a local NPC is already mentioned.
    resident = None
    if district and not (place and place.name in _OWN_KEEPER) and not any(e.home == district.name for e in mentions):
        loc = _normalize(session.location or "")  # the place's owner first: Old Hara in Old Hara's clinic
        venues = _venues(world)
        # Someone who keeps a venue stays in it (live runs 2026-11-19: Mama Sato met the player on the Ring Line
        # platform in 3 of 4 runs, as the district's first resident): out on the street, another local.
        resident = next((n for n in world.npcs if loc and _mentions(n, loc)), None) or \
            next((n for n in world.npcs if n.home == district.name
                  and not (n.name in venues and venues[n.name] not in loc)), None)
    ordered = [e for e in (place, district, resident) if e] + mentions
    chosen: list[WorldEntry] = []
    total = 0
    for entry in ordered[:_MAX_CARDS]:
        if total + len(entry.card) + 1 > budget_chars:
            break
        total += len(entry.card) + 1
        chosen.append(entry)
    # Canon only uses room the cards leave, so it never pushes a card out.
    cards = []
    for entry in chosen:
        card = card_text(world, entry)
        if total + len(card) - len(entry.card) <= budget_chars:
            total += len(card) - len(entry.card)
        else:
            card = entry.card
        cards.append(card if _hook_due(session, card, action_text) else _HOOK.sub("", card))
    return cards


def locals_line(world: World, session: Session) -> str:
    """Who else lives in the current district, one sentence each, so a local the narrator brings up keeps their
    real role (playthrough 2026-11-07: before anyone had named him, the narrator made Old Hara a villain who runs
    debt signs)."""
    place, district = _where(world, session.location)
    if place and place.name in _OWN_KEEPER:
        return ""
    people = [n for n in world.npcs if district and n.home == district.name]
    return f"Locals in {district.name}: " + " ".join(_FIRST.match(_card(n))[0].strip() for n in people) if people else ""
