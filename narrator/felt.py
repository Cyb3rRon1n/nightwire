"""What a turn did to the player, said in plain words under the story: a wound, a lesson, someone's trust. Four test games
2026-12-29: 35 health went without a word, the doctor healed nobody, and no kindness ever showed. Players prefer "this is
how it affects your relationship with this person" to hidden meters (eprints.whiterose.ac.uk 3278268)."""
import re

from engine import phone
from engine.session import Session

HEALER = "Old Hara"
_CARE = re.compile(r"\b(?:patch|stitch|fix|sew|clean)\w*\s+(?:me|my|this|it|the wounds?)\b|\b(?:heal|treat|bandage|doctor)\b|"
                   r"\b(?:look at|see to|help with|take care of) my (?:\w+ )?(?:wounds?|cuts?|injur\w+|arm|leg|ribs|side|head|hand)\b", re.I)
_NOT = re.compile(r"\b(?:don't|do not|won't|never|no need to)\b", re.I)


def you(session: Session, player_id: str) -> str:
    return "you" if len(session.characters) == 1 else session.characters[player_id].name


def say(session: Session, text: str) -> None:
    session.log.append(f"[felt: {text}]")


def trust(session: Session, player_id: str, contact: dict, delta: float, why: str) -> None:
    """Changes someone's trust and says so, only when it really moved."""
    before = contact["trust"]
    phone.change_trust(contact, delta)
    if contact["trust"] != before:
        way = "more" if contact["trust"] > before else "less"
        say(session, f"{contact['name']} trusts {you(session, player_id)} {way}: {why}.")


def body(session: Session, player_id: str, health_before: int, points_before: int) -> None:
    c = session.characters.get(player_id)
    if c is None:
        return
    who = you(session, player_id)
    are = "You are" if who == "you" else f"{who} is"
    if c.health < health_before:
        say(session, f"{are} hurt: health {c.health} of {c.max_health}." + (f" {HEALER} can treat it, and so can a night's sleep." if c.health <= 70 else ""))
    elif c.health > health_before:
        say(session, f"{are} feeling better: health {c.health} of {c.max_health}.")
    if c.unspent_skill_points > points_before:
        say(session, f"{are} learning: {c.unspent_skill_points} skill point{'s' if c.unspent_skill_points > 1 else ''} to spend, under Status.")


def wants_care(session: Session, player_id: str, action: str, place: str | None) -> bool:
    c = session.characters.get(player_id)
    return bool(c and c.health < c.max_health and (HEALER in session.present or "hara" in (place or "").lower())
                and _CARE.search(action) and not _NOT.search(action))


def care_note(name: str) -> str:
    return (f"Engine: {HEALER} treats {name}'s wounds now and it works. Show his hands doing it. He takes cash or a favor, and asks "
            "for nothing else first.")


def heal(session: Session, player_id: str) -> None:
    c = session.characters[player_id]
    before, c.health = c.health, c.max_health
    body(session, player_id, before, c.unspent_skill_points)
