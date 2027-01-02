"""Work that goes out into the city. A reporter asked for interviews, wrote an article about chrome debt and published it, and nobody
had read it (live, 2027-01-02). What is out is read from the story itself; nothing is stored."""
import re

from engine.session import Session
from narrator.ooc import unwrap

MARK = "goes out across the city tonight"
_WORK = r"(?:article|story|piece|report|exposé|interview|book|novel|zine|comic|manga|song|track|album|video|film|documentary|podcast|blog|poem|photos|pictures|column)"
_PUBLISH = re.compile(rf"\bI\s+(?:\w+ly\s+)?(?:publish|post|release|put out|print|upload|share|send out)\b[^.?!]*\b(?P<work>{_WORK})\b(?!\s+(?:with|to)\b)", re.I)
_ABOUT = re.compile(rf"\b{_WORK}\s+(?:about|on)\s+(?P<topic>(?!the record\b)[^.?!,\"“”]{{3,50}})", re.I)
_INTERVIEW = re.compile(r"\binterview\b|\bon the record\b|\bfor (?:my|an?|the) (?:article|story|piece|report|book|podcast|documentary|column|blog)\b", re.I)


def _moves(session: Session, player_id: str) -> list[tuple[int, str]]:
    return [(i, unwrap(line.partition(": ")[2])[0]) for i, line in enumerate(session.log) if line.startswith(f"{player_id}: > ")]


def _topic(session: Session, player_id: str, action: str = "") -> str:
    found = [m["topic"].strip() for text in (*(t for _, t in _moves(session, player_id)), action) if (m := _ABOUT.search(text))]
    return f" about {found[-1]}" if found else ""


def publishes(session: Session, player_id: str, action: str) -> str | None:
    """ "article about chrome debt", when it goes out now."""
    said, speech = unwrap(action)
    m = None if speech else _PUBLISH.search(said)
    return m and f"{m['work'].lower()}{_topic(session, player_id, said)}"


def out(session: Session, player_id: str) -> tuple[int, str] | None:
    return next(((i, f"{m['work'].lower()}{_topic(session, player_id)}") for i, text in reversed(_moves(session, player_id)) if (m := _PUBLISH.search(text))), None)


def note(session: Session, player_id: str, action: str) -> str:
    name, said = session.characters[player_id].name, unwrap(action)[0]
    if session.in_combat:
        return ""
    if work := publishes(session, player_id, action):
        return (f"\n\nEngine: {name}'s {work} {MARK}. Show one stranger close by who reads, hears or sees it, and what their face does. "
                "Whoever is here says one honest sentence about it. Nobody gives a task or names a next step.")
    if _INTERVIEW.search(said) and session.present:
        return (f"\n\nEngine: this is an interview{_topic(session, player_id, said)}. The one {name} asks says yes or no at once. If yes, they tell one small true thing "
                f"from their own life, in the first person, and keep their secrets. They send {name} to nobody else.")
    if done := out(session, player_id):
        at, work = done
        fresh = [n for n in session.present if not any(line.startswith((f"{n}: ", f"{n.split()[0]}: ")) for line in session.log[at:])]
        if asked := re.search(rf"\b(?:my|the) {work.split()[0]}\b", said, re.I):
            fresh = fresh or session.present
        if fresh:
            return (f"\n\nEngine: {fresh[0]} knows {name}'s {work} and {'answers plainly what they think of it' if asked else 'brings it up in one sentence'}: "
                    "the part that stayed with them, and why, from their own life. Glad, moved or worried; no riddle, no lecture.")
    return ""
