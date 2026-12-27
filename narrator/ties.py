"""The ledger of ties: who owes, pays, serves or hates whom in Kuroshio (worlds/ties.toml), and the few of them the
narrator is told each turn. World facts only: the player's own debts and promises stay on the session.
See docs/superpowers/specs/2026-12-27-ledger-of-ties-design.md."""

import functools
import tomllib
from dataclasses import dataclass
from pathlib import Path

from engine.session import Session
from narrator.world import World, _mentions, _normalize, _where, kuroshio

_PATH = Path(__file__).parent / "worlds" / "ties.toml"
KINDS = ("debt", "favour", "protection", "employs", "leverage", "rival", "ally", "family", "owns")
_KEYS = {"from", "to", "kind", "strength", "secret", "what"}
_MAX_WHAT = 80
MAX_LINE = 320  # its own budget: the world cards already fill theirs
_HEADER = "Who owes whom (secrets stay secret until earned):"


@dataclass(frozen=True)
class Tie:
    source: str
    target: str
    kind: str
    strength: str
    secret: bool
    what: str

    def text(self) -> str:
        return f"- {self.source} > {self.target} ({'secret ' if self.secret else ''}{self.kind}): {self.what}"


def parse_ties(raw: dict, world: World) -> tuple[Tie, ...]:
    names = {e.name for e in world.districts + world.places + world.factions + world.npcs}
    ties: list[Tie] = []
    seen: set[tuple] = set()
    for t in raw.get("tie", []):
        where = f"tie {t.get('from')!r} > {t.get('to')!r}"
        if set(t) != _KEYS:
            raise ValueError(f"{where} needs exactly the keys {sorted(_KEYS)}")
        for end in (t["from"], t["to"]):
            if end not in names:
                raise ValueError(f"{where}: {end!r} is not a world name")
        if t["from"] == t["to"]:
            raise ValueError(f"{where} ties a name to itself")
        if t["kind"] not in KINDS:
            raise ValueError(f"{where} kind must be one of {KINDS}")
        if t["strength"] not in ("weak", "strong"):
            raise ValueError(f"{where} strength must be weak or strong")
        if not isinstance(t["secret"], bool):
            raise ValueError(f"{where} secret must be true or false")
        if not isinstance(t["what"], str) or not 0 < len(t["what"].strip()) <= _MAX_WHAT:
            raise ValueError(f"{where} what must be 1-{_MAX_WHAT} characters")
        key = (t["from"], t["to"], t["kind"])
        if key in seen:
            raise ValueError(f"{where} ({t['kind']}) is listed twice")
        seen.add(key)
        ties.append(Tie(t["from"], t["to"], t["kind"], t["strength"], t["secret"], t["what"].strip()))
    return tuple(ties)


@functools.cache
def kuroshio_ties() -> tuple[Tie, ...]:
    with _PATH.open("rb") as f:
        return parse_ties(tomllib.load(f), kuroshio())


def pick_ties(session: Session, action_text: str) -> list[Tie]:
    """The ties that matter this turn: those touching two names in play first, then those of someone the action names, then those of
    whoever is here; strong before weak, up to MAX_LINE. Empty when none apply."""
    world = kuroshio()
    action = _normalize(action_text)
    entries = world.districts + world.places + world.factions + world.npcs
    named = {e.name for e in entries if _mentions(e, action)}
    here = {*session.present, *(e.name for e in _where(world, session.location) if e)}
    in_play = [e for e in entries if e.name in named | here]

    def rank(t: Tie) -> tuple:
        # The words count, not just the ends: at the Docks, "who pays Ōgane?" is answered by Minagiwa > Kuroshio Docks.
        text = _normalize(t.text())
        return (sum(_mentions(e, text) for e in in_play) < 2, not {t.source, t.target} & named, t.strength != "strong")

    chosen, size = [], len(_HEADER)
    for t in sorted((t for t in kuroshio_ties() if {t.source, t.target} & (named | here)), key=rank):
        if size + 1 + len(t.text()) <= MAX_LINE:
            chosen.append(t)
            size += 1 + len(t.text())
    return chosen


def ties_text(ties: list[Tie]) -> str:
    return "\n".join([_HEADER, *(t.text() for t in ties)]) if ties else ""


def ties_line(session: Session, action_text: str) -> str:
    return ties_text(pick_ties(session, action_text))
