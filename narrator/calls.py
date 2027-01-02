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
