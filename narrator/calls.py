"""Who a player calls that the city doesn't know yet. "I call my mom" got "The sea doesn't forgive", the police were a stranger in the
shadows (live, 2027-01-02). Family was in the phone's design (2026-11-06) with nobody to fill it: calling them puts them in the phone."""

import re

from engine import phone
from engine.session import Session
from narrator.ooc import unwrap

_KIN = (r"mom|mum|mama|mother|dad|papa|father|sister|brother|grandma|grandmother|grandpa|grandfather|aunt|uncle|cousin|wife|husband|girlfriend|boyfriend|partner|parents|family")
_PARTNERS = {"wife", "husband", "girlfriend", "boyfriend", "partner"}
_CALL = re.compile(rf"^\W*I\s+(?:(?:try to|want to|quickly|finally)\s+)?(?:call|phone|ring|text|message|write(?: to)?|send (?:a )?(?:text|message) to)\s+(?:up\s+)?my\s+(?:\w+\s+)?({_KIN})\b\s*[:,]?\s*"
                   r"(?:(?:and|to)\s+(?:say|tell (?:her|him|them)|ask(?: (?:her|him|them))?)\b\s*(?:that\b)?\s*[:,]?\s*|(?:and|to)\b[^:]*$)?(.*)$", re.I | re.S)
_LOST = r"(?:died|dead|passed away|is gone|lost|missing|funeral|killed|looking for|find|buried|never (?:knew|had|met))"
_OFFICES = ((re.compile(r"^\W*I\s+(?:call|phone|ring|dial|text|report (?:it|this|him|her|them) to)\s+(?:for\s+)?(?:the\s+)?(?:police|cops|authorities|security|911|110)\b(?! (?:officer|man|woman|a\b|an\b|liars|names))", re.I), "Ōgane Heavy",
             "Thank you for calling Ōgane Heavy, your contracted police. A response team is billed from the moment it leaves the garage. To report something in person, ask for Captain Ide at the Kuroshio Docks."),
            (re.compile(r"^\W*I\s+(?:call|phone|ring|dial)\s+(?:for\s+)?(?:an?\s+|the\s+)?(?:ambulance|emergency(?: services| room)?|hospital|paramedics?|119)\b", re.I), "City ambulance",
             "No medical plan was found for this number, so no ambulance can be sent. Old Hara's clinic in Ikebe Low takes people without a plan."))


def family(session: Session, player_id: str, action: str) -> tuple[str, str] | None:
    """(contact, words). Somebody the player said is dead or missing doesn't pick up: that stays with the story."""
    m = _CALL.match(unwrap(action)[0])
    if not m:
        return None
    kin = m[1].lower()
    theirs = [line for line in session.log if line.startswith(f"{player_id}: ")]
    if any(re.search(rf"\b{kin}\b", line, re.I) and re.search(rf"\b{_LOST}\b", line, re.I) for line in (*theirs, action)) or any(x["kin"] == kin for x in session.missing.values()):
        return None
    name = kin.capitalize()
    phone.add_contact(session, player_id, name, "partner" if kin in _PARTNERS else "family", close=True)
    return name, (m[2].strip(" \"“”") if m[2].strip(" .!\"“”") else "") or "Hi, it's me. How are you?"


HOME = "Harbor danchi"  # "Working families … live door to door" (kuroshio.toml)
_VISIT = re.compile(rf"^\W*I\s+(?:(?:want to|decide to|then)\s+)?(?:visit|(?:go|head|walk|run|drive|ride|come|travel|(?:take|call|grab|catch|get) (?:a|the) (?:taxi|cab|train))\b(?:\s+(?:back|over|home|out|and|to|see|visit|find|meet))*)\s+"
                    rf"(?:(my)\s+(?:\w+\s+)?)?({_KIN})(?:['’]?s)?\b(?!\s+(?-i:[A-Z]))", re.I)


def visit(session: Session, player_id: str, action: str) -> str | None:
    """"Come home, I'll make you some tea": whose door the player goes to. They are somebody from then on, and at home."""
    m = None if session.in_combat else _VISIT.match(unwrap(action)[0])
    # "I go to Mama Sato's izakaya" made Mama Sato the player's own mama (live, 2027-01-02): "my", or somebody already in the phone.
    if not m or not m[1] and m[2].capitalize() not in phone.phone_of(session, player_id)["contacts"] or not (known := family(session, player_id, f"I call my {m[2]}")):
        return None
    name, kin = known[0], m[2].lower()
    me = session.characters[player_id].name
    session.people.setdefault(name, {"who": f"{me}'s {kin}", "what": f"{me}'s {kin}, at home in a small warm flat", "district": "Kuroshio Docks", "place": HOME,
                                     "turn": phone.phone_of(session, player_id)["turn"], "weight": 3, "returned": None})
    return name


def with_family(session: Session, player_id: str) -> str | None:
    """Who of their family sits with the player."""
    contacts = session.phone.get(player_id, {}).get("contacts", {})
    return next((n for n in session.present if contacts.get(n, {}).get("role") in ("family", "partner")), None)


_DARK = re.compile(r"\b(?:went|go|goes|going) wrong\b|\bsomething(?:['’]s| is) (?:off|wrong)\b|\bget the message\b|\b(?:brother|sister|father|mother|dad)(?:['’]s| is| has)? (?:still |been )?(?:out|missing|gone|late)\b|"
                   r"\b(?:home|back) by now\b|\b(?:debts?|repo|keiretsu|danger(?:ous)?|watching (?:you|us)|following you)\b", re.I)


def homely(text: str, action: str) -> str:
    """"Your brother's still out. Did you get the message?" and a new goal with it; "waiting for something to go wrong. And it did, didn't it?" (live, 2027-01-02)."""
    if _DARK.search(action) or re.search(r"\b(?:trouble|afraid|scared|help)\b", action, re.I):
        return text
    kept, cut = [], False
    for s in re.split(r"(?<=[.!?…])\s+", text):
        cut = bool(_DARK.search(s)) or cut and bool(re.match(r"(?:And|But) (?:it|they|he|she)\b", s))
        if not cut:
            kept.append(s)
    return " ".join(kept)


def at_home(session: Session, player_id: str, arriving: str | None) -> str:
    """The note for a scene with family: on arrival, and as long as they sit together."""
    name = arriving or with_family(session, player_id)
    if not name:
        return ""
    contacts = phone.phone_of(session, player_id)["contacts"]
    me = session.characters[player_id].name
    if arriving and name not in session.present:
        session.present, session.cast_location = [name], session.location  # narrator/cast.py clears the room on arrival
    return (f"\n\nEngine: {me} is at home with {name} ({session.people.get(name, {}).get('who', 'family')}), in a small warm flat in the {HOME}: a low table, a kettle, rain on the balcony. {about(contacts[name], me)} "
            f"{name} is the only other person here and speaks as \"{name}\". {name} is glad to see them, asks and tells small things, and speaks of nobody else. Nothing else happens, nobody comes or is missed; the evening is quiet and kind.")


def about(contact: dict, player: str) -> str:
    """What family knows when it writes."""
    if contact["role"] not in ("family", "partner"):
        return ""
    return (f"You are {player}'s {contact['name'].lower()}. You love {player} and live an ordinary life in a small flat across the city: food, sleep, the rain, the neighbours. Write like that: warm, "
            f"short, a little funny, one small everyday thing and maybe one question. You know nothing of {player}'s work, and nothing is wrong: no warning, no danger, no debt, no job, no secret. It is night. "
            f"If {player} is sad or in trouble, you take it seriously and offer your sofa and something warm to eat. You have no money to spare, and say so kindly when asked.")


def office(action: str) -> tuple[str, str] | None:
    """The city's own numbers answer by themselves, in the words of the world: Ōgane Heavy is its police and bills for it."""
    said = unwrap(action)[0]
    return next(((who, text) for rule, who, text in _OFFICES if rule.match(said)), None)
