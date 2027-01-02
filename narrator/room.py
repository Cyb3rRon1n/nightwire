"""The player's own room: safe, and it keeps what they put there. A homebody hung lanterns and set a plant on the windowsill; the stall owner
came home with them and talked while they fell asleep, somebody sent a photo of where they had been, and "I look around my room" showed
neither lanterns nor plant (live, 2027-01-02). Safety comes first in what makes a game cosy (Kitfox Games, "Designing for Coziness"), and
Cyberpunk 2077 was missed for an apartment one could make one's own until patch 1.5."""

import re

from engine.session import Session
from narrator.ooc import unwrap

MARK = "is at home, in their own room"
MOST = 12
_SPOT = r"(?:over|on|onto|above|by|beside|next to|near|under|in front of|in|into|against|at|between|from|across|around|along)"
_PUTS = re.compile(rf"\bI\s+(?:\w+ly\s+|then\s+)?(?:hang|put|place|set|stick|pin|tape|lay|roll out|mount|lean|stand|string|install|build|arrange|make(?=\s+an?\s+(?:\w+\s+)?(?:bed|nest|shelf|corner|altar|shrine|desk|curtain)\b))\s+(?:up\s+|down\s+|out\s+)?"
                   rf"(?P<what>(?:an?|the|my|some|two|three|a few|our)\s+[^.?!,;]{{3,50}}?)(?:\s+up)?(?:\s+(?P<spot>{_SPOT}\s+(?:my|the|a)\s+[a-z][^.?!,;]{{2,30}}?))?(?=\s+(?:and|so|while|then|because|to)\b|[.?!,;]|$)", re.I)
_BRINGS = re.compile(rf"\bI\s+(?:\w+ly\s+)?(?:buy|get|find|take|bring|carry|pick up|make|fold|paint|draw)\s+(?P<what>(?:an?|some|two|three|a few|my)\s+[^.?!,;]{{3,40}}?)(?:\s+(?:at|from|home|with)\b[^.?!,;]*?)?\s+and\s+"
                     rf"(?:hang|put|place|set|stick|pin|lay|lean|stand)\s+(?:it|them)\s*(?:up\s+|down\s+)?(?P<spot>{_SPOT}\s+(?:my|the|a)\s+[a-z][^.?!,;]{{2,30}}?)?(?=\s+(?:and|so|while|then)\b|[.?!,;]|$)", re.I)
_AWAY = re.compile(r"\bI\s+(?:\w+ly\s+)?(?:take down|throw (?:away|out)|get rid of|remove|give away|sell)\s+(?:the|my|that|all the)\s+([^.?!,;]{3,40})", re.I)
# Put on or into the body, the hands, the pot: nothing that stays in a room.
_NOT_STAY = re.compile(r"\b(?:hands?|feet|head|clothes|coat|jacket|shoes|boots|shirt|blanket around|phone|gun|pistol|knife|case|parcel|package|table for|attention|end|question|call|trap|bomb|alarm|camera|bug|kettle|pot|rice|eggs?|water|dinner|food|"
                       r"music|song|light(?:s)? (?:off|on)|trust|fire|blame|bet|foot|face|weight)\b", re.I)
_LETS_IN = re.compile(r"\b(?:invite|let (?:him|her|them|[A-Z]\w+)(?: \w+)? in|open the door|answer the door|come (?:in|over|inside|up)|neighbou?rs?|visitor|guests?|party)\b", re.I)
_OUT_A_MOMENT = re.compile(r"\b(?:buy|stall|shop|store|market|vendor|corridor|hallway|stairs|roof|knock)\b", re.I)
IDEAS = ("I hang something on the wall.", "I make tea and look out of the window.", "I tidy up a little.", "I put something small on the windowsill.",
         "I lie down and listen to the rain.", "I look around my room.")
QUIET = "The room is quiet, and it is yours."


def place(session: Session, player_id: str) -> str | None:
    from narrator import climb
    from narrator.movement import HOMES  # lazy: it reads the world
    c = session.characters.get(player_id)
    return None if c is None else (climb.home(session, player_id) or (HOMES.get(c.lifepath), ""))[0]


def _since(session: Session, player_id: str) -> list[str] | None:
    """What the player did since they came home; None when they are out."""
    from narrator import calls
    from narrator.movement import destination, home, outside
    c, here = session.characters.get(player_id), session.location
    if c is None or not here or here != place(session, player_id) or session.in_combat or calls.with_family(session, player_id):
        return None
    done = []
    for line in reversed(session.log):
        if line.startswith(f"{player_id}: "):
            done.append(line.partition(": ")[2])
            if home(line, c.lifepath):
                return done
            if destination(line) or outside(line, here):
                return None
    return None


def inside(session: Session, player_id: str) -> bool:
    return _since(session, player_id) is not None


def welcome(session: Session, player_id: str, name: str, action: str = "") -> bool:
    """Somebody the player brought, named or let in. A dog they gave a name lives here too."""
    from narrator import kindness, missing
    from narrator.world import kuroshio
    done = [*(_since(session, player_id) or []), action]
    if name == "narrator" or name in (*missing.along(session), *kindness.along(session)) or any(c.name == name for c in session.characters.values()):
        return True
    if any(_LETS_IN.search(a) for a in done) or _OUT_A_MOMENT.search(action):
        return True
    said = done if any(n.name == name for n in kuroshio().npcs) else [l for l in session.log if l.split(": ")[0] in session.characters] + done
    return any(re.search(rf"\b{re.escape(name.split()[0])}\b", a, re.I) for a in said)


def things(session: Session, player_id: str) -> list[str]:
    return session.rooms.get(player_id, [])


def _mine(text: str) -> str:
    return re.sub(r"\bmy\b", "the", " ".join(text.split()), flags=re.I)


def keep(session: Session, player_id: str, action: str) -> list[str]:
    """Remembers what this move puts into the room; returns what is new."""
    said, speech = unwrap(action)
    if speech or not inside(session, player_id):
        return []
    have = session.rooms.setdefault(player_id, [])
    if gone := _AWAY.search(said):
        words = {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", gone[1].lower())}
        have[:] = [t for t in have if not words & {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", t.lower())}]
        return []
    new = []
    for m in [*_BRINGS.finditer(said), *_PUTS.finditer(said)]:
        thing = _mine(" ".join(p for p in (m["what"], m["spot"]) if p))
        if not _NOT_STAY.search(re.split(r"\b(?:for|from|with)\b", m["what"])[0]) and not re.search(r"\b(?:bag|pocket|jacket|hands?|mouth|head|fire|pan|pot|stove)\b", m["spot"] or "", re.I) and thing.lower() not in map(str.lower, have):
            have.append(thing)
            new.append(thing)
    del have[:-MOST]
    return new


def homely(action: str) -> bool:
    from narrator import meal
    return not unwrap(action)[1] and not meal._MORE.search(unwrap(action)[0]) and not meal._PLOT.search(unwrap(action)[0])


def note(session: Session, player_id: str, action: str, arriving: bool = False) -> str:
    if not (arriving or inside(session, player_id)) or not homely(action):
        return ""
    have, name = things(session, player_id), session.characters[player_id].name
    kept = f" {name} has put these here, and they are still here: {'; '.join(have[-8:])}. Let one of them be seen." if have else ""
    alone = "" if _OUT_A_MOMENT.search(action) or any(_LETS_IN.search(a) for a in [action, *(_since(session, player_id) or [])]) else " Nobody else is in the room, comes in, calls or speaks."
    return (f"\n\nEngine: {name} {MARK}, small and safe, the door shut.{kept}{alone} Show what they do and how the room looks now, in two or three warm, plain sentences. Nothing threatens, nobody watches, no message comes.")


def quiet(session: Session, player_id: str, response, action: str) -> None:
    """Uninvited voices out, and the sentences that bring the city's trouble in."""
    from narrator import meal
    from narrator.world import kuroshio
    strangers = [n.name for n in kuroshio().npcs if not welcome(session, player_id, n.name, action)]
    absent = re.compile("|".join(rf"\b{re.escape(n)}\b" for n in strangers) or r"(?!)")
    here = re.findall(r"\w+", session.location or "")
    for seg in response.narration:
        if not welcome(session, player_id, seg.speaker, action):
            seg.text = ""
        elif seg.speaker == "narrator":
            seg.text = meal.only_dinner(" ".join(s for s in re.split(r"(?<=[.!?…])\s+", seg.text) if not absent.search(s)), here)
    response.narration[:] = [s for s in response.narration if s.text.strip()]


def alone(session: Session, player_id: str, action: str = "") -> None:
    """Whoever only came along because the last scene had them goes back to their own evening."""
    session.present = [n for n in session.present if welcome(session, player_id, n, action)]


def ideas(session: Session, player_id: str) -> list[str]:
    if not inside(session, player_id):
        return []
    return [IDEAS[sum(1 for line in session.log if not line.startswith("[")) % len(IDEAS)]]
