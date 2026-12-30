"""A room seen from above, to look around in: spots on a floor plan, one find each, and what they add up to. Finds never hide behind a roll
(GUMSHOE), and any three of them are enough (the Alexandrian's three clues). Data in worlds/crimescenes.toml; no model calls."""

import re
import tomllib
from functools import cache
from pathlib import Path

from engine.session import Session

_PATH = Path(__file__).parent / "worlds" / "crimescenes.toml"


@cache
def scenes() -> dict[str, dict]:
    from narrator import mysteries
    from narrator.movement import known_place
    out = {}
    for c in tomllib.loads(_PATH.read_text(encoding="utf-8"))["scene"]:
        rooms = {r["name"] for r in c["rooms"]}
        if c["event"] not in mysteries.truths() or not mysteries._lead(c["event"]) or any(known_place(a) != a for a in c["at"]) or c["from"] not in rooms:
            raise ValueError(f"crime scene {c['event']!r}: unknown mystery, place or room")
        if not 3 <= c["enough"] <= len(c["spot"]):
            raise ValueError(f"crime scene {c['event']!r}: needs three finds to be enough")
        for s in c["spot"]:
            if s["room"] not in rooms or not re.search(s["act"], s["do"], re.I) or not all(k in s["find"].lower() for k in s["key"]):
                raise ValueError(f"crime scene {c['event']!r}: spot {s['label']!r} has no room, does not take its own button or misses its key words")
        out[c["event"]] = c
    return out


def _here(session: Session) -> dict | None:
    from narrator import episode, mysteries
    if episode.on(session) or session.in_combat:
        return None
    return next((c for e, c in scenes().items() if session.location in c["at"] and not mysteries.solved(session, e)
                 and (mysteries._lead(e) in session.active_objectives or session.searched.get(e))), None)


def _left(session: Session, c: dict) -> list[dict]:
    return [s for s in c["spot"] if s["label"] not in session.searched.get(c["event"], {})]


_LOOKS = re.compile(r"\b(?:look|check|examine|inspect|search|open|study|scan|read|follow|trace|touch|lift|kneel|turn|photograph|walk to|go to|go over)\w*\b", re.I)


def _spot(session: Session, action: str) -> dict | None:
    c = _here(session)
    said = re.sub(r'["“][^"”]*["”]', " ", action.removeprefix("> ")).strip()
    left = _left(session, c) if c else []
    return next((s for s in left if s["do"] == said), None) or (next((s for s in left if re.search(s["act"], said, re.I)), None) if _LOOKS.search(said) else None)


def looks(session: Session, action: str) -> bool:
    """ "I follow the wet marks on the pier" is looking, not walking to Hachi's pier (live, 2026-12-30: it closed the scene)."""
    return _spot(session, action) is not None


def open_case(session: Session, goal: str) -> bool:
    """A case with a scene is closed by its answer, not by the first look at the body (live, 2026-12-30)."""
    from narrator import mysteries
    return any(mysteries._lead(e) == goal and not mysteries.solved(session, e) for e in scenes())


def line(session: Session) -> str:
    """For the storyteller, while they are there."""
    c = _here(session)
    return f"In plain sight here: {c['intro']} What a closer look shows is only told when a player looks." if c else ""


def prepare(session: Session, action: str):
    from narrator.mysteries import Telling
    if not (s := _spot(session, action)):
        return None
    return Telling("", "", f"Engine: the player looks closer and finds this: \"{s['find']}\" Tell it plainly, all of it. Explain nothing and nobody comes in.", s["find"], tuple(s["key"]), exact=True)


def tick(session: Session, player_id: str, action: str) -> None:
    from narrator import felt, promises
    if not (s := _spot(session, action)) or player_id not in session.characters:
        return
    c = _here(session)
    found = session.searched.setdefault(c["event"], {})
    found[s["label"]] = player_id
    if len(found) == c["enough"]:
        felt.say(session, c["sum"])
        promises.add_lead(session, c["next"])


def options(session: Session, player_id: str | None = None) -> list[str]:
    """What is left to look at, each friend with something else first."""
    c = _here(session)
    left = [s["do"] for s in _left(session, c)] if c else []
    turn = list(session.characters).index(player_id) % len(left) if left and player_id in session.characters else 0
    return [*left[turn:], *left[:turn]]


def over(session: Session, chips: list[dict]) -> bool:
    """Buttons of a room nobody is looking around in any more: "I look at the letters" after the case was closed (live, 2026-12-30)."""
    dos = {s["do"] for c in scenes().values() for s in c["spot"]}
    return not _here(session) and any(c.get("text") in dos for c in chips)


def view(session: Session) -> dict | None:
    c = _here(session)
    if not c:
        return None
    found = session.searched.get(c["event"], {})
    room = {s["label"]: s["room"] for s in c["spot"]}
    last = {who: room[label] for label, who in found.items() if label in room}
    return {"title": c["title"], "rooms": c["rooms"],
            "people": [{"name": x.name, "room": last.get(p, c["from"])} for p, x in session.characters.items()],
            "spots": [{"label": s["label"], "room": s["room"], "do": s["do"], "done": s["label"] in found} for s in c["spot"]],
            "found": [s["find"] for s in c["spot"] if s["label"] in found]}
