"""The truth behind each director event (worlds/truths.toml) and who tells it. Playthrough 2026-12-28: "who jammed the
crane?" had no answer anywhere, so every person asked could only give a riddle. Now the engine knows, picks what the asked
person says, and says it itself when the narrator doesn't. No model calls."""

import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from engine.session import Session
from narrator import clock, clocks, director, promises
from narrator.cast import _player_turns
from narrator.movement import home_district
from narrator.risk import asks
from narrator.world import _mentions, _normalize, kuroshio

_PATH = Path(__file__).parent / "worlds" / "truths.toml"
STRANGER = "the stranger"  # the event's own walk-on, who has no card
SEEN = "seen"  # in session.clues: the player saw the answer with their own eyes
_MAX = 200
_INSIDE = re.compile(r"\b(?:open|unlock|unseal|inside|into|enter|break|cut|pry|force|climb)\w*\b", re.I)
# "What did you see?", "Where should I look next?": no topic, but someone who knows something would say it.
_OPEN_QUESTION = re.compile(r"\b(?:what (?:do|did) you (?:know|see|hear)|where (?:should|do) i (?:look|go|start)|what (?:happened|next|now)|"
                            r"who did (?:it|this|that)|who was (?:it|here|there)|any(?:thing)? (?:news|rumou?rs|leads?))\b", re.I)
_WHO_IS_ASKED = re.compile(r"\b(?:ask|tell|say to|press|persuade|convince|question)s?\s+(.{3,40})", re.I)


@dataclass(frozen=True)
class Telling:
    """What one person says this turn. line is empty when they only point to somebody else (or it's something found)."""
    event: str
    who: str
    note: str
    line: str = ""
    key: tuple[str, ...] = ()
    solves: bool = False


@cache
def truths() -> dict[str, dict]:
    people = {n.name for n in kuroshio().npcs} | {STRANGER}
    ids = {e["id"] for e in director.events()} | {c["id"] for c in clocks.defs()}
    out = {}
    for t in tomllib.loads(_PATH.read_text(encoding="utf-8"))["truth"]:
        where = f"truth {t.get('event')!r}"
        if t["event"] not in ids or t["event"] in out:
            raise ValueError(f"{where}: not a director event, or listed twice")
        if not t["about"] or not any(s.get("solves") for s in t["says"]):
            raise ValueError(f"{where}: needs about words and someone who solves it")
        for s in t["says"]:
            if s["who"] not in people or len(s["line"]) > _MAX or not _said(s["line"], s["key"]):
                raise ValueError(f"{where}: {s['who']} is unknown, or the line is too long or misses its key words")
        if "seen" in t and not all(_said(t[k], t["seen_key"]) for k in ("seen", "gone")):
            raise ValueError(f"{where}: seen and gone need the seen_key words")
        out[t["event"]] = t
    return out


def _said(text: str, key) -> bool:
    t = _normalize(text)
    return any(re.search(rf"\b{re.escape(_normalize(k))}", t) for k in key)


def _lead(event: str) -> str:
    return next(e.get("lead", "") for e in (*director.events(), *clocks.defs()) if e["id"] == event)


def asked(session: Session, action: str, going: bool) -> str | None:
    """Who the question is for: the name after "ask", else a name in the action, else the only person here."""
    npcs = kuroshio().npcs
    m = _WHO_IS_ASKED.search(action)
    for text in ((m.group(1) if m else ""), action):
        t = _normalize(text)
        found = sorted((t.find(_normalize(n.name.split()[0])), n.name) for n in npcs if _mentions(n, t))
        if found:
            return found[0][1]
    if re.search(r"\bstranger\b", action, re.I):
        return STRANGER
    here = [n for n in session.present if any(n == x.name for x in npcs)]
    return here[0] if len(here) == 1 and not going else None


def _place(session: Session, who: str) -> str:
    npc = next((n for n in kuroshio().npcs if n.name == who), None)
    return clock.where(session, who) or (npc.home if npc else "") or "somewhere in the city"


def _in_reach(session: Session, who: str) -> bool:
    """Here, or at home in the district the player is in: Hachi can't answer a question asked across the city."""
    if who == STRANGER or who in session.present:
        return True
    here = home_district(session.location)
    return here is not None and home_district(_place(session, who)) == here


def telling(session: Session, action: str, *, going: bool = False, won: bool = False) -> Telling | None:
    """What the engine has the asked person say, or None when this turn isn't about an open mystery. won: a roll to get
    it out of them just succeeded, so it counts as asked."""
    known = truths()
    used = sorted((e for e in session.events_used if e in known), key=lambda e: -session.events_used[e])
    # A clock's mystery is there from the start, for whoever comes near it.
    used += [e for e in known if e in {c["id"] for c in clocks.defs()}]
    text = _normalize(action)
    about = next((e for e in used if any(re.search(rf"\b{re.escape(_normalize(w))}\b", text) for w in known[e]["about"])), None)
    who = asked(session, action, going)
    # Walking up to the stranger in trouble is asking them (live, 2026-12-29: they answered in riddles about a price).
    walked_up = who == STRANGER and bool(re.search(r"\b(?:talk|speak|approach|help|go to|walk (?:to|up|toward)|meet|greet|say|stop)", action, re.I))
    question = asks(action) or won or walked_up
    if walked_up and about is None:
        about = next((e for e in used if _lead(e) in session.active_objectives and any(s["who"] == STRANGER for s in known[e]["says"])), None)
    if who and not _in_reach(session, who):
        return None
    if question and about is None and who and _OPEN_QUESTION.search(action):
        about = next((e for e in used if _lead(e) in session.active_objectives
                      and any(s["who"] == who for s in known[e]["says"]) and who not in session.clues.get(e, [])), None)
    if about is None:
        return None
    t = known[about]
    if not question or who is None:
        if "seen" in t:
            if home_district(session.location) != t["where"] or SEEN in session.clues.get(about, []):
                return None
            shipped = session.clocks.get(about, {}).get("rest_until", 0) > _player_turns(session)
            if shipped and re.search(r"\b(?:look|find|search|open|check|go to|follow)", action, re.I) or _INSIDE.search(action):
                line = t["gone"] if shipped else t["seen"]
                return Telling(about, "", f"Engine: this is what the player finds, and nothing else: {line} Show it plainly.", line, tuple(t["seen_key"]), True)
        if re.search(r"\b(?:look|check|examine|inspect|search|open|study|scan|read|follow|trace)\w*\b", action, re.I):
            return Telling(about, "", f"Engine: there is something to find here: {t['find']}. The player notices it now. Show it plainly, in the story's own words.")
        return None
    told = session.clues.get(about, [])
    mine = next((s for s in t["says"] if s["who"] == who), None)
    if mine and who not in told:
        return Telling(about, who, f"Engine: {who} knows this and says it now, in their own voice, keeping every name in it: "
                       f"\"{mine['line']}\" No riddles.", mine["line"], tuple(mine["key"]), bool(mine.get("solves")))
    if mine and mine.get("solves"):
        return Telling(about, who, f"Engine: {who} already told the player the truth: \"{mine['line']}\" They stand by it, in few new words.")
    other = next((s["who"] for s in t["says"] if s["who"] not in (who, STRANGER, *told)), None)
    if other is None:
        return None
    line = f"I've told you what I know. Try {other}." if mine else f"I don't know. {other} might."
    return Telling(about, who, f"Engine: {who} has nothing more on this and says plainly that {other} would know "
                   f"({_place(session, other)}).", line, (other.split()[0], other.split()[-1]))


def spoken(session: Session, told: Telling | None, segments: list[tuple[str, str]]) -> bool:
    """Records the clue when it was really said; False when the engine has to say the line itself."""
    if told is None or not told.line:
        return True
    if not any(_said(text, told.key) for _, text in segments):
        return False
    record(session, told)
    return True


def solved(session: Session, event: str) -> bool:
    """Somebody who knows the whole answer has told it."""
    told = session.clues.get(event, [])
    return SEEN in told or any(s.get("solves") and s["who"] in told for s in truths().get(event, {"says": []})["says"])


def close_solved(session: Session) -> None:
    """The crane jammed again after its answer was known, and its goal stayed open for good (live, 2026-12-28)."""
    for event in session.clues:
        if solved(session, event) and (lead := _lead(event)) in session.active_objectives:
            promises.finish(session, lead)


def record(session: Session, told: Telling) -> None:
    mine = next((s for s in truths()[told.event]["says"] if s["who"] == told.who), None)
    if not told.who:
        mine = {"line": told.line}
    if mine is None or mine["line"] != told.line:
        return  # only a pointer to somebody else
    session.clues.setdefault(told.event, []).append(told.who or SEEN)
    session.log.append(f"[clue: {told.event}: {told.who or SEEN}]")
    if told.solves and (lead := _lead(told.event)) in session.active_objectives:
        promises.finish(session, lead)
