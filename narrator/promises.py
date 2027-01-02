"""Unfinished business: promises, debts and favours that come back, and the player's journal of what is over.
See docs/superpowers/specs/2026-11-22-unfinished-business-design.md."""

import re

from engine.session import Session
from narrator import memory
from narrator.cast import _player_turns
from narrator.world import kuroshio

MAX_OPEN = 6
JOURNAL_MAX = 30
REMIND_AFTER = 8
CALL_IN_AFTER = 16
_SHOWN = 2
_WHO_MAX, _WHAT_MAX = 30, 80


def _key(text: str) -> str:
    return " ".join("".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text.lower()).split())


def note(session: Session, text: str, kind: str) -> None:
    session.journal = [*session.journal, {"text": text, "kind": kind, "turn": _player_turns(session)}][-JOURNAL_MAX:]


def _cap(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


def split(answer: str) -> tuple[str, str] | None:
    """ "Mama Sato: bring back her nephew Kenta" -> ("Mama Sato", "bring back her nephew Kenta")."""
    who, sep, what = answer.partition(":")
    who, what = _cap(" ".join(who.split()), _WHO_MAX), _cap(" ".join(what.split()), _WHAT_MAX)
    return (who, what) if sep and who and what else None


MAX_OBJECTIVES = 5


_GOAL_WORDS = {"look", "find", "meet", "talk", "speak", "from", "with", "about", "before", "does", "take", "bring", "pick", "the",
               "for", "out", "who", "and", "ask", "get", "what", "his", "her", "their"}


def _goal_words(text: str) -> set[str]:
    return {w for w in _key(re.sub(r"['’]s\b", "", text)).split() if len(w) >= 3 or w.isdigit()} - _GOAL_WORDS


def same(goal: str, lead: str) -> bool:
    words = _goal_words(goal)
    return bool(words) and len(words & _goal_words(lead)) >= 0.75 * len(words)


def already(session: Session, lead: str) -> bool:
    """The list filled with copies of one goal ("Look for Hachi at...", "Go to... to meet Hachi", test game 2026-12-28)."""
    head = _goal_words(re.split(r"\s(?:at|in|on)\s", lead)[0])
    return bool(head) and any(len(head & _goal_words(o)) >= 0.75 * len(head) for o in session.active_objectives)


_THREAT = re.compile(r"^(?:pay up|walk away|leave now|get out|back off|come back|she|he|they|it|you|i|an?|the)\b|^\S+ (?:nods|warn(?:s|ed)|sa(?:ys|id)|told|steps|leans|looks|waits|wants|tells|asks|offers|knows|will|shows|leads|follows)\b|^\S+['’]s looking\b|^think of\b|^(?-i:[A-Z]\S+ [A-Z]\S+) will\b", re.I)  # "Pay up, or walk away" was a goal (live, 2026-12-29)


# What Hachi hides. "Find Hachi's shell payment status" was on the list before anybody had asked her anything (live, 2027-01-02).
HER_SECRET = re.compile(r"\bHachi['’]s (?:own |rented )*shell\b|\bHachi\b[^.!?]*\b(?:rented (?:shell|body)|(?:payments?|installments?) behind)\b")


def copies(lead: str, task: str) -> bool:
    """The storyteller's own version of work somebody handed out: "Check the burned hand on the third floor" stayed after the
    hand was wrapped (live, 2026-12-30)."""
    from narrator import aims  # lazy: it reads this
    job = next((t for a in aims.aims().values() for t in a.get("task", []) if t["goal"] == task), None)
    return bool(job) and not held(lead) and len((_goal_words(lead) & _goal_words(task)) - _goal_words(job["at"])) >= 2


_GO = re.compile(r"^(?:Go(?: back)? to|Visit|Head to|Get to) (?:the )?(?P<where>[^,.]+)$", re.I)


def arrived(session: Session, place: str) -> None:
    """"Go to Second Sleeve in Hanabira-chō" stayed on the list after they had been there (live, 2027-01-02). With more to do there it stays."""
    from narrator import mysteries  # lazy: it reads this
    from narrator.movement import known_place  # lazy: it reads the world
    def there(o: str) -> bool:
        m = _GO.match(o)
        return bool(m) and not re.search(r"\b(?:and|to|for|with|who|where|before|by)\b", m["where"]) and known_place(m["where"]) == place
    session.active_objectives = [o for o in session.active_objectives if held(o) or mysteries.open_case(session, o) or not there(o)]


def held(goal: str) -> bool:
    """Goals the engine keeps itself: Jun's first job and what a player came for (narrator/aims.py). The referee marked
    "Stand guard at the Courier depot" done before the soldier got there (test game 2026-12-29)."""
    from narrator import aims, episode, missing  # lazy: they read this
    return bool(missing.GOAL.match(goal)) or goal in (*_NEXT, *_NEXT.values()) or goal in aims.goals() or goal in episode.goals()


def add_lead(session: Session, lead: str) -> None:
    """A new objective; the oldest past 5 are journaled as set aside (referee leads and director events)."""
    from narrator import episode, missing
    if episode.on(session) or missing.about(session, lead):  # one job tonight
        return
    if any(j["text"] == lead and j["kind"] == "done" and _player_turns(session) - j["turn"] < 10 for j in session.journal):
        return  # finished a moment ago, then handed out again (live test 2026-12-28)
    if lead in session.active_objectives or already(session, lead) or re.search(r"[.!?]\s", lead) or ":" in lead or _THREAT.search(lead) or HER_SECRET.search(lead):  # "Old Hara: patching chrome" is a note, not something to do
        return
    if any(copies(lead, o) for o in session.active_objectives):
        return
    # The job in hand is never set aside for a new lead (test game 2026-12-27: the sixth goal pushed Jun's out).
    job = [o for o in session.active_objectives if held(o)]
    grown = [*(o for o in session.active_objectives if o not in job), lead]
    room = MAX_OBJECTIVES - len(job)
    for dropped in grown[:-room]:
        note(session, dropped, "set aside")
    session.active_objectives = [*job, *grown[-room:]]


COLD_AFTER = 25


def set_cold_aside(session: Session) -> None:
    """A goal nobody touched for 25 turns goes to the journal: "Find the place where the signal ends", from an old
    riddle, topped the list all night (playthrough 2026-12-28)."""
    now = _player_turns(session)
    session.goal_turns = {o: session.goal_turns.get(o, now) for o in session.active_objectives}
    for o in [o for o in session.active_objectives if now - session.goal_turns[o] >= COLD_AFTER and not held(o)]:
        session.active_objectives.remove(o)
        del session.goal_turns[o]
        note(session, o, "set aside")


# A finished step hands over to the next, so the goal on screen never runs out mid-job.
FIRST_JOB = "Pick up Jun's case from Hachi at Kuroshio Docks"
SECOND_STEP = "Bring the sealed case to Jun's karaoke box in Hanabira-chō"
_NEXT = {FIRST_JOB: SECOND_STEP}


def goals(session: Session) -> list[str]:
    """For the screen: Jun's first job on top while it runs, then the newest. After the job the top line still said
    "Find Hachi's map location" while the player was on Ayame's (playthrough 2026-12-28)."""
    from narrator import aims  # lazy: it reads this
    from narrator import mysteries
    job = [o for o in session.active_objectives if held(o) and not aims.background(o)]
    # "Ask Shinji for a case" stood on top while they were solving Goro's (playbook games, 2026-12-30): the case in hand goes first.
    cases = {mysteries._lead(e) for e in session.offers} & set(session.active_objectives)
    waiting = {a["goal"] for a in aims.aims().values()}
    if cases and FIRST_JOB not in job and SECOND_STEP not in job:
        job = [*(o for o in job if o not in waiting), *(o for o in reversed(session.active_objectives) if o in cases and o not in job),
               *(o for o in job if o in waiting)]
    return job + [o for o in reversed(session.active_objectives) if o not in job]


def finish(session: Session, objective: str, engine: bool = False) -> None:
    from narrator import mysteries  # lazy: it reads this
    if (held(objective) or mysteries.open_case(session, objective)) and not engine:  # only the case changing hands does (narrator/first_job.py)
        return
    after = _NEXT.get(objective)
    left = [o for o in session.active_objectives if o != objective]
    session.active_objectives = [after, *left] if after and after not in left else left
    note(session, objective, "done")


def in_scene(objective: str, scene: str) -> bool:
    """At least two of the objective's real words (all, if it has fewer) are in the scene: "I go and find Jun"
    finished Jun's courier job without the case ever appearing (test game 2026-12-27)."""
    words = {w for w in _key(objective).split() if len(w) >= 4 and w not in {"from", "with", "about", "find", "pick", "kuroshio"}}
    return len(words & set(_key(scene).split())) >= min(2, len(words))


_TALK = re.compile(r"([Aa]sk|[Tt]alk to|[Tt]alk with|[Ss]peak to|[Ss]peak with) ((?:[A-ZŌ][\w'-]+)(?: [A-ZŌ][\w'-]+)*)(?: (about|for|who|what|where|when|why|how|if|whether) (.+))?")
_FIND = re.compile(r"(?:Find|Look for|Meet) ((?:[A-ZŌ][\w-]+)(?: [A-ZŌ][\w-]+)*)(?: (?:at|in|near|by|on|under|behind) .+)?")
_SPOKE = re.compile(r"\b(?:ask|say|tell|talk|speak|question)\b|[\"“]", re.I)
_TITLES = {"captain", "old", "mama", "mister", "madam", "doctor"}


def asked(session: Session, action: str, narration: str, goals: list[str] | None = None) -> str:
    """The open goal of asking or talking to somebody that this turn plainly finished: the player spoke to them about it and they
    answered. Left to the model, "Talk to Jun Arakawa" stayed after talking to Jun, and "Ask Captain Ide about the last ship"
    after he told (60 refusals in the saved games, 2026-12-30)."""
    said = set(_key(action).split())
    speakers = [set(_key(line.partition(":")[0]).split()) for line in narration.splitlines() if ":" in line and len(line.partition(":")[0]) < 40]
    goals = session.active_objectives if goals is None else goals
    for goal in goals:  # "Find Wataru at third crate" stayed while his hand was being bandaged (test game 2026-12-30)
        if (m := _FIND.fullmatch(goal.strip().rstrip("."))) and not held(goal) and any((set(_key(m[1]).split()) - _TITLES) & s for s in speakers):
            return goal
    if not _SPOKE.search(action):
        return ""
    for goal in goals:
        m = _TALK.fullmatch(goal.strip().rstrip("."))
        if not m or held(goal):
            continue
        names = set(_key(m[2]).split()) - _TITLES
        answered = any(names & s for s in speakers)
        topic = {w for w in _key(m[4] or "").split() if len(w) >= 3 and w not in {"the", "and", "for", "his", "her", "their", "with", "from", "that", "about"}}
        if m[1].lower() != "ask" and m[3] == "for":  # "Talk to Wataru for answers"
            topic = set()
        if names & said and answered and len(topic & said) >= min(2, len(topic)):
            return goal
    return ""


def record(session: Session, who: str, what: str) -> None:
    if any(_key(p["who"]) == _key(who) and _key(p["what"]) == _key(what) for p in session.promises):
        return
    grown = [*session.promises, {"who": who, "what": what, "turn": _player_turns(session), "night": session.night, "place": session.location, "called_in": False}]
    for dropped in grown[:-MAX_OPEN]:
        note(session, f"{dropped['who']}: {dropped['what']}", "set aside")
    session.promises = grown[-MAX_OPEN:]
    session.log.append(f"[promise: {who}: {what}]")


def _is(written: str, who: str) -> bool:
    a, b = _key(written), _key(who)
    return bool(a and b) and (a == b or a in b.split() or b in a.split())


def _find(session: Session, written: str) -> dict | None:
    """The full name, or one word that belongs to exactly one person owed (review 2026-11-22: "Mama" closed Sato's
    promise when Mama Kobayashi was owed too)."""
    exact = [p for p in session.promises if _key(p["who"]) == _key(written)]
    hits = exact or [p for p in session.promises if _is(written, p["who"])]
    return hits[0] if len({_key(p["who"]) for p in hits}) == 1 else None


def close(session: Session, written: str, kept: bool, name: str) -> None:
    """Closes the oldest open promise to that person; a broken one is heard about once."""
    p = _find(session, written)
    if p is None:
        return
    session.promises = [q for q in session.promises if q is not p]
    kind = "kept" if kept else "broken"
    session.log.append(f"[promise {kind}: {p['who']}: {p['what']}]")
    note(session, f"{p['who']}: {p['what']}", kind)
    memory.remember(session, p["who"], f"{name} {'kept' if kept else 'broke'} their word: {p['what']}", memory.ENGINE)
    if not kept:
        session.pending_world_events.append(f"{p['who']} remembers {name} broke their word: {p['what']}.")


KEPT = "has just kept their word to"
_BACK = re.compile(r"\b(?:come|be|get|go|stop) (?:back|by|over|again)\b|\b(?:return|visit)\b", re.I)
_LATER = re.compile(r"\b(?:promise\w*|will|want|wish|try|ask|tell|later|tomorrow|don't|won't|not|never|can't|if|how|what|when|where)\b|['’]ll\b|\?", re.I)
_OWED = re.compile(r"\b(?:pay|debt|owe|favou?rs?|don['’]t|not|never)\b", re.I)  # no money in the game yet, and a thing not done is never done
_SMALL = {"come", "back", "return", "visit", "again", "tomorrow", "tonight", "night", "bring", "give", "take", "with", "the", "her", "his", "him", "their", "them", "for", "and", "some", "from", "will", "you", "your", "soon", "later", "stop", "over", "same", "time", "place"}


def waits(session: Session) -> list[str]:
    """Whoever said "I'll wait" does, shift or no shift: who was promised a return to this place, or has just got it."""
    came = [m[1] for line in session.log[-12:] if (m := re.match(r"\[waited: (.+) @ (.+)\]$", line)) and m[2] == session.location]
    return [n.name for n in kuroshio().npcs if any(_is(p["who"], n.name) for p in session.promises if _BACK.search(p["what"]) and session.location and p.get("place") == session.location and session.night > p.get("night", session.night))
            or any(_is(w, n.name) for w in came)]


def keep(session: Session, player_id: str, action: str) -> str:
    """A promise kept now, and the line for the storyteller. Hachi said "I'll wait", they came back with the matcha, and she talked of
    Jun's case; in 150 saved games no promise was ever kept (live, 2027-01-02). The referee still hears about the others."""
    from engine import phone
    from narrator import cast, felt, gossip  # lazy: they read this
    now, did = _player_turns(session), set(_key(re.sub(r"[\"“][^\"”]*[\"”]", " ", action)).split())
    last = max((i for i, line in enumerate(session.log) if line.startswith(tuple(f"{pid}: " for pid in session.characters))), default=0)
    moved = f"[moved: {session.location} (action)]" in session.log[last:]  # they are there already, the cast is not (Bo's return went unseen, live 2027-01-02)
    here = cast.who_waits(session, action) if moved else session.present
    for p in [p for p in session.promises if p["turn"] < now and not _OWED.search(p["what"])]:
        who = next((n for n in here if _is(p["who"], n)), None)
        # "come back tomorrow for a rematch": coming back is the promise; "with matcha" is a thing to bring.
        what = re.sub(r"\b(?:for|to(?! bring)|and(?! bring))\b.*$", "", p["what"]) if _BACK.search(p["what"]) else p["what"]
        words = {w for w in _key(what).split() if len(w) > 2} - _SMALL
        if who is None or ("tomorrow" in p["what"].lower() and session.night <= p.get("night", session.night - 1)):
            continue
        if words and (_LATER.search(action) or len(words & did) < min(2, len(words))) or not words and not (moved and _BACK.search(p["what"])):
            continue
        name = session.characters[player_id].name
        close(session, p["who"], True, name)
        for goal in [o for o in session.active_objectives if not held(o) and who in o and re.search(r"\bpromise|\btomorrow\b|\bcome back\b|\breturn\b", o, re.I)]:
            finish(session, goal)  # "Tomorrow, go to Mama Sato's" stayed on the list after he had
        if moved:
            session.log.append(f"[waited: {who} @ {session.location}]")
        gossip.amends(session, who)
        felt.say(session, f"{'You' if len(session.characters) == 1 else name} kept {'your' if len(session.characters) == 1 else 'their'} word to {who}.")
        if contact := next((c for c in session.phone.get(player_id, {}).get("contacts", {}).values() if c["name"] == who), None):
            phone.change_trust(contact, 1)
        return f"\n\nEngine: {name} {KEPT} {who}: {p['what']}. {who} remembers that promise and is moved by it, in their own way, and says so. Nothing else is on {who}'s mind now: no job, no debt."
    return ""


def just_kept(session: Session) -> bool:
    """keep() has counted one this turn. It writes before the player's own line, so look back to the line before that."""
    starts = [i for i, line in enumerate(session.log) if line.startswith(tuple(f"{pid}: " for pid in session.characters))]
    return any(line.startswith("[promise kept: ") for line in session.log[starts[-2] if len(starts) > 1 else 0:])


def kept_to(prompt: str) -> tuple[str, str] | None:
    """(who, what) of the promise this turn kept."""
    m = re.search(rf"{KEPT} ([^:\n]+): (.+?)\. \1 remembers", prompt)
    return (m[1], m[2]) if m else None


def about_it(text: str, what: str) -> bool:
    """Do they say anything about it?"""
    words = {w for w in _key(what).split() if len(w) > 2} - _SMALL
    return bool(words & set(_key(text).split()) or re.search(r"\b(?:came back|come back|came|promised?|(?:your|kept) word|kept|remember(?:ed)?|thank|waited|waiting)\b", text, re.I))


def call_in(session: Session) -> None:
    """A promise open too long comes back once, as a world event (Blades in the Dark's entanglements)."""
    now = _player_turns(session)
    for p in session.promises:
        if not p["called_in"] and now - p["turn"] >= CALL_IN_AFTER:
            p["called_in"] = True
            session.pending_world_events.append(f"{p['who']} hasn't forgotten: {p['what']}.")
            note(session, f"{p['who']}: {p['what']}", "called in")


def business_line(session: Session) -> str:
    now = _player_turns(session)
    here = [p for p in session.promises if any(_is(n, p["who"]) for n in session.present)]
    if not here and session.promises and now - session.promises[0]["turn"] >= REMIND_AFTER:
        here = session.promises[:1]
    if not here:
        return ""
    entries = [f"{p['who']}: {p['what']} ({now - p['turn']} turns ago)" for p in here[-_SHOWN:]]
    return "Unfinished business: " + "; ".join(entries) + "."
