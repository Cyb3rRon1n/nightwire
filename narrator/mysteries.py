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
from narrator.movement import home_district, known_place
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
    lead: str = ""  # a job: the goal it gives
    last: bool = False  # nothing after it: the scene stops on their words
    exact: bool = False  # a find: told in these words only, so nobody's theory gets mixed in
    scene: str = ""  # shown before the line when the storyteller showed nothing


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
        for o in t.get("offers", []):
            if o["who"] not in people or not _lead(t["event"]) or len(o["line"]) > _MAX or not all(_said(o["line"], [k]) for k in o["key"]):
                raise ValueError(f"{where}: the offer from {o['who']} is unknown, too long or misses its key words")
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


# "What other jobs do you have?" and "Do you have work for me?" got a mood each (test game 2026-12-29).
_WANTS_WORK = re.compile(r"\b(?:have|got|any|some|other|more|need|looking for|find|is there|a)\b[^.?!]{0,20}\b(?:work|jobs?|gigs?|cases?)\b(?! here)|"
                         r"\b(?:heard|hear) (?:of )?anything\b|\bany(?:thing)? (?:interesting|news|rumou?rs?|leads?|going on|i can do)\b|"
                         r"\bneeds? (?:any |some |a )?(?:help|hand|somebody to|someone to)\b|\bwhat needs doing\b|\bcan i (?:help|work)\b|\bi can (?:help|work)\b", re.I)


def offer(session: Session, action: str, *, going: bool = False) -> Telling | None:
    """Asked for work or news, somebody the player is with hands out a mystery nobody has touched yet: a real job, with an
    answer waiting at the end. One open job for each person."""
    from narrator import aims, first_job  # lazy: they read felt, which reads this
    if not aims.wants_orders(action) and not (asks(action) and _WANTS_WORK.search(action)):
        return None
    who = asked(session, action, going)
    if not who or who == STRANGER or not _in_reach(session, who):
        return None
    if who == "Jun Arakawa" and {promises.FIRST_JOB, promises.SECOND_STEP} & set(session.active_objectives):
        return _says("", who, "First my case. Bring it here sealed, and then we talk about the next one.", ("first my case", "the next one"))
    if who == "Jun Arakawa" and first_job.declined(session):
        return _says("", who, "The first one's still waiting. A sealed case, with Hachi, at the Kuroshio Docks. Bring it to me and don't open it.", ("hachi", "case"), promises.FIRST_JOB)
    aim = next((a for a in aims.aims().values() if a["sender"] == who and a.get("task")), None)
    if aim and (who == "Captain Ide" or any(c.aim == aim["id"] for c in session.characters.values())):
        if task := aims.next_task(session, who):
            return _says("", who, task["line"], tuple(task["key"]), task["goal"])
        if who == "Captain Ide":
            return _says("", who, "Nothing tonight. You have earned a quiet one. Come back tomorrow.", ("quiet one",))
    mine = {e: o for e, t in truths().items() for o in t.get("offers", []) if o["who"] == who}
    if open_job := next((e for e, by in session.offers.items() if by == who and e in mine and not solved(session, e)), None):
        promises.add_lead(session, _lead(open_job))  # it may have gone cold
        return _says(open_job, who, mine[open_job]["line"], tuple(mine[open_job]["key"]))
    fresh = _fresh(session, who)
    if fresh:
        return _says(fresh[0], who, mine[fresh[0]]["line"], tuple(mine[fresh[0]]["key"]), _lead(fresh[0]))
    if who != "Jun Arakawa" and not mine:
        return _says("", who, "Nothing for you tonight. Try Jun Arakawa. He always has something.", ("jun",))
    return None


def _fresh(session: Session, who: str) -> list[str]:
    return [e for e, t in truths().items() if any(o["who"] == who for o in t.get("offers", []))
            and e not in session.events_used and not session.clues.get(e)]


def has_offer(session: Session, who: str) -> bool:
    return bool(_fresh(session, who))


def _says(event: str, who: str, line: str, key: tuple[str, ...], lead: str = "") -> Telling:
    return Telling(event, who, f"Engine: {who} answers with exactly this, in their own voice, keeping every name in it: "
                   f"\"{line}\" Nothing else is offered and no payment is named. No riddles.", line, key, lead=lead)


def _in_lines(goal: str, lines) -> bool:
    return any(_normalize(goal).strip(" .") in _normalize(l["line"]) for l in lines)


def is_offer(goal: str) -> bool:
    """"Start with Wataru Ono, at the shrine" became a second goal beside the job itself (test game 2026-12-29)."""
    return any(_in_lines(goal, t.get("offers", [])) for t in truths().values())


def _thanked(session: Session, event: str) -> None:
    """Whoever asked for the answer hears of it."""
    from narrator import aims, felt  # lazy: felt reads the first job, which reads this
    from engine.phone import add_contact
    if who := session.offers.pop(event, None):
        for pid in session.characters:
            felt.trust(session, pid, add_contact(session, pid, who), 1, "word got back that you found the answer")
        aims.again(session, who)


_REPORTS = re.compile(r"\b(?:tell|report|let .{2,20} know|explain|bring .{0,20}(?:answer|news))\b", re.I)


def report(session: Session, action: str, going: bool = False) -> Telling | None:
    """ "I go back and tell Mama Sato what I found out", and she asked what that was (live, 2026-12-30)."""
    if not _REPORTS.search(action) or asks(action) or not (who := asked(session, action, going)) or who == STRANGER or not _in_reach(session, who):
        return None
    done = [e for e, t in truths().items() if e in session.clues and solved(session, e) and any(o["who"] == who for o in t.get("offers", []))]
    if not done:
        return None
    event = max(done, key=lambda e: session.events_used.get(e, 0))
    answer = next((s["line"] for s in truths()[event]["says"] if s.get("solves") and s["who"] in session.clues[event]), truths()[event]["truth"])
    return Telling(event, who, f"Engine: the player tells {who} the answer now: \"{answer}\" {who} hears all of it, reacts to it in their own voice, "
                   "and thanks the player in their own way. They do not ask what the player found, and hand out nothing new.")


def telling(session: Session, action: str, *, going: bool = False, won: bool = False) -> Telling | None:
    """What the engine has the asked person say, or None when this turn isn't about an open mystery. won: a roll to get
    it out of them just succeeded, so it counts as asked."""
    if back := report(session, action, going):
        return back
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
    if question and about is None and who:  # "what was on the paper" got a list of names, for a timetable (live, 2026-12-30)
        words = {w for w in re.findall(r"[a-z]{5,}", text) if w not in _normalize(who)} - {"about", "again", "would", "could", "there", "their", "really", "think"}
        about = next((e for e in used if solved(session, e) and any(s["who"] == who and s.get("solves") for s in known[e]["says"])
                      and words & set(re.findall(r"[a-z]{5,}", _normalize(" ".join([known[e]["truth"], *(s["line"] for s in known[e]["says"])]))))), None)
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
        return Telling(about, who, f"Engine: {who} already told the player the truth: \"{mine['line']}\" The whole of it: {t['truth']} They answer from that alone, in few new words, and add no new fact.")
    other = next((s["who"] for s in t["says"] if s["who"] not in (who, STRANGER, *told)), None)
    if other is None:
        return None
    line = f"I've told you what I know. Try {other}." if mine else f"I don't know. {other} might."
    return Telling(about, who, f"Engine: {who} has nothing more on this and says plainly that {other} would know "
                   f"({_place(session, other)}).", line, (other.split()[0], other.split()[-1]))


def echoes(session: Session, goal: str) -> bool:
    """"Find three horns at Kuroshio Docks" stood beside the job it was heard in (live, 2026-12-30). Asking somebody is a real step."""
    if any(solved(session, e) and _step_of(e, goal) for e in session.clues):
        return True
    if re.match(r"(?:ask|talk|speak|meet|see)\b", goal, re.I):
        return False
    words = set(re.findall(r"[a-z]{4,}", _normalize(re.split(r"\s(?:at|in|on)\s", goal)[0]))) - {"find", "look", "search", "investigate", "check", "about", "what", "with"}
    if not words:
        return False
    def heard(lines) -> bool:
        return any(words <= set(re.findall(r"[a-z]{4,}", _normalize(f"{l['who']} {l['line']}"))) for l in lines)
    return any(heard(t.get("offers", [])) if _lead(e) in session.active_objectives and goal != _lead(e)
               else solved(session, e) and heard(t["says"]) for e, t in truths().items())  # "Find Shinji's daughter", of a case just answered (live, 2026-12-30)


def _step_of(event: str, goal: str) -> bool:
    """"Talk to Hachi about who pays the rent" stayed after the rent was explained (live, 2026-12-30)."""
    t = truths()[event]
    if not re.match(r"(?:ask|talk|speak|tell)\b", goal, re.I) or promises.held(goal):
        return False
    people = " ".join(l["who"] for l in (*t["says"], *t.get("offers", [])))
    about = promises._goal_words(goal) - promises._goal_words(people) - {"ask", "talk", "speak", "tell"}
    answer = " ".join(l["line"] for l in t["says"])
    return bool(about) and about <= promises._goal_words(f"{_lead(event)} {answer}")


def spoken(session: Session, told: Telling | None, segments: list[tuple[str, str]]) -> bool:
    """Records the clue when it was really said; False when the engine has to say the line itself."""
    if told is None or not told.line:
        return True
    # Goro only said "You never heard that from me", and the answer was a ticket machine somewhere in the story (live, 2026-12-30).
    heard = " ".join(text for who, text in segments if not (told.who and (told.solves or told.lead)) or who == told.who)
    if told.solves:  # "The Asahina kept Nishio for the Yomi Line" had the name in it and closed the case with a wrong answer (live, 2026-12-30)
        want = set(re.findall(r"[a-z]{4,}", _normalize(told.line)))
        if len(want & set(re.findall(r"[a-z]{4,}", _normalize(heard)))) < 0.6 * len(want):
            return False
    if not (all(_said(heard, [k]) for k in told.key) if told.lead else _said(heard, told.key)):
        return False
    record(session, told)
    return True


def _blamed(name: str, said: str) -> bool:
    """"X did it", "it was X" or "X. He's the one who...": any mention was too much (6 of 7 hits in 460 saved lines were harmless)."""
    return bool(re.search(rf"\bit (?:was|is|s) {name}\b|\b{name}\b(?:\W+\w+){{0,3}}?\W+(?:cut|jammed|hacked|did (?:it|this|that)|(?:is|was|s) (?:the one (?:who|that)|behind (?:it|this|that)))\b|"
                          rf"\b{name}\W+(?:he|she|they)\W*(?:is|was|s|re|are|were)? the one (?:who|that)\b", said))


def honest(session: Session, segments: list) -> None:
    """Asked about something else, Wataru blamed Daichi for the power cut he knows Asahina caused, and it became a goal (live,
    2026-12-30). Somebody who names a wrong person for an open mystery says what they really know, or that they don't."""
    for event, t in truths().items():
        if _lead(event) not in session.active_objectives or solved(session, event):
            continue
        fine = _normalize(" ".join([t["truth"], _lead(event), *(f"{s['who']} {s['line']}" for s in (*t["says"], *t.get("offers", [])))]))
        for seg in segments:
            said = _normalize(seg.text)
            if seg.speaker == "narrator" or not any(re.search(rf"\b{re.escape(_normalize(w))}\b", said) for w in t["about"]):
                continue
            wrong = [n.name for n in kuroshio().npcs if n.name != seg.speaker and any(_blamed(re.escape(_normalize(k)), said) for k in (n.name, *n.aliases)) and _normalize(n.name) not in fine]
            if not wrong:
                continue
            mine = next((s for s in t["says"] if s["who"] == seg.speaker), None)
            session.log.append(f"[wrong name: {seg.speaker} blamed {wrong[0]} for {event}]")
            if mine and seg.speaker not in session.clues.get(event, []):
                seg.text = mine["line"]
                record(session, Telling(event, seg.speaker, "", mine["line"], tuple(mine["key"]), bool(mine.get("solves"))))
            else:
                knows = next((s["who"] for s in t["says"] if s["who"] not in (seg.speaker, STRANGER)), None)
                seg.text = "I don't know who." + (f" {knows} might." if knows else "")


def solved(session: Session, event: str) -> bool:
    """Somebody who knows the whole answer has told it."""
    told = session.clues.get(event, [])
    return SEEN in told or any(s.get("solves") and s["who"] in told for s in truths().get(event, {"says": []})["says"])


def open_case(session: Session, goal: str) -> bool:
    """Closed by its answer only: a case was done after the first look at the body, and another in the very turn it was handed out
    (live, 2026-12-30). "Ask at the shrine who..." is done once somebody there has said what they know."""
    return any(_lead(e) == goal and not solved(session, e) and not (session.clues.get(e) and re.match(r"(?:ask|talk)\b", goal, re.I)) for e in truths())


def next_step(session: Session, goal: str) -> str | None:
    """Mia stood in the right room with nobody to ask on her buttons (beginner replay, 2026-12-30): whoever here knows something
    is asked, else the player goes to whoever does. None while the place itself comes first, or a room is left to look around in."""
    from narrator import crimescene  # lazy: it reads this
    event = next((e for e in truths() if _lead(e) == goal), None)
    if event is None or solved(session, event):
        return None
    told, place, here = session.clues.get(event, []), known_place(goal), session.location or ""
    room = crimescene.scenes().get(event)
    if room and len(session.searched.get(event, {})) < room["enough"]:
        return None
    left = sorted((s for s in truths()[event]["says"] if s["who"] not in told and s["who"] != STRANGER), key=lambda s: bool(s.get("solves")))
    who = next((s["who"] for s in left if s["who"] in session.present or _place(session, s["who"]) == here), None)
    if who is None and all(_place(session, s["who"]).startswith("somewhere") for s in left):
        who = STRANGER if any(s["who"] == STRANGER for s in truths()[event]["says"]) and STRANGER not in told else None
    if who:
        m = re.search(r"\b(?:who|whose|what|which|where|why|about)\b.*", goal)
        ask = m[0] if m else "about " + goal.split(" ", 1)[1]
        ask = re.sub(r" from the stranger in the doorway| before Ōgane does", "", ask).replace("is following you", "is following me")
        return f"I ask {who} {ask}."
    if not told and place and place not in (here, home_district(here)):
        return None
    if left and (at := known_place(_place(session, left[0]["who"]))) and at != here:
        return f"I go to {at} to see {left[0]['who']}."
    return None


def close_solved(session: Session) -> None:
    """The crane jammed again after its answer was known, and its goal stayed open for good (live, 2026-12-28)."""
    for event in session.clues:
        if solved(session, event):
            _thanked(session, event)
            for step in [o for o in session.active_objectives if o != _lead(event) and (_in_lines(o, truths()[event]["says"]) or _step_of(event, o))]:
                promises.finish(session, step)  # "Ask Ryo Hanazawa what he sold her", with the answer known
            if (lead := _lead(event)) in session.active_objectives:
                promises.finish(session, lead)


def record(session: Session, told: Telling) -> None:
    if told.lead:
        from narrator import aims
        aims.asked(session, told.who)
        if told.event:
            session.events_used[told.event] = _player_turns(session)  # so the street doesn't bring it up as new
            session.offers[told.event] = told.who
        # "Stand guard at the Courier depot" was written down by the storyteller first and kept the real one out.
        session.active_objectives = [o for o in session.active_objectives if promises.held(o) or not promises.same(o, told.lead)]
        session.log.append(f"[job offered: {told.event}: {told.who}]")
        promises.add_lead(session, told.lead)
        session.active_objectives = [o for o in session.active_objectives if promises.held(o) or not echoes(session, o)]
        return
    if told.event not in truths():
        return
    mine = next((s for s in truths()[told.event]["says"] if s["who"] == told.who), None)
    if not told.who:
        mine = {"line": told.line}
    if mine is None or mine["line"] != told.line:
        return  # only a pointer to somebody else
    session.clues.setdefault(told.event, []).append(told.who or SEEN)
    session.log.append(f"[clue: {told.event}: {told.who or SEEN}]")
    if told.solves and (lead := _lead(told.event)) in session.active_objectives:
        promises.finish(session, lead)
