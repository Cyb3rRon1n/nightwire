"""Friends who split up. One place for the whole table dragged Kit to the shrine when Mia went there alone and Kit said "I stay here"
(live, 2026-12-31). As game masters do it, both scenes stay open and the story cuts between them, a turn each (The Alexandrian,
"Splitting the party"; Gnome Stew, "Splitting the party: 5 approaches"). `session.location` is always the place of whoever acts;
`session.apart` holds everybody's own place while the table is split, and is empty when they are together. No model calls."""

import re
from dataclasses import replace

from engine.session import Session
from narrator import episode

_QUOTES = re.compile(r"[\"“][^\"”]*[\"”]")
_ALONE = re.compile(r"\b(?:alone|by myself|on my own|without (?:them|him|her|the others?|anybody|anyone|{names}))\b|\bI leave (?:{names}|them|the others) (?:here|behind|there)\b", re.I)
_STAY = re.compile(r"^\W*I(?:['’]ll| will|['’]m| am)?\s+(?:just\s+)?(?:stay(?:ing)?|remain(?:ing)?|keep sitting|wait(?:ing)?)\s+(?:right\s+|back\s+|put\b)?(?:here|behind|where I am|at the|in the|on the|with|and\b)?|^\W*I (?:don['’]?t|do not) (?:go|come|follow)\b", re.I)
_BACK = r"\bI\s+(?:\w+ly\s+)?(?:(?:go|goes|head|walk|run|come|return|hurry|get|ride)\b[^.!?]{{0,50}}?\bto(?:\s+(?:find|meet|join|see))?|(?:re)?join|find|meet(?: up with)?|catch up with|look for|follow)\s+(?P<who>{names}|them|the others?|my friends?)\b(?!['’]s)"


def _others(session: Session, player_id: str) -> list[str]:
    return [p for p in session.characters if p != player_id]


def _names(session: Session, player_id: str) -> str:
    return "|".join(re.escape(n) for p in _others(session, player_id) for n in dict.fromkeys((session.characters[p].name, session.characters[p].name.split()[0])))


def _spot(session: Session) -> dict:
    return {"place": session.location, "present": list(session.present)}


def _go(session: Session, spot: dict) -> None:
    session.location = session.cast_location = spot["place"]
    session.present = list(spot["present"])


def _own_way(session: Session, left: dict, action: str) -> bool:
    """Mia went to the izakaya, Kit to the shrine, Ren to the garage: the table was pulled from place to place, and the shrine
    keeper answered in the garage (live, 2027-01-01). Heading somewhere else, or talking to somebody back there, is not going along."""
    from narrator.movement import destination  # lazy: it reads the package
    said = _QUOTES.sub(" ", action)
    if episode.on(session) or re.search(r"\b(?:we|us|let['’]?s|together|everybody|everyone)\b", said, re.I):
        return False
    if (to := destination(action)) and to != session.location:
        return True
    there = [re.escape(w) for n in left["present"] if n not in session.present for w in (n, n.split()[0]) if w not in ("Mama", "Old", "Captain", "Mei")]
    return bool(there and re.search(rf"\bI\s+\w+\s+(?:(?:to|with|at)\s+)?(?:{'|'.join(there)})\b", said))


def enter(session: Session, player_id: str, action: str = "") -> str:
    """The scene of whoever acts now. Returns the line that cuts to it, when the last turn was somewhere else."""
    if player_id not in session.characters:
        return ""
    left = session.left_place
    if not session.apart and left and player_id in left["who"] and left["place"] != session.location and _STAY.search(_QUOTES.sub(" ", action)):
        session.apart = {p: _spot(session) for p in session.characters}  # the others went, and this one says no
        session.apart[player_id] = {"place": left["place"], "present": left["present"]}
    elif not session.apart and left and player_id in left["who"] and left["place"] != session.location and _own_way(session, left, action):
        session.apart = {p: {"place": left["place"], "present": left["present"]} if p in left["who"] else _spot(session) for p in session.characters}
        session.apart[player_id]["own_way"] = True  # nobody is dragged along this time
    if left and action and player_id in left["who"]:
        left["who"].remove(player_id)
    if not session.apart:
        return ""
    spot = session.apart.setdefault(player_id, _spot(session))
    if spot["place"] == session.location:
        return ""
    _go(session, spot)
    return f"Meanwhile, {_at(spot['place'])}."


def _at(place: str | None) -> str:
    if place and re.search(r"['’]s |\b(?:clinic|stage|shrine|station|tower|block|office|studio|docks?|pier|garage)\b", place, re.I):
        return f"at {place}" if re.search(r"['’]s |^The |^Tenjō", place) else f"at the {place}"
    return f"in {place}"


def join(session: Session, player_id: str, action: str) -> str | None:
    """Where the friend is that this player goes back to."""
    if not session.apart or not (names := _names(session, player_id)):
        return None
    m = re.search(_BACK.format(names=names), _QUOTES.sub(" ", action), re.I)
    if not m:
        return None
    friend = next((p for p in _others(session, player_id) if session.characters[p].name.split()[0].lower() == m["who"].split()[0].lower()), _others(session, player_id)[0])
    spot = session.apart.get(friend)
    return spot["place"] if spot and spot["place"] != session.location else None


def meet(session: Session) -> None:
    """Whoever a friend is with stays there when somebody joins them: Hachi was gone when Kit came to the pier (live, 2026-12-31)."""
    for spot in session.apart.values():
        if spot["place"] == session.location:
            session.present = list(dict.fromkeys([*session.present, *spot["present"]]))


def settle(session: Session, player_id: str, stood: dict, action: str = "") -> None:
    """After the turn: who is where now. Friends go along unless somebody says otherwise."""
    others = _others(session, player_id)
    if not others or player_id not in session.characters:
        session.apart, session.left_place = {}, None
        return
    if session.location != stood["place"]:
        meet(session)
    here, moved = _spot(session), session.location != stood["place"]
    alone = session.apart.get(player_id, {}).get("own_way") or bool(stood["place"]) and not episode.on(session) and bool(re.search(_ALONE.pattern.format(names=_names(session, player_id)), _QUOTES.sub(" ", action), re.I))
    if moved and not session.apart:
        if alone:
            session.apart = {p: dict(stood) for p in others}
        session.left_place = None if alone else {**stood, "who": others}
    elif session.apart:
        for p in others:
            spot = session.apart.setdefault(p, dict(stood))
            if spot["place"] == stood["place"] and not alone or spot["place"] == here["place"]:
                session.apart[p] = dict(here)
    if session.apart:
        session.apart[player_id] = here
        if len({s["place"] for s in session.apart.values()}) == 1 or episode.on(session):
            session.apart = {}


def away(session: Session, player_id: str) -> dict[str, str]:
    """{name: place} of the friends who are somewhere else."""
    return {session.characters[p].name: s["place"] for p, s in session.apart.items()
            if p != player_id and p in session.characters and s["place"] != session.location}


def note(session: Session, player_id: str, cut: str) -> str:
    """For the storyteller."""
    gone = away(session, player_id)
    if not gone:
        return ""
    where = " ".join(f"{n} is somewhere else, {_at(p)}: never show, name or move {n} here." for n, p in gone.items())
    me = session.characters[player_id].name
    return f"\n\nEngine: {where}" + (f" This scene is {me}'s, {_at(session.location)}. The last lines happened elsewhere, to somebody else; nothing and nobody from there is here." if cut else "")


def seen_by(session: Session, player_id: str) -> Session:
    """The game as this player's page shows it: their own place, not that of whoever acted last."""
    spot = session.apart.get(player_id)
    return replace(session, location=spot["place"], cast_location=spot["place"], present=list(spot["present"])) if spot else session
