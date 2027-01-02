"""Places nobody wrote: a player who climbs down a storm drain is in the storm drain, it is remembered, and it is on the map.
Until 2026-12-30 the story went along and the game still had them on the pier (owner: "at the core this is supposed to be like
tabletop"). Dungeon World's "draw maps, leave blanks": any new place described in play is added. No model calls: the referee
already says where they arrived, and the player's own words have to agree."""

import re

from engine.session import Session
from narrator.own import SEP, _said

MAX = 24
_GOES = re.compile(r"\b(?:go|goes|walk|climb|crawl|swim|sail|row|slip|sneak|enter|head|follow|drop|jump|ride|drive|descend|explore|squeeze|run|step|break|hike|wander|"
                   r"get|move|take|lower|dive)\w*\b", re.I)
# Not somewhere to come back to.
_ANYWHERE = {"street", "streets", "outside", "inside", "door", "doorway", "corner", "room", "table", "counter", "upstairs", "downstairs", "road", "city", "crowd",
             "rain", "night", "home", "bed", "work", "shadows", "dark", "edge", "back", "front", "scene", "way", "window", "stairs", "seat", "chair", "bar", "alley", "taxi", "train"}


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[^\W\d_]{4,}", text.lower())}


def of(session: Session) -> dict | None:
    return next((p for n, p in session.found.items() if session.location == where(n, p)), None)


def counter(session: Session) -> dict | None:
    """A noodle place they found, as somewhere with a counter to draw (narrator/stall.py)."""
    p = of(session)
    return {"kind": session.location.split(SEP)[0], "district": p["district"]} if p else None


def where(name: str, p: dict) -> str:
    return f"{name}{SEP}{p['district']}"


def _same(name: str, text: str) -> bool:
    words = _words(name)
    return bool(words) and len(words & _words(text)) >= min(2, len(words))


def discover(session: Session, action: str, narration: str, moved: str) -> str | None:
    """The new place, when the player's own words went there; else None."""
    from narrator import episode
    from narrator.movement import home_district
    from narrator.world import kuroshio
    name = " ".join(re.sub(r"[^\w'’\- ]", " ", re.sub(r"^(?:the|an?|some|this|that)\s+", "", moved.strip(), flags=re.I)).split())
    district, said = home_district(session.location), _said(action)
    if not district or episode.on(session) or session.in_combat or not 1 <= len(name.split()) <= 6 or len(name) > 40:
        return None
    if not _GOES.search(said) or not _same(name, said) or set(name.lower().split()) <= _ANYWHERE:
        return None
    if any(name.lower() in (n.name.lower(), *(a.lower() for a in n.aliases)) for n in kuroshio().npcs) or name.lower() in {p.lower() for p in session.people}:
        return None
    for known, p in session.found.items():
        if p["district"] == district and (_same(known, name) or _same(name, known)):
            return where(known, p)
    return _keep(session, name, district, narration)


def _keep(session: Session, name: str, district: str, narration: str = "") -> str:
    session.found[name] = {"district": district, "night": session.night, "note": _note(narration)}
    for old in list(session.found)[:-MAX]:
        del session.found[old]
    session.log.append(f"[found: {name} in {district}]")
    return where(name, session.found[name])


def _note(narration: str) -> str:
    first = next((x for x in narration.splitlines() if x.strip() and not re.match(r"[A-ZŌ][\w'’ ]{1,30}: ", x)), "")
    return " ".join(re.split(r"(?<=[.!?])\s+", first.strip())[:2])[:240]


def describe(session: Session, narration: str) -> None:
    """The first words about a place are what it is like from then on."""
    if (p := of(session)) and not p["note"]:
        p["note"] = _note(narration)


_KINDS = (r"drain|tunnel|sewer|warehouse|factory|ferry|ship|boat|barge|basement|cellar|attic|loft|market|park|garden|greenhouse|bath ?house|arcade|hotel|theat(?:er|re)|cinema|temple|"
          r"hospital|school|station|boiler room|lab|laboratory|stairwell|vault|cave|canal|island|beach|ruins?|church|library|museum|stadium|pool|laund(?:romat|ry)|graveyard|cemetery|bunker|"
          r"lighthouse|scrapyard|substation|server room|catacombs?|shipyard|hangar|chapel|observatory|rooftop")
_HEADS = re.compile(rf"\bI\s+(?:\w+ly\s+)?(?:go|walk|crawl|swim|sail|row|slip|sneak|head|follow|drop|ride|drive|descend|squeeze|run|hike|wander|climb down|explore|enter)\b(?P<way>[^.!?]*?)\b(?:the|an?|some)\s+"
                    rf"(?P<name>(?:[\w'’-]+\s+){{0,3}}(?:{_KINDS}))\b(?!\s*(?:door|gate|window|entrance|guard|worker|owner|keeper|manager|key))", re.I)
_INTO = re.compile(r"\b(?:to|into|inside|down|through|toward|towards|onto)\s*$", re.I)


def heads(session: Session, action: str) -> str | None:
    """ "I follow the back alley down into the old storm drain": the player is there before a word is told. The judge noticed one time out of
    two (live, 2026-12-30)."""
    from narrator import episode
    from narrator.movement import home_district, known_place
    m = _HEADS.search(_said(action))
    if not m or episode.on(session) or session.in_combat or known_place(m["name"], cased=False):
        return None
    if not (_INTO.search(m["way"]) or re.search(r"\b(?:explore|enter)\s*$", _said(action)[:m.start("way")], re.I)):
        return None
    name, district = " ".join(m["name"].split()), home_district(session.location)
    if not district or any(p["district"] == district and _same(n, name) for n, p in session.found.items()):
        return None
    return _keep(session, name, district)


def going(session: Session, action: str) -> str | None:
    """ "I go back to the storm drain"."""
    said = _said(action)
    move = _GOES.search(said)
    return next((where(n, p) for n, p in reversed(session.found.items()) if _same(n, said[move.start():])), None) if move else None


def line(session: Session) -> str:
    """For the storyteller, while they are there."""
    p = of(session)
    if not p:
        return ""
    return f"They are in {session.location.split(SEP)[0]}, a place the players found themselves; it is on no map." + (f" What it is like stays true: {p['note']}" if p["note"] else "")
