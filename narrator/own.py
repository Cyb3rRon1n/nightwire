"""A place of the player's own: a stall, a bar, a garage. Test game 2026-12-29: Theo opened a noodle stall, the story loved it
and the game forgot it. The owner: some players like to own their own business. Any player can open one, whatever they
picked at the start. The engine keeps its name, district and regulars; there is no money to count. No model calls."""

import re

from engine import phone
from engine.session import Session
from narrator.world import kuroshio

SEP = " · "  # "Theo's Noodles · Ikebe Low": everything that looks a place up reads the part after it (world.py, movement.py)
OPEN, SERVE, REGULARS = "Open a place of your own", "Serve the first customer at your own place", "Win three regulars at your own place"
GOALS = (OPEN, SERVE, REGULARS)
ENOUGH = 3
_KIND = (r"noodle stall|food truck|tea ?house|book ?shop|book ?store|barber ?shop|repair shop|stall|shop|store|bar|caf[eé]|restaurant|diner|izakaya|clinic|garage|"
         r"workshop|studio|club|stand|booth|kiosk|parlou?r|arcade|bakery|salon|gallery|gym|dojo|agency|office|business|hotel|inn")
_OPENS = r"(?:open(?: up)?|start(?: up)?|set up|found|launch|run|build)"
_WHAT = rf"(?:a|an|my|my own|our|our own)\s+(?P<kind>(?:[\w'’-]+\s+){{0,3}}?(?:{_KIND}))\b(?!\s*(?:door|window|fight|brawl|tab|menu|cabinet|safe))"
_OPEN = re.compile(rf"^\W*(?:i|we)\s+(?:[\w\s'’,-]{{0,40}}?\band\s+(?:i\s+)?)?{_OPENS}\s+{_WHAT}", re.I)
_WISH = re.compile(rf"\bi\s+(?:want to|would like to|.d like to|decide to|will|.m going to)\s+(?:{_OPENS}|own|have)\s+{_WHAT}", re.I)
_NAME = re.compile(r"(?:\bcalled|\bnamed|\b(?:call|name|rename)\s+(?:it|(?:my|the|our)\s+[\w'’-]+)(?:\s+to)?)\s+"
                   r"(?:[\"“](?P<quoted>[^\"”]{2,40})[\"”]|(?P<plain>[\w'’&-]+(?:\s+(?!and\b|then\b|in\b|on\b|at\b|by\b|near\b|because\b)[\w'’&-]+){0,4}))", re.I)
_BACK = re.compile(r"\b(?:go|goes|head|walk|return|get|run|ride|hurry|come)\b[^.!?]{0,30}?\b(?:to|for|back|into|inside)\b", re.I)
_SERVES = re.compile(r"\b(?:serv|sell|cook|pour|brew|mix|mak|fix|repair|cut|patch|treat|teach|train|welcom|greet|offer|hand|open)(?:e|es|s|ing)?\b", re.I)

_WORKS = re.compile(r"^\W*(?:i|we)\s+(?:then\s+)?(?:set up|open(?: up)?|clean|sweep|close(?: up)?|work (?:at|in|behind)|cook (?:at|in)|sell (?:[\w'’-]+\s+){0,3}(?:at|from)|stand (?:at|in|behind))\b", re.I)
_OUT = re.compile(r"\b(?:throw|kick|toss|show|send|put|push)\s+(?P<who>(?!it\b|the (?:trash|garbage|rubbish|bottle|dish))[\w' ]{2,30}?)\s+out\b", re.I)
_MAY_I = re.compile(r"\b(?:who|whom|how much|do i|must i|have to|need to|need a|allowed)\b[^.!]*\b(?:pay|rent|permit|licen[cs]e|permission|allow(?:s|ed)?|envelope)\b|\b(?:permit|licen[cs]e|protection money)\b", re.I)


def _said(action: str) -> str:
    """Without what is only spoken."""
    return re.sub(r'["“][^"”]*["”]', " ", action)


def _clean(name: str) -> str:
    return " ".join(re.sub(r"[^\w'’&\- ]", " ", name).split())[:40].strip()


def of(session: Session) -> dict | None:
    """The place the players stand in, when it is one of theirs."""
    return next((v for v in session.venues.values() if session.location == where(v)), None)


def where(venue: dict) -> str:
    return f"{venue['name']}{SEP}{venue['district']}"


def stays(session: Session, place: str) -> bool:
    """The model names the district while the players stand in their own place there: they have not left it."""
    from narrator import found  # lazy: it reads this
    v = of(session) or found.of(session)
    return bool(v) and (place == v["district"] or _bare(place) in (_bare(v["name"]), _bare(where(v))))


def _bare(place: str) -> str:
    """"Last Drop" is The Last Drop: the owner stood in no bar of theirs any more, and nobody was ever served (live, 2027-01-01)."""
    return re.sub(r"^the ", "", " ".join(re.findall(r"[\w&]+", place.lower())))


def opens(session: Session, player_id: str, action: str) -> str:
    """The player opens a place. Returns the note for the storyteller, or "" when they don't."""
    from narrator.movement import home_district, known_place  # lazy: movement reads the world, which reads SEP
    c = session.characters.get(player_id)
    if c is None or player_id in session.venues or session.in_combat:
        return ""
    m = _OPEN.search(_said(action)) or (_WISH.search(_said(action)) if c.aim == "own" else None)
    if m is None:
        return ""
    district = home_district(known_place(_said(action)[m.end():], cased=False)) or home_district(session.location)
    if not district:
        return ""
    first, kind = c.name.split()[0], " ".join(re.sub(r"\b(?:small|little|tiny|own|new|big)\b", " ", m["kind"], flags=re.I).split()).lower()
    named = _NAME.search(action)
    name = _clean((named["quoted"] or named["plain"]) if named else "") or _clean(f"{first}'s {kind}")
    session.venues[player_id] = {"name": name, "kind": kind, "district": district, "guests": [], "served": False, "coming": None, "new": True}
    session.location = where(session.venues[player_id])
    session.log.append(f"[moved: {session.location} (action)]")
    if not c.aim:
        c.aim = "own"
    return (f"Engine: {c.name} opens {name} now, their own {kind} in {district}. It is really theirs. Show it in its first minute: how small it "
            "is, one thing in it only they would have put there, its light on the wet street. Somebody passing slows down to look. "
            "Nobody threatens, asks for money or a permit, or offers work.")


def rename(session: Session, player_id: str, action: str) -> None:
    v, m = session.venues.get(player_id), _NAME.search(action)
    if not v or not m or not re.match(r"(?:re)?name|call", m.group(0), re.I) or m.group(0).lower().startswith(("called", "named")):
        return
    target = re.search(r"\b(?:my|the|our)\s+([\w'’-]+)", m.group(0), re.I)
    here = session.location == where(v)
    if target and target[1].lower() not in (*v["kind"].split(), "place") or not target and not here:
        return
    v["name"] = _clean(m["quoted"] or m["plain"]) or v["name"]
    if here:
        session.location = where(v)


def _mine(v: dict) -> str:
    return rf"\bmy (?:own )?(?:[\w'’-]+ )?(?:{re.escape(v['kind'])}|{re.escape(v['kind'].split()[-1])}|place|shop|business)\b"


def going(session: Session, player_id: str, action: str) -> str | None:
    """ "I go back to my stall", "I head to Theo's Noodles". Your own first, then a friend's by its name."""
    said = _said(action)
    if (v := session.venues.get(player_id)) and _WORKS.search(said) and re.search(_mine(v), said, re.I):
        return where(v)  # "I set up my stall and cook the first bowl", said in Mama Sato's bar: they stayed there all night (live, 2026-12-31)
    move = _BACK.search(said)
    if not move:
        return None
    tail = said[move.start():]
    if v and re.search(_mine(v), tail, re.I):
        return where(v)
    return next((where(o) for o in session.venues.values() if o["name"].lower().replace("’", "'") in tail.lower().replace("’", "'")), None)


def _next_guest(session: Session, venue: dict) -> str | None:
    """Somebody from the neighbourhood first."""
    away = {"Jun Arakawa", "Mama Sato", *venue["guests"], *(c.name for c in session.characters.values())}
    people = [n for n in kuroshio().npcs if n.name not in away and n.home]
    return next((n.name for n in sorted(people, key=lambda n: n.home != venue["district"])), None)


def serves(session: Session, player_id: str, action: str) -> str:
    """Work behind their own counter: who comes in. Returns the note for the storyteller, or ""."""
    v = session.venues.get(player_id)
    if not v or v["new"] or session.location != where(v) or session.in_combat:
        return ""
    c = session.characters[player_id]
    if _MAY_I.search(action):  # "I ask who I have to pay to sell food here" got "make it smell like home" (live, 2026-12-31)
        return (f"Engine: somebody who works on this street answers {c.name} plainly: no permit, no rent for a spot this small. Once a month the Kuze-gumi "
                "send a polite man who collects an envelope from every door, and he leaves new places alone until they have regulars. Nobody asks for money tonight.")
    if m := _OUT.search(_said(action)):  # a bad roll, and the owner could not show somebody the door of their own bar (live, 2027-01-01)
        who = m["who"].strip()
        mate = next((o.name for p, o in session.characters.items() if p != player_id and o.name.split()[0].lower() in who.lower().split()), None)
        return (f"Engine: it is {c.name}'s place, so {mate or who} is out on the wet street now, the door shut behind them. No blow lands and nobody is hurt. "
                + (f"{mate} is another player and decides what they do or say next." if mate else "They may grumble, and they go."))
    if not _SERVES.search(_said(action)):
        return ""
    friend = next((o.name for p, o in session.characters.items() if p != player_id and re.search(rf"\b{re.escape(o.name.split()[0])}\b", action)), None)
    if friend:  # Bo sat there and ordered, and "a stranger from the street, no name given" was served (live, 2027-01-01)
        v["coming"] = None if v["served"] else "somebody"
        return (f"Engine: {friend}, another player, is the customer at {v['name']}. {c.name} serves {friend}. Show what {friend} gets: how it looks, smells and steams. "
                f"{friend} decides for themselves what they say and think of it. Nobody else comes in, nobody offers work or threatens.")
    if not v["served"]:
        v["coming"] = "somebody"
        return (f"Engine: the first customer ever comes into {v['name']}: a stranger from the street, tired, no name given. {c.name} serves them. Show "
                "what they get, the first taste or look, and one small thing that says they are glad they stopped. They leave satisfied.")
    guest = _next_guest(session, v) if len(v["guests"]) < ENOUGH else None
    if guest is None:
        old = v["guests"][len(session.log) % len(v["guests"])] if v["guests"] else ""
        return (f"Engine: a busy hour at {v['name']}. {old}, a regular, sits in the usual spot and tells {c.name} one new small thing about the "
                "day. Nobody offers work or threatens.") if old else ""
    v["coming"] = guest
    if guest not in session.present:  # they do come in: "Hachi is not here and can't speak" made every regular silent (live, 2026-12-31)
        session.present.append(guest)
    return (f"Engine: {guest} comes into {v['name']} for the first time, as a customer, off duty. {c.name} serves them. {guest} says one short true "
            "thing about their own day, in their own voice, and means to come back. Nobody offers work or threatens.")


def guest(session: Session, player_id: str | None) -> tuple[str, str] | None:
    """Who comes in this turn, by name, and what is asked of them: they sat down unnamed and silent, and "Captain Ide is now
    a regular" came out of nowhere (live, 2026-12-31)."""
    v, c = session.venues.get(player_id or ""), session.characters.get(player_id or "")
    if not v or not c or session.location != where(v) or v["coming"] not in {n.name for n in kuroshio().npcs}:
        return None
    return v["coming"], (f"You come into {v['name']}, a {v['kind']}, for the first time, off duty and tired. {c.name} serves you and you like it. "
                         "You are the customer: you don't serve, and you say nothing about other customers. "
                         "Tell them one small ordinary thing about your day. No work, no warnings, no bargains.")


def line(session: Session) -> str:
    """For the storyteller, every turn: whose place it is."""
    out = []
    for p, v in session.venues.items():
        if p in session.characters:
            regulars = f" Regulars: {', '.join(v['guests'])}." if v["guests"] else ""
            here = " They are in it now, behind their own counter." if session.location == where(v) else ""
            out.append(f"{session.characters[p].name} owns {v['name']}, a {v['kind']} in {v['district']}; everybody treats it as theirs.{regulars}{here}")
    return " ".join(out)


_FIRST, _NEXT = "I serve the first customer.", "I serve the next customer."


def place_of(session: Session, player_id: str, tapped: str) -> str | None:
    v = session.venues.get(player_id)
    return where(v) if v and tapped in (_FIRST, _NEXT) else None


def suggest(session: Session, goal: str, player_id: str | None = None) -> str | None:
    if goal == OPEN:
        return "I open a small noodle stall here."
    v = session.venues.get(player_id) or next(iter(session.venues.values()), None)
    if goal not in (SERVE, REGULARS) or v is None:
        return None
    if session.location != where(v):
        return f"I go to {v['name']}."
    return _FIRST if goal == SERVE else _NEXT


_AT_HOME = ("I ask the last customer how their night was.", "I change one small thing about the place, so it feels more like mine.",
            "I lean on the counter and listen to the street.", "I stand in the doorway and greet whoever walks by.",
            "I put up something on the wall that people will ask about.", "I give somebody who looks tired a seat, on the house.")


def options(session: Session) -> list[str]:
    """Something to do behind their own counter: the suggestions there were hidden blades and hacked cranes (test game 2026-12-29)."""
    if not of(session):
        return []
    n = sum(1 for l in session.log if not l.startswith("["))
    return [_AT_HOME[n % len(_AT_HOME)]]


def tick(session: Session, player_id: str, outcomes: list[str]) -> None:
    """End of the player's turn: the place is open, somebody was served, somebody comes back."""
    from narrator import felt, promises  # lazy: both read the first job, which reads aims
    v = session.venues.get(player_id)
    if v is None:
        return
    who = felt.you(session, player_id)
    if v["new"]:
        v["new"] = False
        if OPEN in session.active_objectives:
            promises.finish(session, OPEN, engine=True)
        session.active_objectives.append(SERVE)
        felt.say(session, f"{v['name']} is open. It belongs to {who}.")
        if "Mama Sato" in phone.phone_of(session, player_id)["contacts"]:
            text = (f"A {v['kind']}. Good. But it needs a real name, child. Something people can shout in the rain. Just say what you call it."
                    if v["name"].endswith(f"'s {v['kind']}") else
                    f"{v['name']}, is it? Good name. Sweep the front before you open, child. People look at the floor first.")
            phone.post(session, player_id, "Mama Sato", "Mama Sato", text, phone.phone_of(session, player_id)["turn"])
            session.log.append(f"[phone: Mama Sato: {text}]")
        return
    guest, v["coming"] = v["coming"], None
    if not guest or "failure" in outcomes:
        return
    if not v["served"]:
        v["served"] = True
        if SERVE in session.active_objectives:
            promises.finish(session, SERVE, engine=True)
        session.active_objectives.append(REGULARS)
        felt.say(session, f"First customer served at {v['name']}.")
        return
    v["guests"].append(guest)
    felt.say(session, f"{guest} is now a regular at {v['name']}. {len(v['guests'])} of {ENOUGH}.")
    felt.trust(session, player_id, phone.add_contact(session, player_id, guest), 1, f"a good hour at {v['name']}")
    if len(v["guests"]) >= ENOUGH:
        if REGULARS in session.active_objectives:
            promises.finish(session, REGULARS, engine=True)
        felt.say(session, f"People in {v['district']} give directions by {v['name']} now.")
