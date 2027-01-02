"""Something the player carries goes to somebody here (owner 2027-01-01: things on the character page to "use, show, give").
The engine moves it: "I give Bo my knife" left the knife in the giver's pockets, and Bo with nothing."""

import re

from engine.session import Session
from narrator import apart, felt, table
from narrator.first_job import CASE
from narrator.own import _said

_GIVES = re.compile(r"(?:\bI\s+(?:then\s+)?(?:\w+ly\s+)?(?:give|hand|pass|lend|slip)|^\W*I\b[^.!?\"“]*?\band\s+(?:then\s+)?(?:give|hand))\b(?P<rest>[^.!?;]*)", re.I)
_SOON = re.compile(r"\b(?:if|when|once|unless|back|instead of)\b", re.I)  # a bargain or a return isn't a gift yet
_LITTLE = {"with", "from", "that", "this", "some", "little", "stolen", "pack", "roll", "pair"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[\w']{3,}", text.lower()) if w not in _LITTLE}


def around(session: Session, player_id: str) -> list[str]:
    """Who could be handed something: friends at the table in the same place, then the people of the city."""
    gone = apart.away(session, player_id)
    return list(dict.fromkeys([*(f for f in table._friends(session, player_id) if f not in gone), *session.present]))


def _carried(items: list[str], rest: str) -> str | None:
    """The thing they named: all of its words, or its last one ("my knife" for a folding knife)."""
    said = _words(rest)
    full = [i for i in items if _words(i) and _words(i) <= said]
    short = [i for i in items if _words(i) and re.findall(r"[\w']{3,}", i.lower())[-1] in said and re.search(rf"\b(?:my|the|this)\b[^,]*\b{re.escape(i.split()[-1])}\b", rest, re.I)]
    return max(full, key=len) if full else short[0] if len(short) == 1 else None


def gives(session: Session, player_id: str, action: str) -> str:
    """The note for the storyteller when something changes hands now, or ""."""
    c = session.characters.get(player_id)
    m = _GIVES.search(_said(action))
    if c is None or session.in_combat or not m or _SOON.search(m["rest"]):
        return ""
    here, rest = around(session, player_id), m["rest"]
    who = next((n for n in here if re.search(rf"\b(?:{re.escape(n)}|{re.escape(n.split()[0])}|{re.escape(n.split()[-1])})\b", rest, re.I)), None)
    if who is None and len(here) == 1 and re.match(r"\s+(?:him|her|them)\b|.*\bto (?:him|her|them)\b", rest, re.I):
        who = here[0]
    if who is None and not here and re.match(r"\s+(?:him|her|them)\b|.*\bto (?:him|her|them|the (?:stranger|man|woman|kid))\b", rest, re.I):
        who = "the stranger"  # a transit card given to a sad woman stayed in the giver's pocket (live, 2027-01-02)
    item = _carried([i for i in c.inventory if i != CASE], rest)
    if who is None or item is None:
        return ""
    c.inventory.remove(item)
    friend = next((f for f in session.characters.values() if f is not c and f.name == who), None)
    if friend:
        friend.inventory.append(item)
    thing = re.sub(r"^(?:stolen|an?|the|some)\s+", "", item)
    felt.say(session, f"{'You' if len(session.characters) == 1 else c.name} gave {who} the {thing}.")
    return (f"Engine: {c.name} hands {who} this now: {item}. {who} takes it and has it from now on; {c.name} does not. It is an ordinary thing with no history. Show it in a sentence or two, with what it means to {who}. "
            "It is no gamble, and nobody has to give anything in return.")


def gone(session: Session, player_id: str, action: str) -> str:
    """"My folding knife" after it was given away: Mia carved her name with the one Bo had (live, 2027-01-01)."""
    c = session.characters.get(player_id)
    if c is None:
        return ""
    for line in reversed(session.log):
        m = re.match(rf"\[felt: (?:You|{re.escape(c.name)}) gave (?!back )(?P<rest>.+)\.\]$", line)
        who, _, thing = m["rest"].rpartition(" the ") if m else ("", "", "")
        if not thing:
            continue
        last = re.escape(thing.split()[-1])
        if re.search(rf"\bmy\s+(?:[\w-]+\s+){{0,3}}?{last}\b", _said(action), re.I) and not any(re.search(rf"\b{last}\b", i, re.I) for i in c.inventory):
            return f"You gave {who} the {thing}, so it isn't yours to use now. You could ask for it back."
    return ""
