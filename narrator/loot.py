"""What a thief comes away with. Kit won the roll, the story had a chip in their sleeve, and "I look at what I got" was told
"You have nothing stolen on you yet." (live, 2026-12-31). The engine picks the thing, the storyteller names it, and it can be given back."""

import random
import re

from engine.session import Session
from narrator.own import _said

_POCKETS = re.compile(r"\b(?:pick\w*|rob|empty|go through|dip into|reach into|slip \w+ (?:hand|fingers) into)\b[^.!?]{0,40}\b(?:pockets?|purse|handbag|wallet|coat|jacket)\b|\bpickpocket|\b(?:steal|swipe|lift|snatch|take|grab)\b[^.!?]{0,30}\b(?:wallet|purse)\b", re.I)
_TAKES = re.compile(r"\b(?:steal|swipe|snatch|pocket|nick|shoplift)\s+(?:an?|the|some|one|his|her|their)\s+(?!(?:\w+ )?(?:glance|look|kiss|moment|minute|march)\b)((?:[\w'’-]+\s+){0,3}?[\w'’-]+)(?=\s+(?:while|from|off|when|before|and|behind|without|in|on|at)\b|[.,!?]|$)", re.I)
_BACK = re.compile(r"\b(?:give|hand|put|slip|bring)\b[^.!?]{0,40}\bback\b|\breturn\s+(?:it|them|the|what)\b", re.I)
_THINGS = ("silver lighter", "money clip with a few bills", "gold cufflink", "transit card with somebody's photo on it", "small music box", "folded love letter", "ring in a velvet pouch")


def take(session: Session, player_id: str, action: str) -> str:
    """After a won roll: the thing is theirs now. The note for the storyteller, or ""."""
    from narrator import aims, episode, felt  # lazy: they read the package
    said = _said(action)
    named = _TAKES.search(said)
    if not (_POCKETS.search(said) or named) or episode.on(session) or aims.risky(session, action):
        return ""
    c = session.characters[player_id]
    thing = named[1].lower() if named and not _POCKETS.search(said) else random.choice([t for t in _THINGS if f"stolen {t}" not in c.inventory] or _THINGS)
    c.inventory.append(f"stolen {thing}")
    felt.say(session, f"{'You have' if len(session.characters) == 1 else c.name + ' has'} it: {thing}.")
    return f" What {c.name} comes away with is this, and nothing else: {thing}. Say so."


def note(session: Session, player_id: str) -> str:
    """"Not with the ring still in your pocket", a turn after it was given back (live, 2027-01-01)."""
    turns = 0
    for line in reversed(session.log):
        if m := re.match(r"\[felt: (?:You|[^:]+?) gave back the (.+)\.\]$", line):
            return f"\n\nEngine: the {m[1]} was given back. {session.characters[player_id].name} does not have it any more; nobody says otherwise."
        turns += bool(re.match(r"[\w-]+: > ", line))
        if turns > 2:
            break
    return ""


def give_back(session: Session, player_id: str, action: str) -> None:
    from narrator import felt  # lazy: it reads the package
    c = session.characters[player_id]
    mine = [i for i in c.inventory if i.startswith("stolen ")]
    if not mine or not _BACK.search(_said(action)):
        return
    words = set(re.findall(r"\w{4,}", action.lower()))
    item = next((i for i in mine if words & set(re.findall(r"\w{4,}", i[7:].lower()))), mine[-1])
    c.inventory.remove(item)
    felt.say(session, f"{'You' if len(session.characters) == 1 else c.name} gave back the {item[7:]}.")
