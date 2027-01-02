"""Somebody sad, and a player who sits down beside them. "I ask what happened" got "You came for the case. Jun's missing." (live, 2027-01-02):
the job swallowed a night that was about a stranger. They have their own small trouble, and it is the whole scene."""

import re
import zlib

from engine.session import Session
from narrator.movement import destination
from narrator.world import kuroshio

MARK = "has a trouble of their own"
_SAD = re.compile(r"\b(?:sad|lonely|crying|cries|weeping|in tears|upset|heartbroken|miserable|unhappy|looks? (?:lost|alone|down|worn out))\b", re.I)
_WHO = re.compile(r"\b(?:someone|somebody|anyone|anybody|person|stranger|woman|man|kid|boy|girl|old (?:lady|man))\b", re.I)
_JOB = re.compile(r"\b(?:case|job|jun|hachi|courier|smuggl\w*)\b", re.I)
_PRICE = re.compile(r"\b(?:pay|name) (?:the|a|your) price\b|\byou don['’]t (?:get to )?(?:ask|know)\b|^you ask\b|^you['’]re asking the wrong\b|^some things are enough\b|\brepo (?:crew|men)\b", re.I)
_TURNS = 7  # the one who was sad, and six moves with them
_TROUBLES = ("their dog of fourteen years died this morning and the flat is too quiet to go back to", "they cooked a birthday dinner and nobody came", "their mother no longer knew their name today, for the first time",
             "they were let go after nineteen years, by text message, and have not told their family", "the person they were going to marry left on the early train, and they still have both tickets",
             "it is a year tonight since their brother died, and they are the only one who remembered", "their daughter moved to another city and they said the wrong thing at the station")


def _named(action: str) -> bool:
    return any(re.search(rf"\b{re.escape(n.name.split()[-1])}\b", action) for n in kuroshio().npcs)


_WITH = re.compile(r"\b(?:take|bring|walk|lead|invite|help|buy|sit)\s+(?:with\s+)?(?:him|her|them|us)\b", re.I)  # "I take him to Mama Sato's": still the two of them (live, 2027-01-02)


def _ends(action: str) -> bool:
    return bool(_JOB.search(action)) or not _WITH.search(action) and (_named(action) or bool(destination(action)))


def begun(session: Session, player_id: str, action: str) -> str | None:
    """The move that found them, if they are still together."""
    if session.in_combat or _JOB.search(action) or _named(action) and not _WITH.search(action):
        return None
    said = [line.split(": ", 1)[1] for line in session.log if line.startswith(f"{player_id}: ")][-(_TURNS - 1):]
    for move in reversed([*said, action]):
        if _SAD.search(move) and _WHO.search(move):
            return move.lstrip("> ").strip()
        if _ends(move):
            return None
    return None


def note(session: Session, player_id: str, action: str) -> str:
    found = begun(session, player_id, action)
    if not found:
        return ""
    trouble = _TROUBLES[zlib.crc32(f"{session.session_id} {found}".encode()) % len(_TROUBLES)]
    return (f"\n\nEngine: the unhappy stranger with the player {MARK}: {trouble}. It is the whole scene, and those facts stay exactly as they are: no other version, nothing new since. They tell it bit by bit, in plain words, when asked or given time; kindness helps a little. "
            "They are nobody's messenger: no job, no debt, no crime, no danger, and nobody from the player's work is known to them. Stay with these two; keep it quiet and warm.")


def them(session: Session, trouble: str) -> str | None:
    """The sad one's name, once they have one; their trouble stays theirs."""
    if who := next((n for n in session.present if session.people.get(n, {}).get("trouble") == trouble), None):
        return who
    here = [n for n in session.present if n in session.people]
    if len(here) != 1:
        return None
    session.people[here[0]]["trouble"] = trouble
    return here[0]


def whose(session: Session, trouble: str, speaker: str) -> str | None:
    """Who says this line: a "stranger" is the sad one, and another walk-on has no part in it ("The repo crew stood on my stairs", live, 2027-01-02)."""
    who = them(session, trouble)
    if not who or speaker == who:
        return speaker
    return None if speaker in session.people or not re.search(r"\b(?:stranger|man|woman|person|figure|voice|kid)\b", speaker, re.I) or "," in speaker else who


def only_theirs(text: str) -> str:
    """Their words without the job in them."""
    return " ".join(s for s in re.split(r"(?<=[.!?…])\s+", text) if not _JOB.search(s) and not _PRICE.search(s))
