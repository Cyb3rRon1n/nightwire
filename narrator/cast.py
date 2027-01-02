"""Who is in the scene. Nothing tracked it, so anyone mentioned lately counted as here (soak 2026-11-19 turn 28:
Mama Sato spoke to Rin as she woke up). A tabletop GM keeps the scene's cast the same way; SillyTavern group chats
let only active members speak. On a move everyone stays behind except the place's keeper and whoever the action
names; an NPC joins when the story has them speak or names them."""

import re

from engine.session import Session
from narrator.world import _mentions, _normalize, _venues, _where, kuroshio

# Someone who runs a place stays in it, but steps out now and then (owner 2026-11-21: "eventually or special events
# where person leaves their place. keeps it immersive"): one drop-in elsewhere per this many player turns.
_DROP_IN_EVERY = 12


def _named(text: str, session: Session | None = None) -> list[str]:
    """World NPCs, and the player's recurring people (narrator/people.py) by their name, mentioned in the text."""
    t = _normalize(text)
    # Capitalised, as names are written: "Shin" is the person, "his shin" is not (review 2026-11-22).
    people = [n for n in (session.people if session else {}) if re.search(rf"\b{re.escape(n)}\b", text)]
    return [n.name for n in kuroshio().npcs if _mentions(n, t)] + people


def _away_keepers(session: Session) -> set[str]:
    """Who runs a place that isn't where the player is: Mama Sato anywhere but her izakaya."""
    if not session.location:
        return set()  # nowhere known yet (the first turn): nobody is away
    here = session.location.lower()
    return {name for name, venue in _venues(kuroshio()).items() if venue.lower() not in here}


def _live_elsewhere(session: Session) -> set[str]:
    """Who belongs in another district: Jun and Hachi both answered a question asked in Ikebe Low (playtest 2026-12-27)."""
    district = _where(kuroshio(), session.location)[1]
    return {n.name for n in kuroshio().npcs if n.home and n.home != district.name} if district else set()


def absent_speakers(session: Session, action: str, speakers: list[str]) -> list[str]:
    """Known people the story has speak though they aren't here and the action didn't call on them; none when a rare
    drop-in is due (keep_away_keepers)."""
    if _player_turns(session) - (session.drop_in_turn or 0) >= _DROP_IN_EVERY:
        return []
    away = (_away_keepers(session) | _live_elsewhere(session)) - set(session.present) - set(_named(action, session))
    return sorted(away.intersection(n for s in speakers if s != "narrator" for n in _named(s)))


def _player_turns(session: Session) -> int:
    actors = tuple(f"{pid}: " for pid in session.characters)
    return sum(line.startswith(actors) for line in session.log) if actors else 0


def refresh(session: Session, action_text: str) -> None:
    """Resets the cast when the player is somewhere new. A keeper away from their place goes back to it unless the
    action names them (soak 2026-11-21: Mama Sato walked out with Rin and stayed by her side for 20 turns)."""
    from narrator import clock, kindness, missing, promises  # clock counts turns with this module's _player_turns
    # "Jun's case" is a thing: it brought Jun to the courier depot, and the job ended there (live, 2026-12-29).
    # "I go to the street and look for Hachi" had her in the street (live, 2027-01-02).
    # And "I ask Hachi if she knows Wataru Ono" put him on her pier (live, 2026-12-31).
    named = _named(re.sub(r"\b(?:about|if|whether|knows?|(?:look|search)(?:ing)? for)\b[^.!?\n]*", " ", re.sub(r"\b\w+['’]s\b", " ", action_text)), session)
    if session.location != session.cast_location:
        # The night clock: a keeper asleep or scheduled elsewhere isn't there when you arrive; anyone scheduled here
        # now is (spec 2026-11-23-whereabouts); someone the action names still is.
        keeper = [n for n in _named(session.location or "") if not clock.asleep(session, n)
                  and not clock.elsewhere(session, n)]
        session.present = list(dict.fromkeys([*keeper, *missing.along(session), *kindness.along(session), *promises.waits(session), *clock.scheduled_here(session), *named]))
        session.cast_location = session.location
    # A scheduled keeper already on stage stays until the player leaves, even when their stretch ends (review).
    away = _away_keepers(session) - set(named) - set(promises.waits(session)) - set(clock.scheduled_here(session)) \
        - (set(session.present) & set(clock._where_table()))
    session.present = [name for name in session.present if name not in away]


def who_waits(session: Session, place: str, action: str) -> list[str]:
    """Who the player finds there on arriving, before anybody has moved."""
    from copy import copy
    then = copy(session)  # refresh() sets new lists and changes none
    then.location = place
    refresh(then, action)
    return then.present


def keep_away_keepers(session: Session, lines: list[tuple]) -> list[tuple]:
    """(speaker, anything) pairs minus lines by a keeper away from their place, unless the cast already has them or
    it is time for a rare drop-in. Never empties the turn."""
    away = (_away_keepers(session) | _live_elsewhere(session)) - set(session.present)
    def is_away(speaker: str) -> bool:
        return bool(away.intersection(_named(speaker)))

    if not any(is_away(speaker) for speaker, _ in lines):
        return lines
    turn = _player_turns(session)
    # Not the one the player just walked away from: Mama Sato stood on the docks a moment later (live, 2026-12-29).
    just = {n for l in [l for l in session.log if not l.startswith("[")][-12:] if ": " in l[:32] for n in _named(l.split(": ", 1)[0])}
    if turn - (session.drop_in_turn or 0) >= _DROP_IN_EVERY and not any(just.intersection(_named(s)) for s, _ in lines if is_away(s)):  # the first one waits too
        session.drop_in_turn = turn
        return lines
    kept = [line for line in lines if not is_away(line[0])]
    return kept or lines


_BODY = r"(?:eyes?|gaze|voice|hands?|fingers?|face|head|smile|laugh|ears?|shoulders?|jaw|lips|mouth|arms?|breath|expression|coat|hair|silhouette|figure|back|chair|cup|bowl|stance|posture|smirk|grin|map|ring|wrist|apology|cigarette|pencil)"


def on_stage(name: str, text: str) -> bool:
    """They do something here, not only get talked about: "the only person who knows is Wataru Ono" had him drawn on the roof ladder
    (live, 2026-12-31), and "the last time you saw Hachi" put her in a bedroom."""
    words = name.split()
    text = re.sub(r"\bis waiting for it\b", "", text)  # "Jun is waiting for it" put him on Hachi's pier (live, 2026-12-31)
    who = "|".join(re.escape(w) for w in dict.fromkeys((name, words[0] if words[0] not in ("Mama", "Old", "Captain", "Mei") else name, words[-1])))
    return bool(re.search(rf"\b(?:{who})(?:(?:['’]s)?\s+(?:\w+\s+){{0,2}}?{_BODY}\b|(?:,[^,.!?]{{2,60}},)?\s+(?:\w+ly\s+)?(?!is\b|was\b|has\b|had\b|knows\b|wants\b|needs\b|says\b|owes\b|works\b)[a-z]+s\b"
                          rf"|(?:,[^,.!?]{{2,60}},)?\s+(?:is|has)\s+(?:here|there|already|\w+ing|\w+ed|at|by|behind|beside|in)\b|,\s+(?:who|her|his|their|\w+ing|the \w+, \w+ing|leans|stands|sits|looks|nods|steps|watches)\b|\s+(?:pushe[ds]|handed|slid|gave|set|left|poured|put)\b)"
                          rf"|\b(?:you|You)\s+(?:find|see|meet|spot|face|join|follow|approach|nod at|nod to|hand|give|show|pay|ask|tell|sit (?:beside|with|next to)|step (?:toward|closer to|up to))\s+(?:{who})\b"
                          rf"|\b(?:beside|toward|towards|across from|next to|in front of|behind|before|to find|forcing|nods? (?:at|to)|you and|[Hh]e['’]s|[Ss]he['’]s|\b(?:hand|give|pass|slide)\b[^.!?]{{1,25}}\bto|stands|sits|waits|leans|comes)\s+(?:{who})\b", text))


def note(session: Session, lines: list[tuple[str, str]]) -> None:
    """(speaker, text) pairs from this turn's story: speakers and NPCs the narrator names join the cast."""
    for speaker, text in lines:
        for name in _named(text if speaker == "narrator" else speaker, session):
            if name not in session.present and (speaker != "narrator" or on_stage(name, text)):
                session.present.append(name)


def present_line(session: Session) -> str:
    labels = [f"{n} ({session.people[n]['who']})" if n in session.people else n for n in session.present]
    who = ", ".join(labels) or "no named characters"
    return f"Present: {who}. Anyone else must arrive on screen first."
