"""The last line of an evening: something left open, so there is a reason to come back. Read from what the player really has
in hand and written here, never by the model, so it can't promise a scene the game knows nothing about."""
import re

from engine.session import Session
from narrator import clocks, promises


def _open(session: Session) -> list[str]:
    goals, out = promises.goals(session), []
    if promises.SECOND_STEP in goals:
        out.append("The sealed case is still with you. When everything goes quiet, something inside it clicks, once.")
    if promises.FIRST_JOB in goals:
        out.append('Your phone lights up. Jun: "Hachi won\'t hold that case forever."')
    if session.promises:
        p = session.promises[-1]
        what = p["what"].rstrip(".")
        if len(session.characters) == 1:
            what = re.sub(rf"\b{re.escape(next(iter(session.characters.values())).name)}\b(?!['’])", "you", what)
        owes = promises._OWED.search(what)  # "what you owe: come back tomorrow", to somebody who gave his word (live, 2027-01-02)
        out.append(f"{p['who']} has not forgotten what you owe: {what}." if owes else f"{p['who']} is counting on your promise: {what}.")
    for c in clocks.view(session):  # only the dangers the player can see under Status
        if c["filled"] * 2 >= c["size"]:
            out.append(f"Sirens, far off, then closer. {c['name']}: it is worse than it was this morning.")
    lead = next((g for g in goals if g not in (promises.FIRST_JOB, promises.SECOND_STEP)), None)
    if lead:
        out.append(f"One thing will not leave you alone: {lead[:1].lower()}{lead[1:].rstrip('.')}.")
    out.append("Across the street a light goes on in an empty flat. It stays on.")
    return out


def tonight(session: Session) -> str:
    """The first open thing not already used to end a night."""
    lines = _open(session)
    return next((line for line in lines if line not in session.log), lines[0])
