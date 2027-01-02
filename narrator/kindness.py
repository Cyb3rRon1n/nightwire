"""Somebody sad, and a player who sits down beside them. "I ask what happened" got "You came for the case. Jun's missing." (live, 2027-01-02):
the job swallowed a night that was about a stranger. They have their own small trouble, and it is the whole scene."""

import re
import zlib

from engine.session import Session
from narrator.cast import _player_turns
from narrator.movement import destination
from narrator.world import kuroshio

MARK = "has a trouble of their own"
_SAD = re.compile(r"\b(?:sad|lonely|crying|cries|weeping|in tears|upset|heartbroken|miserable|unhappy|looks? (?:lost|alone|down|worn out))\b", re.I)
_WHO = re.compile(r"\b(?:someone|somebody|anyone|anybody|person|stranger|woman|man|kid|boy|girl|old (?:lady|man))\b", re.I)
_JOB = re.compile(r"\b(?:case|job|jun|hachi|courier|smuggl\w*)\b", re.I)
_PRICE = re.compile(r"\b(?:pay|name) (?:the|a|your) price\b|\byou don['’]t (?:get to )?(?:ask|know)\b|\b(?:unless|until|if) you(?:['’]re willing to|['’]ll)? pay\b|^you want to know(?: more)?\?|^you ask\b|^you['’]re asking the wrong\b|^some things are enough\b|\brepo (?:crew|men)\b", re.I)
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


def _meets(session: Session, found: str, trouble: str) -> str | None:
    """Their own name from the first moment. The old woman spoke as Tetsu, a man at a vending machine, and was Tomoe an hour later (live, 2027-01-02)."""
    from narrator import people  # lazy: it reads the cast
    m = re.search(r"\b(old|elderly|young)?\s*(woman|lady|girl|man|boy|kid)\b", found, re.I)
    who = " ".join(w.lower() for w in (m[1], m[2]) if w) if m else "stranger"
    name = people.meet(session, f"{who} in tears", "sat with them on a bad night")
    if name:
        session.people[name]["trouble"] = trouble
        session.present = [n for n in session.present if n == name or n not in session.people]
    return name


def along(session: Session) -> list[str]:
    """Taken along to somewhere warm, they come in too."""
    now = _player_turns(session)
    return [n for n, p in session.people.items() if now - p.get("along", -9) <= 2]


_KIN = r"(?:gran\w*|mother|mum|mom|mama|father|dad|papa|parents|brother|sister|son|daughter|child|baby|wife|husband|partner|girlfriend|boyfriend|friend|uncle|aunt|dog|cat)"
_GONE = re.compile(rf"\bmy (?:\w+ )?{_KIN}\b[^.!?]*\b(?:used to|was called|would have been|died|dead|passed away|is gone|was killed|buried|grave|funeral)\b|"
                   rf"\b(?:I miss|in memory of|the (?:grave|funeral|death) of) my (?:\w+ )?{_KIN}\b", re.I)
GRIEF = "remembering somebody they have lost"


def grieves(session: Session, player_id: str, action: str) -> bool:
    """This turn or in the last two: "tonight would have been her birthday", and Hachi said "The sea's not forgiving, and neither am I." (live, 2027-01-02)."""
    mine = [line for line in session.log if line.startswith(f"{player_id}: > ")][-2:]
    return not session.in_combat and any(_GONE.search(t) for t in (action, *mine) if t)


CARE = "asks for nothing and is only being kind to"
_CARES = re.compile(r"\bhow (?:are you|have you been|(?:is|was) your (?:night|day))\b|\b(?:asked|ask) how (?:they|he|she|you) (?:are|is|feels?|were)\b|\bare you (?:ok|okay|alright|all right)\b|\b(?:eat|drink|sit) alone\b|"
                    r"\b(?:don['’]t|do not) want anything from (?:you|them|him|her)\b|\byou (?:look|sound|seem) (?:tired|sad|cold|lonely|worn out)\b|\b(?:just|only) (?:tea|company|a friend)\b|\bdo this again\b", re.I)


def cares(session: Session, action: str) -> str | None:
    """Who the player is being kind to: the one they name, else whoever here spoke last."""
    if session.in_combat or not _CARES.search(action):
        return None
    here = [n for n in session.present if n not in session.people]
    named = next((n for n in here if re.search(rf"\b{re.escape(n.split()[0])}\b", action)), None)
    return named or next((n for line in reversed(session.log) for n in here if line.startswith(f"{n}: ")), None)


def warms(session: Session, player_id: str, prompt: str) -> None:
    """An evening of tea, and Saeko trusted nobody more (live, 2027-01-02): the referee only counts it with one person in the room."""
    from engine import phone
    from narrator import felt  # lazy: it reads this
    m = re.search(rf"{CARE} ([^,]+), who sits", prompt)
    p = phone.phone_of(session, player_id) if m else None
    if p and (who := p["contacts"].get(m[1])) and p["turn"] - who.get("warmed", -9) >= 6:
        who["warmed"] = p["turn"]
        felt.trust(session, player_id, who, 0.5, f"a good moment with {felt.you(session, player_id)}")


def no_business(text: str) -> str:
    """Everything before the job: "If you want the case, you'll need to find Ryo Hanazawa" (Saeko at tea, live, 2027-01-02)."""
    said = re.split(r"(?<=[.!?…])\s+", text)
    stop = next((i for i, s in enumerate(said) if _JOB.search(s) or _PRICE.search(s)), len(said))
    return " ".join(said[:stop])


def note(session: Session, player_id: str, action: str) -> str:
    found = begun(session, player_id, action)
    if not found and grieves(session, player_id, action):
        return (f"\n\nEngine: {session.characters[player_id].name} is {GRIEF}. This is the whole scene: quiet and warm, nothing new happens, nobody else comes. Whoever is here really listens "
                "and answers about the one who is gone, kindly and in plain words, in their own way. Nobody is cold, warns, bargains, or speaks of work, debts or danger. Use only what the player has said about them.")
    if not found and (who := cares(session, action)):
        return (f"\n\nEngine: {session.characters[player_id].name} {CARE} {who}, who sits right here with them. {who} answers in person: surprised, guarded at first, and then honest about something small and true. "
                "No price, no case, no job, no lead, no errand and no other name comes up; the moment is all there is.")
    if not found:
        return ""
    trouble = _TROUBLES[zlib.crc32(f"{session.session_id} {found}".encode()) % len(_TROUBLES)]
    who = _meets(session, found, trouble) if found == action.lstrip("> ").strip() else them(session, trouble)
    if who and _WITH.search(action):
        session.people[who]["along"] = _player_turns(session)
        session.present = list(dict.fromkeys([*session.present, who]))
    named = f"Their name is {who}; only {who} tells it. " if who else ""
    return (f"\n\nEngine: the unhappy stranger with the player {MARK}: {trouble}. {named}It is the whole scene, and those facts stay exactly as they are: no other version, nothing new since. They tell it bit by bit, in plain words, when asked or given time; kindness helps a little. "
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
