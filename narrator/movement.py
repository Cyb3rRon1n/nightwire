"""Where the player is: the engine decides from the action, the referee's guess is only a fallback.

Comparable systems keep location in code and let the model only propose it (PAYADOR; the Labyrinth AI GM paper);
soak run 5 (2026-11-07) lost two moves to narrator timeouts, and the stale Scene line then held the narrator in
Old Hara's clinic for 11 turns. Known places = world districts and places (with aliases) + approved place designs.
"""

import functools
import re

from narrator.place_art import _last_words, _slugs, design_name
from narrator.world import _normalize, kuroshio

# "I head to", "I take the Ring Line to", "I walk back toward": a movement verb, then the place after it.
_MOVE = re.compile(r"\b(?:go|goes|going|head|heads|heading|walk|walks|run|runs|drive|ride|rides|travel|return|returns"
                   r"|enter|enters|follow|follows|step (?:into|inside)|make (?:my|our|his|her|their) way|take the (?:ring|yomi) line|(?:take|takes|catch|catches|hail|hails|call|calls|order|get|grab) (?:a|the) (?:taxi|cab)"
                   # "I thank Mama Sato and leave for Kuroshio Docks" went nowhere (live, 2026-12-29).
                   r"|(?:leave|leaves|leaving|depart|set off|set out|head off)(?: here| now)?(?= (?:for|to|toward|towards)\b))\b")
_TOWARD = re.compile(r"\b(?:to|toward|towards|into|for)\b")


_SATOS = re.compile(r"\b(?:mama )?sato's (?:own |little |old )?(?:(?:noodle|ramen|sake|eel) )?(?:bar|shop|stall|place|counter|kitchen|restaurant|joint|house|stand)\b")


def _norm(text: str) -> str:
    # The story calls his clinic "Old Hara's chrome-ya" (test game 2026-12-27: the player was inside, the game wasn't).
    # "Mama Sato's noodle bar" became a second place, and she was not in it (live, 2027-01-01).
    return _SATOS.sub("mama sato's izakaya", _normalize(text).replace("’", "'").replace("hara's chrome-ya", "hara's clinic"))


@functools.cache
def _keys() -> list[tuple[str, str]]:
    """(normalized name or alias, canonical name), longest first."""
    world = kuroshio()
    keys = [(_norm(n), e.name) for e in world.districts + world.places for n in (e.name, *e.aliases)]
    slugs = tuple(_slugs())
    for slug in slugs:
        name = design_name(slug)
        if name and _norm(name) not in {k for k, _ in keys}:
            keys.append((_norm(name), name))
    keys += [(word, design_name(slug)) for word, slug in _last_words(slugs).items()]  # "the izakaya"
    return sorted(set(keys), key=lambda k: -len(k[0]))


# Place names that are also everyday words: in the model's prose they count only capitalised. The Ring Line's own
# card calls it "the commuter loop", and soak run 2026-11-18 drifted to The Loop from a train scene.
_EVERYDAY = {"loop": "Loop"}


def _named(key: str, t: str, raw: str, cased: bool) -> bool:
    if not re.search(rf"(?<!\w){re.escape(key)}(?!\w)", t):
        return False
    word = _EVERYDAY.get(key.removeprefix("the "))
    return not (cased and word) or re.search(rf"(?<!\w){word}(?!\w)", raw) is not None


def known_place(text: str | None, cased: bool = True) -> str | None:
    """The known place named in the text, longest name first ("Ikebe Low - Old Hara's clinic" -> the clinic).
    cased=False for a player's typed move, where "the loop" means the place."""
    raw = (text or "").split(" · ")[-1]  # a player's own place: its district
    t = _norm(raw)
    return next((name for key, name in _keys() if _named(key, t, raw, cased)), None)


def places_in(text: str | None) -> set[str]:
    """Every known place the text names, by any of its names ("the izakaya" -> Mama Sato's izakaya)."""
    raw = text or ""
    t = _norm(raw)
    return {name for key, name in _keys() if _named(key, t, raw, True)}


# What people type: "go docks", "I go to the shrine". Only in a player's own move; in the story "the club" can be any club.
_SHORT = {"docks": "Kuroshio Docks", "shrine": "Low-city shrine", "club": "Club stage", "karaoke": "Jun Arakawa's karaoke box", "karaoke box": "Jun Arakawa's karaoke box",
          "karaoke bar": "Jun Arakawa's karaoke box"}


def _short(text: str) -> str | None:
    m = re.match(r"(?:the |a )?(" + "|".join(sorted(_SHORT, key=len, reverse=True)) + r")(?=\W*$|[,.;!?]|\s+(?:and|to|alone|by|with|again|now|then|for)\b)", _norm(text).strip())
    return _SHORT[m[1]] if m else None


_WHOSE = re.compile(r"((?:[^\W\d_]+ ){0,2}[^\W\d_]+)'s?(?: (?:own |old |little )?(?:karaoke(?: (?:box|bar|place|room))?|box|place|spot|shop|store|workshop|garage|clinic|office|bar|club|room|pier|shrine|stage|yard))?"
                    r"(?=\W*$|[,.;!?]|\s+(?:and|to|alone|by|with|again|now|then|for|tonight)\b)")


def _whose(text: str) -> str | None:
    """"I go to Jun's karaoke box": nowhere, so the story made a second one at the docks and the rematch was off (live, 2027-01-02).
    "Hara's", "Goro's place": the place somebody runs, or where they mostly are."""
    from narrator import clock
    from narrator.world import _design_places, _mentions  # world -> place_art -> movement would loop at import time
    m = _WHOSE.match(_norm(text).strip().removeprefix("the "))
    npc = m and next((n for n in kuroshio().npcs if _mentions(n, m[1])), None)
    if not npc:
        return None
    own = next((p for p in _design_places() if _mentions(npc, _normalize(p))), None)
    usual = list(clock._where_table().get(npc.name, {}).values())
    return known_place(own, cased=False) or (max(usual, key=usual.count) if usual else None)


_CARRY = re.compile(r"(?:^\W*(?:(?:i|we)\s+)?|\band\s+(?:then\s+)?(?:i\s+)?)(?:carry|bring|take|haul|deliver)\b(?:[^.!?]|\bmr\.){0,40}?\bto\s+(.+)")


def destination(action: str) -> str | None:
    """The known place the action moves the player to, or None when it doesn't clearly move them."""
    t = _norm(action)
    move = _MOVE.search(t)
    if not move:
        # "carry the case to Mama Sato's": the story went there and the game stayed on the pier (playthrough 2026-12-28).
        carry = _CARRY.search(_norm(re.sub(r'"[^"]*"', " ", action)))
        to = carry.group(1).removeprefix("the ") if carry else ""
        return next((name for key, name in _keys() if re.match(rf"{re.escape(key.removeprefix('the '))}(?!\w)", to)), None) or (_whose(to) if to else None)
    tail = t[move.end():]
    toward = _TOWARD.search(tail)
    rest = tail[toward.end():] if toward else tail
    return known_place(rest, cased=False) or (_short(rest) or _whose(rest) if toward else None)


# "((ooc: can we skip to the docks?))": "Sure, let's head to the docks", and nobody went anywhere (live, 2027-01-02).
_SKIP = re.compile(r"\b(?:skip|jump|cut|fast[- ]?forward|time[- ]?skip)\s+(?:ahead\s+|forward\s+|straight\s+|right\s+)?to\s+(?P<to>[^.?!()\[\]]+)", re.I)
_THERE = re.compile(r"^\W*(?:I\s+)?(?:go|walk|head|run|ride|drive|let['’]?s go|take me)\s+(?:over\s+|straight\s+|right\s+)?there(?:\s+(?:now|then|at once|right away))?\W*$", re.I)


def skip(text: str) -> str | None:
    """ "I go to the docks" for "can we skip to the docks?", when there is such a place."""
    m = _SKIP.search(text)
    return f"I go to {m['to'].strip()}" if m and destination(f"I go to {m['to'].strip()}") else None


def there(text: str, session, player_id: str) -> str | None:
    """Where "I go there" leads: the one place named since this player's last move. "" when nobody can tell. None: not such a move."""
    if not _THERE.match(text):
        return None
    last = next((i for i in range(len(session.log) - 1, -1, -1) if session.log[i].startswith(f"{player_id}: > ")), 0)
    named = {p for line in session.log[last:] if not line.startswith("[") for p in places_in(line)} - {session.location}
    return f"I go to {named.pop()}" if len(named) == 1 else ""


# Where a player lives: there was no such place, and "I go home and sleep" did nothing (live, 2026-12-29).
HOMES = {"streetkid": "Stacked block", "corpo": "Capsule tower", "nomad": "Harbor danchi", "tsukumogami": "Capsule tower"}
_HOME = re.compile(r"\b(?:go|goes|head|walk|return|get|run|ride|drive|leave|set off|(?:take|catch|hail|call|order|get|grab) (?:a|the) (?:taxi|cab|train))(?:\s+(?:back|straight|on|for|to))*\s+"
                   r"(?:home\b(?!\s+of\b)|my (?:own )?(?:home|room|place|flat|apartment|pod|bed)\b)", re.I)


# "I carry Mochi home in my jacket" ended in the izakaya (live, 2026-12-31). A person brought home goes to theirs.
_BRINGS_HOME = re.compile(r"\bI\s+(?:carry|bring|take)\s+(?!him\b|her\b|them\b|(?:the|a|an|this|that) (?:\w+ )?(?:man|woman|guy|stranger|drunk)\b)[^.!?,]{1,30}?\s+(?:back )?home\b", re.I)


def home(action: str, lifepath: str) -> str | None:
    """The player's own place, when the action goes there."""
    said = re.sub(r'["“][^"”]*["”]', " ", action)
    return HOMES.get(lifepath) if _HOME.search(said) or _BRINGS_HOME.search(said) and not any(_normalize(n.name).split()[-1] in _normalize(said).split() or _normalize(n.name).split()[0] in _normalize(said).split() for n in kuroshio().npcs) else None


# "I ask Old Hara", "I talk to Mama Sato": addressing someone who runs a place, from somewhere else.
_ADDRESS = re.compile(r"\b(?:ask|asks|tell|tells|talk(?:s)? (?:to|with)|speak(?:s)? (?:to|with)|greet|greets|visit|"
                      r"visits|show|shows|pay|pays|thank|thanks)\s+((?:\S+\s+){0,2}\S+)")


_FERRY = re.compile(r"\bi\s+(?:take|catch|board|ride|hop on|get on|step onto|jump on)\s+(?:the|a|an|any)\s+(?:(?!paper|toy|model|folded|wooden)[\w'’-]+\s+){0,2}?(?:ferry|boat)\b", re.I)
FERRY_NOTE = ("Engine: that was the harbour ferry, a small old boat with one lamp. The only one aboard besides the passengers is the ferryman, an old man nobody "
              "knows by name. Show the crossing in two sentences: black water, the city from outside. He says one short plain thing. Nobody else is there or speaks, by phone neither.")


def ferry(action: str, location: str | None) -> str | None:
    """"I take the ferry to wherever it goes" went nowhere, with Jun at the wheel (live, 2026-12-31). It crosses between two landings."""
    if not location or not _FERRY.search(re.sub(r'["“][^"”]*["”]', " ", action)):
        return None
    return "Hachi's pier" if location == "Kuroshio Docks" else "Kuroshio Docks"


def visit(action: str, location: str | None) -> str | None:
    """The place of the keeper the action addresses, when the player is elsewhere: a tabletop GM's "you head over
    to the clinic". Soaks 2026-11-21 turn 13 (twice): "I ask Old Hara about my optics" from the izakaya had the
    narrator walk Rin into the clinic, but the game never moved her."""
    from narrator.world import _mentions, _venues  # world -> place_art -> movement would loop at import time

    if not location:
        return None
    address = _ADDRESS.search(_norm(action))
    if not address:
        return None
    world = kuroshio()
    keeper = next((n for n in world.npcs if _mentions(n, address.group(1))), None)
    venue = _venues(world).get(keeper.name) if keeper else None
    if not venue or venue.lower() in location.lower():
        return None
    return known_place(venue, cased=False)


# "I go and find Jun", "I look for Old Hara": the player's own search, not "I ask where to find Jun" or "find out".
_SEEK = re.compile(r"^\W*(?:(?:i|we)\s+)?(?:(?:then|now|just|want to|try to|decide to)\s+)?"
                   r"(?:(?:go|goes|head|heads|leave|leaves|set)\s+(?:off\s+|out\s+|back\s+)?(?:and\s+|to\s+)?(?:see|visit|find|meet|look for)"
                   r"|finds?|looks? for|search(?:es)? for|tracks? down|meets?|visits?)\s+(?!out\b)((?:\S+\s*){1,3})")


# "I take the case to Jun": the trip is the point (test game 2026-12-27: the player stayed at the docks).
_DELIVER = re.compile(r"^\W*(?:(?:i|we)\s+)?(?:take|bring|carry|deliver|go|head|walk|run|drive|ride|return)s?\b(?!\s+up\b)[^.!?]{0,40}?\b(?:to|back to)\s+((?:\S+\s*){1,3})")


def seek(action: str, session) -> str | None:
    """Where the person the player goes looking for is right now: the hour's schedule, their own place, or their home
    district. Beginner playtest 2026-12-27: "I go and find Jun" was ignored and the last scene played again."""
    from narrator import clock
    from narrator.world import _design_places, _mentions

    parts = [_norm(part) for part in re.split(r"(?<=[.!?])\s+|\s+and\s+(?=(?:then\s+)?(?:bring|take|carry|deliver|look for|search for|find)\b)", re.sub(r'["“][^"”]*["”]', " ", action).strip(" >"))]  # "No questions. I take the case straight to Jun." (live, 2027-01-01)
    search = next(filter(None, map(_SEEK.search, parts)), None)  # before "I go to the street" (live, 2027-01-02)
    m = search or next(filter(None, map(_DELIVER.search, parts)), None)
    if not m or not session.location:
        return None
    # "to Jun" goes to him; "to remember Jun" doesn't: a delivery's name comes straight after "to".
    world, words = kuroshio(), m.group(1)
    first = words.split()[0].strip(".,!?")
    npc = next((n for n in world.npcs if _mentions(n, words)
                and (search or first in _normalize(" ".join((n.name, *n.aliases))).split())), None)
    if npc is None:
        met = next((n for n in session.people if re.search(rf"\b{re.escape(_norm(n))}\b", words)), None)
        place = session.people[met].get("place") if met and met not in session.present else None
        return place if place != session.location else None
    if npc.name in session.present:
        return None
    own = next((p for p in _design_places() if _mentions(npc, _normalize(p))), None)
    place = clock.where(session, npc.name) or known_place(own, cased=False) or npc.home
    if not place or place == session.location or (place == npc.home and home_district(session.location) == place):
        return None
    return place


def home_district(place: str | None) -> str | None:
    from narrator.world import _where
    d = _where(kuroshio(), place)[1]
    return d.name if d else None


def wanders(action: str, here: str | None, place: str | None) -> bool:
    """The story would carry the player to another district though the action never asked to move (soak 2026-11-24
    turn 33: "I ask around where Jun is" walked Rin across the city)."""
    if not place or destination(action) or _MOVE.search(_norm(action)):
        return False
    a, b = home_district(here), home_district(place)
    return bool(a and b and a != b)


_OUTSIDE = re.compile(r"(?:^\W*(?:i\s+)?|\bi\s+|\band\s+)(?:(?:walk|step|go|head|run|storm)\s+(?:back\s+)?(?:out|outside)(?:\s+(?:into|in|onto|to)\s+the\s+(?:rain|street|night|alley|cold|city))?"
                      r"|leave(?:\s+the\s+(?:room|bar|building|place|clinic|hall))?)(?=\W*$|[.,;!]|\s+(?:and|laughing|without)\b)", re.I)


def outside(action: str, location: str | None) -> str | None:
    """ "I walk out into the rain and laugh": the game stayed in the back room, and its people went on talking (live, 2026-12-31)."""
    street = home_district(location)
    return street if street and street != location and _OUTSIDE.search(re.sub(r'["“][^"”]*["”]', " ", action)) else None
