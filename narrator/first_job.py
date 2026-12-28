"""Jun's courier job, the first thing every player does, run by the engine. Test games 2026-12-28: Hachi handed the case
over in the story, nothing recorded it, the game then said the case wasn't there, and Jun never paid. So the engine
decides the two handovers before the narrator writes, and tells it what happens."""

import re

from engine.session import Session
from narrator import clock, promises

CASE = "Jun's sealed case"
PAY = "cash from Jun's courier job"
_HACHI, _JUN = "Hachi", "Jun Arakawa"
_HACHI_PLACES = {"Kuroshio Docks", "Courier depot"}
_JUN_PLACE = "Jun Arakawa's karaoke box"
_THING = r"\b(?:case|package|parcel|briefcase)\b"
_NOT = re.compile(r"\b(?:don't|do not|won't|refuse|leave|open|without|keep|sell|hide|instead of)\b", re.I)
_COLLECT = re.compile(rf"\b(?:ask|take|get|grab|pick|collect|accept|receive|fetch|need|want|here|sent|come|came)\b[^.?!]*{_THING}|"
                      r"\bjun (?:sent|told|asked) me\b", re.I)
_DELIVER = re.compile(rf"\b(?:give|hand|deliver|bring|take|pass|put|slide|offer|drop|place|set|show|return)\b[^.?!]*{_THING}", re.I)
_HANDED = re.compile(rf"\b(?:hands?|gives?|passes|slides|pushes|presses|holds out|offers)\b(?: (?:you|over|\w+)){{0,3}}? (?:\w+ ){{0,4}}{_THING}", re.I)


def _with(session: Session, name: str, place: str, usual: set[str]) -> bool:
    """That person is here, or `place` is where they are at this hour: late at night Jun is in the pachinko back room,
    not his karaoke box (test game 2026-12-28)."""
    return (name in session.present and place == session.location) or place in usual or place == clock.where(session, name)


def _give_case(session: Session, player_id: str) -> None:
    session.characters[player_id].inventory.append(CASE)
    promises.finish(session, promises.FIRST_JOB, engine=True)
    session.log.append(f"[job: {CASE} received]")


def step(session: Session, player_id: str, action: str, place: str) -> str:
    """The line for the narrator when this action is a handover, else "". `place` is where the action ends up."""
    character = session.characters.get(player_id)
    if character is None or _NOT.search(action):
        return ""
    if promises.FIRST_JOB in session.active_objectives:
        if _COLLECT.search(action) and _with(session, _HACHI, place, _HACHI_PLACES):
            _give_case(session, player_id)
            return (f"Engine: Hachi is here and hands {character.name} Jun's small sealed case now, no conditions. Show it. "
                    "Next it goes to Jun at his karaoke box.")
    elif promises.SECOND_STEP in session.active_objectives and CASE in character.inventory and _DELIVER.search(action):
        if _with(session, _JUN, place, {_JUN_PLACE}) and (re.search(r"\b(?:jun|him)\b", action, re.I) or not re.search(r"\bto\b", action, re.I)):
            character.inventory.remove(CASE)
            character.inventory.append(PAY)
            promises.finish(session, promises.SECOND_STEP, engine=True)
            session.log.append(f"[job: {CASE} delivered, paid]")
            return (f"Engine: Jun Arakawa is here. {character.name} gives him the sealed case and he pays in cash now, as agreed. Show both. "
                    "The job is done.")
    return ""


def missing(handover: str, narration: str) -> str:
    """The handover in plain words when the narrator was told to show it and didn't: Ruth had the case in her bag and
    never saw Hachi give it to her (playthrough 2026-12-28)."""
    if handover.startswith("Engine: Hachi"):
        return "" if _HANDED.search(narration) else "Hachi holds out a small sealed case. You take it. Jun is waiting for it."
    if handover.startswith("Engine: Jun"):
        return "" if re.search(r"\b(?:cash|bills|money|notes|pays|yen)\b", narration, re.I) else (
            "Jun takes the sealed case and counts out your pay in cash.")
    return ""


def for_jun(session: Session) -> str:
    """What Jun knows about his own job when he writes a text: he once wrote "Hachi's not there" after paying for it."""
    if case_is_gone(session):
        return "The player already brought you the sealed case and you paid in cash. That job is finished."
    if promises.SECOND_STEP in session.active_objectives:
        return "Hachi gave the player your sealed case. They are bringing it to you."
    if promises.FIRST_JOB in session.active_objectives:
        return "Hachi is at the Kuroshio Docks with your sealed case. The player should fetch it from her and bring it to you."
    return ""


def case_is_gone(session: Session) -> bool:
    return any(j["text"] == promises.SECOND_STEP and j["kind"] == "done" for j in session.journal)


def speaks_of_case(session: Session, text: str) -> bool:
    """Someone still carrying the case after Jun took it: the story and the suggestions both kept it (test 2026-12-28)."""
    return case_is_gone(session) and bool(re.search(_THING, text, re.I))


def after(session: Session, player_id: str, narration: str) -> None:
    """The narrator had Hachi hand it over in answer to words `step` didn't recognise: it counts."""
    if (player_id in session.characters and promises.FIRST_JOB in session.active_objectives
            and (_HACHI in session.present or session.location in _HACHI_PLACES) and _HANDED.search(narration)):
        _give_case(session, player_id)
