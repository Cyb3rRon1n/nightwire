"""The player's own room: safe, and it keeps what they put there. A homebody hung lanterns and set a plant on the windowsill; the stall owner
came home with them and talked while they fell asleep, somebody sent a photo of where they had been, and "I look around my room" showed
neither lanterns nor plant (live, 2027-01-02). Safety comes first in what makes a game cosy (Kitfox Games, "Designing for Coziness"), and
Cyberpunk 2077 was missed for an apartment one could make one's own until patch 1.5."""

import re

from engine.session import Session
from narrator.ooc import unwrap

MARK = "is at home, in their own room"
MOST = 12
_SPOT = r"(?:to|over|on|onto|above|by|beside|next to|near|under|in front of|in|into|against|at|between|from|across|around|along)"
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
_INVITES = re.compile(r"\b(?:invite|ask|call|tell|text)\s+(?:my )?(?P<who>mom|mum|mama|dad|papa|[A-Z][\w'’-]+(?: [A-Z][\w'’-]+)?)\s+(?:to come |to |if (?:he|she|they) (?:wants?|would like) to come )?(?:over|in|up|round|home|here|for (?:tea|dinner|a drink|noodles|coffee))\b|"
                      r"\binvite\s+(?:my )?(?P<who2>mom|mum|mama|dad|papa|[A-Z][\w'’-]+(?: [A-Z][\w'’-]+)?)", re.S)
_KIN = {**dict.fromkeys(("mom", "mum", "mama", "mother", "your mother", "your mom"), 1), **dict.fromkeys(("dad", "papa", "father", "your father", "your dad"), 2)}
_TO_FAMILY = re.compile(r"\b(?:go|walk|head|drive|ride|get|visit|taxi)\b[^.?!]*\b(?:mom|mum|mama|mother|dad|papa|father|parents|family|gran\w*|partner|wife|husband|sister|brother)\b", re.I)
_BYE = re.compile(r"\b(?:say|wish|tell)\b[^.?!]*\bgood ?(?:night|bye)\b|\b(?:walk|bring|see|show|send)\b[^.?!]*\b(?:to the door|out|home)\b", re.I)
# Who comes depends on how they stand with each other, as their texts do (spec 2026-11-06).
FRIENDLY, _NO = 3, ("No.", "I don't do house calls.", "Maybe another night. Ask me again when we know each other better.")
IDEAS = ("I hang something on the wall.", "I make tea and look out of the window.", "I tidy up a little.", "I put something small on the windowsill.",
         "I lie down and listen to the rain.", "I look around my room.")
# "The door creaks open. You don't look up. You know who it is." on coming home, and a dawn in a city of nights (live, 2027-01-02).
_UNSAFE = re.compile(r"\bdoor (?:\w+ )?(?:creaks?|opens?|swings?|rattles?|slides?) ?(?:open)?\b|\bknocks?\b|\byou know who it is\b|\b(?:someone|somebody|a (?:figure|shadow|voice|hand))\b|\bfootsteps\b", re.I)
_DAY = re.compile(r"\b(?:morning|dawn|sunrise|sunlight|daylight|first light|the sun)\b", re.I)
_LOOKS = re.compile(r"^\W*(?:I\s+)?look\b(?:\s+(?:around|about|at)\b(?:\s+(?:my|the)\s+(?:room|place|home|flat))?)?\W*$", re.I)
# "The photo glows again, just a flicker": a grandmother's picture was haunted for a whole evening (live, 2027-01-02).
_HAUNTED = re.compile(r"\b(?:photo|picture|poster|colou?rs)\b(?![^.!?]*\blamp)[^.!?]*\b(?:glow|flicker|bleed)(?:s|ing)?\b", re.I)
_EERIE = re.compile(r",?\s*(?:\b(?:and|but)\s+)?(?:\bfor a moment,?\s+)?(?:\b(?:as if|like)\b[^.!?]*\b(?:remembers?|escape|beneath|breath|hidden|dead|to wake|closed in)\b|\b(?:the|your) (?:room|air|space)\b[^,.!?]*\bhold(?:s|ing) its breath\b)[^.!?]*(?=[.!?])", re.I)
QUIET = "The room is quiet, and it is yours."


def place(session: Session, player_id: str) -> str | None:
    from narrator import climb
    from narrator.movement import HOMES  # lazy: it reads the world
    c = session.characters.get(player_id)
    return None if c is None else (climb.home(session, player_id) or (HOMES.get(c.lifepath), ""))[0]


def _since(session: Session, player_id: str) -> list[str] | None:
    """What the player did since they came home; None when they are out."""
    from narrator.movement import destination, home, outside
    c, here = session.characters.get(player_id), session.location
    if c is None or not here or here != place(session, player_id) or session.in_combat:
        return None
    done = []
    for line in reversed(session.log):
        if line.startswith(f"{player_id}: "):
            done.append(line.partition(": ")[2])
            if _TO_FAMILY.search(line):  # theirs is a flat in the same block as a nomad's
                return None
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
    done = [*_lately(session, player_id), action]
    if name == "narrator" or name in (*missing.along(session), *kindness.along(session)) or any(c.name == name for c in session.characters.values()):
        return True
    if any(_LETS_IN.search(a) for a in done) or _OUT_A_MOMENT.search(action):
        return True
    known = {c.lower() for p in session.phone.values() for c in p.get("contacts", {})}  # "mom", after good night (live, 2027-01-02)
    said = done if name.lower() in known or any(n.name == name for n in kuroshio().npcs) else [l for l in session.log if l.split(": ")[0] in session.characters] + done
    return any(re.search(rf"\b{re.escape(name.split()[0])}\b", a, re.I) for a in said)


def _lately(session: Session, player_id: str) -> list[str]:
    """Since they came home, or since the last guest left."""
    done = _since(session, player_id) or []
    return done[:next((i for i, a in enumerate(done) if _BYE.search(a)), len(done))]


def invite(session: Session, player_id: str, action: str) -> tuple[str, str] | None:
    """(who, what they answer) for somebody asked over; "" when they come."""
    from engine import phone
    from narrator import clock
    said, speech = unwrap(action)
    m = None if speech or not inside(session, player_id) else _INVITES.search(said)
    who = m and phone.find_contact(phone.phone_of(session, player_id)["contacts"], m["who"] or m["who2"])
    if not who or who["name"] in session.present:
        return None
    if who["role"] not in ("family", "partner"):
        if who["trust"] < FRIENDLY:
            return who["name"], _NO[max(0, min(2, int(who["trust"])))]
        if clock.asleep(session, who["name"]):
            return who["name"], "Half asleep already. Tomorrow?"
    session.present.append(who["name"])
    return who["name"], ""


def company(session: Session) -> list[str]:
    """Guests stay until they are sent home, a keeper of their own place too."""
    return [n for n in session.present for p in session.characters if any((m := _INVITES.search(a)) and n.split()[0].lower() in m[0].lower() for a in _lately(session, p))]


GUEST = "You are a guest in their small room tonight, off work and at ease. Say one short warm or funny thing about the room, the tea, or your own day. Nothing else."


def things(session: Session, player_id: str) -> list[str]:
    return session.rooms.get(player_id, [])


def _mine(text: str) -> str:
    return re.sub(r"\bmy\b", "the", re.sub(r"\bof my\b", "of your", " ".join(text.split()), flags=re.I), flags=re.I)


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
    return not unwrap(action)[1] and not meal._MORE.search(_LETS_IN.sub("", unwrap(action)[0])) and not meal._PLOT.search(unwrap(action)[0])


def note(session: Session, player_id: str, action: str, arriving: bool = False) -> str:
    if not (arriving or inside(session, player_id)) or not homely(action):
        return ""
    have, name = things(session, player_id), session.characters[player_id].name
    kept = f" {name} has put these here, and they are still here: {'; '.join(have[-8:])}. Let one of them be seen." if have else ""
    alone = "" if _OUT_A_MOMENT.search(action) or any(_LETS_IN.search(a) for a in [action, *_lately(session, player_id)]) else " Nobody else is in the room, comes in, calls or speaks."
    if guests := [n for n in session.present if welcome(session, player_id, n, action)]:
        alone = f" With them as a guest: {' and '.join(guests)}, off work and at ease, who talks about small things: the room, the tea, their own day."
    return (f"\n\nEngine: {name} {MARK}, small and safe, the door shut.{kept}{alone} Show what they do and how the room looks now, in two or three warm, plain sentences. Nothing threatens, nobody watches, no message comes.")


def quiet(session: Session, player_id: str, response, action: str) -> None:
    """Uninvited voices out, and the sentences that bring the city's trouble in."""
    from narrator import meal
    from narrator.world import kuroshio
    strangers = [n.name for n in kuroshio().npcs if not welcome(session, player_id, n.name, action)]
    absent = re.compile("|".join(rf"\b{re.escape(n)}\b" for n in strangers) or r"(?!)")
    for seg in response.narration:  # "mom", "mother": the one in the phone as Mom
        seg.speaker = next((n for n in session.present if n.lower() == seg.speaker.lower() or _KIN.get(seg.speaker.lower()) == _KIN.get(n.lower(), 0)), seg.speaker)
    here = re.findall(r"\w+", session.location or "")
    open_door = any(_LETS_IN.search(a) for a in [action, *_lately(session, player_id)])
    bad = lambda s: absent.search(s) or _HAUNTED.search(s) or _DAY.search(s) or not open_door and _UNSAFE.search(s)  # noqa: E731
    for seg in response.narration:
        if not welcome(session, player_id, seg.speaker, action):
            seg.text = ""
        elif seg.speaker != "narrator":
            seg.text = meal.only_dinner(seg.text.strip("'‘ "), [*session.present, *here])
            if any(seg.text.rstrip(".!? ").lower() in line.lower() for line in session.log[-20:] if line.startswith(f"{seg.speaker}: ")):
                seg.text = ""  # "'It's nice.", again, for the cup of tea
        else:
            seg.text = meal.only_dinner(" ".join(t for t in (_EERIE.sub("", s) for s in re.split(r"(?<=[.!?…])\s+", seg.text) if not bad(s)) if t.strip(" .!?")), [*session.present, *here])
    response.narration[:] = [s for s in response.narration if s.text.strip()]
    have = things(session, player_id)
    if _LOOKS.match(unwrap(action)[0]) and (unseen := [t for t in have if not _told(t, " ".join(s.text for s in response.narration))]):
        from narrator import felt
        from narrator.client import NarrationSegment
        line = felt.names(unseen[-4:])
        response.narration.append(NarrationSegment(speaker="narrator", text=f"{line[0].upper()}{line[1:]}: {'still where you left it' if len(unseen) == 1 else 'all where you left them'}."))


def _told(thing: str, text: str) -> bool:
    """Its own word is in there: "lanterns" for "a string of paper lanterns over the bed"."""
    words = re.findall(r"[a-z]{4,}", re.split(rf"\s+{_SPOT}\s+(?:the|a)\s", thing.lower())[0])
    return bool(words) and words[-1].rstrip("s") in text.lower()


def alone(session: Session, player_id: str, action: str = "") -> None:
    """Whoever only came along because the last scene had them goes back to their own evening."""
    leaving = _BYE.search(unwrap(action)[0])
    session.present = [] if leaving else [n for n in session.present if welcome(session, player_id, n, action)]


def ideas(session: Session, player_id: str) -> list[str]:
    if not inside(session, player_id):
        return []
    if guest := next((n for n in session.present if welcome(session, player_id, n)), None):
        return [f"I ask {guest} how their day was.", "I pour us more tea.", f"I say good night to {guest}."]
    at = sum(1 for line in session.log if not line.startswith("["))
    return [IDEAS[(at + i) % len(IDEAS)] for i in range(3)]
