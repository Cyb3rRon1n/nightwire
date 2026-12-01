"""Proposed canon from play (spec 2026-12-01-proposed-canon-lorebook): something new that the player or the narration
names (a bar, a gang, a cousin, a custom) is kept for this session at once ("yes, and") and offered to the owner as a
lore-- review card (tools/review/producers.py); tools/apply_lore.py writes the kept ones into the world bible."""

import re

from engine.session import Session
from narrator import people
from narrator.cast import _player_turns
from narrator.movement import known_place
from narrator.world import WorldEntry, _mentions, _normalize, kuroshio

FACT_MAX = 200
_MAX_PER_SESSION = 40  # ponytail: oldest kept, newer ones dropped; prune by use if sessions ever run that long
_JOINERS = {"of", "the", "no", "de", "and", "&"}
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")


def _split(answer: str) -> tuple[str, str] | None:
    name, sep, fact = " ".join(answer.split()).partition(":")
    name, fact = name.strip(), fact.strip()
    return (name, fact) if sep and 3 <= len(name) <= 40 and len(name.split()) <= 5 and fact else None


def _proper_in(name: str, text: str) -> bool:
    """The name is in the text, written as a name: each word capitalised, apart from joiners ("Hall of Lanterns")."""
    for m in re.finditer(rf"\b{re.escape(name)}\b", text, re.I):
        if all(w[0].isupper() or w.lower() in _JOINERS for w in m.group(0).split()):
            return True
    return False


def _known(session: Session, name: str) -> bool:
    world, n = kuroshio(), _normalize(name)
    entry = WorldEntry(name, (), "")
    return (any(_mentions(e, n) or _mentions(entry, _normalize(e.name)) for e in
                world.districts + world.places + world.factions + world.npcs + world.lore)
            or bool(known_place(name)) or people.has_a_name(session, name)
            or any(_normalize(f["name"]) == n for f in session.proposed_facts))


def ground(session: Session, answer: str, action: str, narration: str) -> str:
    """ "Name: fact" when the name is new and the scene really says it as a name; otherwise "" (logged)."""
    parts = _split(str(answer))
    if not parts or _normalize(parts[0]) in ("none", "n/a", "empty", "nothing"):
        return ""
    name, fact = parts
    if not _proper_in(name, f"{action}\n{narration}"):
        session.log.append(f'[referee: new_fact "{name}" is not a name in the scene, ignored]')
        return ""
    if _known(session, name):
        return ""  # the world, the roster or this session already has it: not new, and not an error
    return f"{name}: {fact[:FACT_MAX]}"


def propose(session: Session, answer: str, action: str = "", narration: str = "") -> None:
    parts = _split(answer)
    if not parts or len(session.proposed_facts) >= _MAX_PER_SESSION:
        return
    name, fact = parts
    line = next((m.group(0).strip() for m in _SENTENCE.finditer(f"{action}\n{narration}")
                 if re.search(rf"\b{re.escape(name)}\b", m.group(0), re.I)), "")
    session.proposed_facts.append({"turn": _player_turns(session), "name": name, "fact": fact, "source_line": line})


def session_lore(session: Session) -> tuple[WorldEntry, ...]:
    """This session's proposed facts as world cards, so a name the table made up stays true for the rest of the game."""
    return tuple(WorldEntry(f["name"], (), f"{f['name']}: {f['fact']}") for f in session.proposed_facts)
