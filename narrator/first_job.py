"""Jun's courier job, the first thing every player does, run by the engine. Test games 2026-12-28: Hachi handed the case
over in the story, nothing recorded it, the game then said the case wasn't there, and Jun never paid. So the engine
decides the two handovers before the narrator writes, and tells it what happens."""

import re

from engine import phone
from engine.phone import add_contact
from engine.session import Session
from narrator import clock, felt, promises
from narrator.movement import known_place
from narrator.world import _where, kuroshio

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
_HANDED = re.compile(rf"\b(?:hands?|gives?|passes|slides|pushes|presses|holds out|offers)\b(?: (?:you|over|\w+)){{0,3}}? (?:\w+,? ){{0,4}}{_THING}", re.I)


def _with(session: Session, name: str, place: str, usual: set[str]) -> bool:
    """That person is here, or `place` is where they are at this hour: late at night Jun is in the pachinko back room,
    not his karaoke box (test game 2026-12-28)."""
    return (name in session.present and place == session.location) or place in usual or place == clock.where(session, name)


def _give_case(session: Session, player_id: str) -> None:
    session.characters[player_id].inventory.append(CASE)
    promises.finish(session, promises.FIRST_JOB, engine=True)
    session.log.append(f"[job: {CASE} received]")


_OPEN_IT = re.compile(rf"\b(?:open|unlock|unseal|crack|pry|force|break|peek|look inside|cut)\b[^.?!]*(?:{_THING}|\bseal\b)", re.I)
_OPENED = "[job: the seal is broken]"
_NO_THANKS = re.compile(r"\bnot interested\b|\bno,? thanks?\b|\b(?:don['’]?t|do not) want (?:a |the |this |that |any |his |your |jun['’]s )?(?:(?:courier|delivery|stupid|damn) )?(?:job|work|gig|errand|case)\b|"
                        r"\b(?:tell jun no|say no to jun)\b|\bwon['’]?t (?:do|take) (?:the |this |that |his |your |jun['’]s )(?:courier )?(?:job|work|gig|errand)\b|"
                        r"\bturn(?:ing)? (?:it|him|jun|the job|this|that) down\b|\b(?:refuse|decline|ignore|skip)\b[^.?!]*\b(?:jun|job|case)\b", re.I)


def opened(session: Session) -> bool:
    return _OPENED in session.log


def tamper(session: Session, player_id: str, action: str) -> str:
    """Dex opened the case and Jun thanked them for the seal (test game 2026-12-29)."""
    c = session.characters.get(player_id)
    if c is None or CASE not in c.inventory or opened(session) or re.search(r"\b(?:don['’]?t|do not|won['’]?t|never|without)\b", action, re.I) or not _OPEN_IT.search(action):
        return ""
    session.log.append(_OPENED)
    return f"Engine: {c.name} breaks the seal on Jun's case. It can't be undone and Jun will see it. Show the seal break, and only a glimpse of what is inside."


_SAID_NO = "[job: no from "


def only_no(action: str) -> bool:
    """Nothing but the no: "I ignore Jun's message and look for somewhere to eat" is a turn."""
    return " and " not in action and all(_NO_THANKS.search(s) for s in re.split(r"(?<=[.!?])\s+", action.strip(" >")))


def declined(session: Session) -> bool:
    mine = [j["kind"] for j in session.journal if j["text"] == promises.FIRST_JOB]
    return bool(mine) and mine[-1] == "turned down"


def decline(session: Session, player_id: str, action: str) -> bool:
    """Not everybody wants to be a courier. Jun shrugs, and the goal goes; asking Hachi or him brings it back."""
    if promises.FIRST_JOB not in session.active_objectives or not _NO_THANKS.search(action):
        return False
    # One player's no took the job off the other's list too (live, 2027-01-02): it goes when everybody has said it.
    session.log.append(f"{_SAID_NO}{player_id}]")
    line = "Your call, friend. No hard feelings. Your crew can still have it."
    if all(f"{_SAID_NO}{pid}]" in session.log for pid in session.characters):
        session.active_objectives = [o for o in session.active_objectives if o != promises.FIRST_JOB]
        promises.note(session, promises.FIRST_JOB, "turned down")
        line = "Your call, friend. No hard feelings. The night's yours. If you change your mind, you know where I sing."
    phone.post(session, player_id, _JUN, _JUN, line, phone.phone_of(session, player_id)["turn"])
    session.log.append(f"[phone: {_JUN}: {line}]")
    return True


_TAKES_IT = re.compile(r"\bI(?:['’]ll| will| can| want to|['’]d like to)? (?:take|do|accept|want) (?:the |that |this |your |jun['’]s )?(?:courier )?(?:job|work|gig|errand)\b(?! from)|\bI(?:['’]ve| have)? changed? my mind\b[^.!?]*\b(?:job|case|jun)\b|"
                       r"\bis (?:the|that|your) (?:courier )?job still\b", re.I)
TAKEN = "takes Jun's courier job after all"
AGREED = "Good. Hachi still has it: a small sealed case, at the Kuroshio Docks. Bring it here. Don't open it."


def accept(session: Session, player_id: str, action: str) -> bool:
    """"If you change your mind, you know where I sing", and "I'll take that courier job" brought nothing back (live, 2027-01-02).
    The goal is on the list again; from elsewhere, Jun answers by text."""
    if not declined(session) or _NO_THANKS.search(action) or not _TAKES_IT.search(action):
        return False
    session.active_objectives = [promises.FIRST_JOB, *session.active_objectives]
    promises.note(session, promises.FIRST_JOB, "taken after all")
    if _JUN not in session.present:
        line = AGREED.replace("Bring it here", "Bring it to my karaoke box")
        phone.post(session, player_id, _JUN, _JUN, line, phone.phone_of(session, player_id)["turn"])
        session.log.append(f"[phone: {_JUN}: {line}]")
    return True


def from_afar(session: Session, player_id: str, action: str) -> str | None:
    """"I hand Jun the case and ask for my pay", typed at the docks: the story had him there, and the job never ended (live, 2027-01-01)."""
    c = session.characters.get(player_id)
    if c is None or CASE not in c.inventory or promises.SECOND_STEP not in session.active_objectives or _JUN in session.present:
        return None
    if _NOT.search(action) or not re.search(rf"\bI\s+(?:give|hand|deliver|pass)\b(?=[^.?!]*\bjun\b)[^.?!]*{_THING}", action, re.I):
        return None
    at = known_place(clock.where(session, _JUN) or _JUN_PLACE)
    return at if at != session.location else None


def step(session: Session, player_id: str, action: str, place: str) -> str:
    """The line for the narrator when this action is a handover, else "". `place` is where the action ends up."""
    character = session.characters.get(player_id)
    if character is None or _NOT.search(action):
        return ""
    if promises.FIRST_JOB in session.active_objectives or declined(session):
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


# What they say at the two handovers. Left to the storyteller, half of 14 saved games had a fee, a refusal or a riddle here
# (2026-12-29): "The cargo was never delivered. You'll be charged for the delay."
_LINES = {
    _HACHI: ("This is Jun Arakawa's case. The seal is unbroken. Please keep it that way. He is waiting at his karaoke box in Hanabira-chō.",
             "One case, sealed, for Jun Arakawa. Please carry it upright. His karaoke box is in Hanabira-chō. Mind the gap.",
             "I have kept it dry. It goes to Jun Arakawa, at his karaoke box in Hanabira-chō. Please do not open it."),
    _JUN: ("Still sealed. You'd be surprised how rare that is. Cash, as agreed. When you want more work, ask me.",
           "Sealed, and nobody followed you. Good. Here's your cash. I've always got another job, if you ask.",
           "You didn't look inside. I can tell. That's your pay, friend. Come and ask me when you want the next one."),
}
_WRONG_WAY = re.compile(rf"\byou (?:hand|give|pass|offer|slide)\b[^.?!]*(?:{_THING}[^.?!]*\bto (?:hachi|her)\b|\b(?:hachi|her)\b[^.?!]*{_THING})|"
                        r"^(?:she|hachi) takes (?:it|the case)\b", re.I)
_OPENS = re.compile(rf"\b(?:he|jun(?: arakawa)?) (?:opens|unlocks|unseals|cracks)\b|\bsnap\w* open\b|^inside\b|{_THING}[^.?!]*\bopens\b", re.I)


def told_right(session: Session, handover: str, segments: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The handover scene with their own words in it: the storyteller describes, the engine speaks for them."""
    who = _HACHI if handover.startswith("Engine: Hachi") else _JUN if handover.startswith("Engine: Jun") else ""
    if not who:
        return segments
    wrong, out = _WRONG_WAY if who == _HACHI else _OPENS, []
    for speaker, text in segments:
        if speaker == who:
            continue
        if speaker == "narrator":
            text = " ".join(s for s in re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", text) if not wrong.search(s))
        if text.strip():
            out.append((speaker, text))
    if line := missing(handover, " ".join(t for _, t in out)):
        out.append(("narrator", line))
    lines = _LINES[who] if who == _HACHI or not opened(session) else (
        "The seal's broken. I said one thing, friend. One. Here's your cash, because I keep my word. I'm writing down that you didn't.",)
    return [*out, (who, lines[sum(map(ord, session.session_id)) % len(lines)])]


_IN_HAND = re.compile(rf"(?<!guitar ){_THING}[^.?!]*\b(?:in your (?:hands?|arms|bag)|under your arm)\b|\byou (?:open|unlock|unseal|pick up|lift|hold|carry|take)\b[^.?!]*(?<!guitar ){_THING}|"
                      rf"(?<!guitar ){_THING}[^.?!]*\bwatch\w* you open\b|\bwatch\w* you open (?:it|the (?:case|box|package))\b", re.I)


def not_yet(session: Session, text: str) -> str:
    """Asked about the case, a stranger's street had it open in the player's hands, with a note from Jun in it (live, 2027-01-02). Hachi still has it."""
    if promises.FIRST_JOB not in session.active_objectives or session.location in _HACHI_PLACES or _HACHI in session.present or not _IN_HAND.search(text):
        return text
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not _IN_HAND.search(s) and not re.match(r"Inside\b", s))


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
        return "Hachi gave the player your sealed case. They are bringing it to you, at your karaoke box in Hanabira-chō; you pay cash for it then."
    if promises.FIRST_JOB in session.active_objectives:
        return ("The job you gave them: first they fetch your sealed case FROM Hachi, who has it at the Kuroshio Docks; then they bring it TO you, at your karaoke box in Hanabira-chō. "
                "You pay cash when it arrives: fair money, and you never name a number. Nobody should get hurt: the only rule is that they don't open it.")
    return ""


def case_is_gone(session: Session) -> bool:
    return any(j["text"] == promises.SECOND_STEP and j["kind"] == "done" for j in session.journal)


_PAYS = re.compile(r"\b(?:slides?|counts?|hands?|gives?|pushes|passes|pays?|drawer)\b[^.!?]*\b(?:yen|cash|bills|money|notes|pay|drawer)\b|\b(?:bills|cash|yen)\b[^.!?]*\b(?:crisp|slides?|glint\w*)\b", re.I)


def no_second_pay(text: str) -> str:
    """Handed over twice, paid twice (live, 2027-01-01)."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not _PAYS.search(s))


# In 39 of 165 saved games somebody sent a player who was eating, singing or washing up off to the courier job (counted 2027-01-01):
# "You're not here for stories. You're here for Jun's case. Hachi is waiting." Jun's own texts are the reminder.
_PUSH = re.compile(r"\byou(?:['’]re| are)(?:,? child,?| you['’]re)? (?:not )?here for\b|\b(?:hachi|jun)(?:['’]s)?\b[^.!?]*\b(?:wait\w*|patient|case)\b|\bhachi[^.!?]*\btype to wait\b|\bsend hachi\b|\b(?:the|that) case(?:['’]s| is)? waiting\b|\brepo (?:crew|men|boys)\b[^.!?]*\bwait\b", re.I)
_WORK_TALK = re.compile(r"\b(?:case|job|jobs|jun|hachi|work|docks?|pier|hire|errand|courier|what (?:now|next)|what should|where (?:do|should) i)\b", re.I)


def no_push(action: str, narration: list) -> None:
    """Out it goes, unless the player spoke of work or nothing else is left to hear."""
    if not action or action.startswith("Engine:") or _WORK_TALK.search(action):
        return
    for seg in narration:
        if seg.speaker in ("narrator", _JUN, _HACHI):
            continue
        parts = re.split(r"(?<=[.!?])\s+", seg.text)
        kept, cut = [], False
        for s in parts:  # "She's not the type to wait long." goes with the one before it
            cut = bool(_PUSH.search(s)) or cut and bool(re.match(r"(?:And |But )?(?:She|He)\b[^.!?]*\bwait", s))
            if not cut:
                kept.append(s)
        if len(kept) == len(parts):
            continue
        others = any(o is not seg and o.speaker == seg.speaker and o.text.strip() and not _PUSH.search(o.text) for o in narration)
        if others or len(kept) > 1 or kept and (len(kept[0].split()) > 1 or kept[0].strip(".!") in ("Eat", "Sit", "Drink")):  # never just "Mia."
            seg.text = re.sub(r"^(?:But|And|Just)\s+(\w)", lambda m: m[1].upper(), " ".join(kept))


def speaks_of_case(session: Session, text: str) -> bool:
    """Someone still carrying the case after Jun took it: the story and the suggestions both kept it (test 2026-12-28)."""
    return case_is_gone(session) and bool(re.search(_THING, text, re.I))


def busy(session: Session, turns: int) -> bool:
    """No street event in the middle of a beginner's first handover: the crane jammed while Hachi spoke (test 2026-12-29)."""
    goals = session.active_objectives
    return turns < 12 and (promises.SECOND_STEP in goals or promises.FIRST_JOB in goals and _HACHI in session.present)


_PRICE = re.compile(r"\byou(?:['’]ll| will| must| have to| need to)?\s+(?:pay|owe)\b|\b(?:fees?|the price is|upfront)\b", re.I)


# She said "Jun Arakawa's case is not for me" while handing it over; Jun said the same on taking it (live, 2026-12-29).
_NOT_MINE = re.compile(r"\bcase\b[^.!?]*\b(?:is(?:n['’]t| not)) for me\b", re.I)


# "That's five hundred for the night", "One hundred thousand yen": Jun, to someone who came to sing. Nobody has money to count here (live, 2027-01-02).
_TAB = re.compile(r"\b(?:hundred|thousand|million|ten|twenty|fifty|\d[\d,]+)\b[^.!?]*\b(?:yen|credits|for (?:the|a|one) (?:full )?(?:night|song|look|room))\b|\bgot a price\b", re.I)
_HE_PAYS = re.compile(r"\bI(?:['’]ll| will)? (?:pay|give|owe)\b|\byou(?:['’]ll| will)? (?:get|earn|made)\b|\byours\b", re.I)


def no_price(on: str | bool, speaker: str, text: str) -> str:
    """Hachi asked a new player for 500 thousand yen for the case they were only fetching (test 2026-12-29)."""
    if speaker == _JUN and not str(on).startswith("Engine") and _TAB.search(text):  # at the handover he is the one who pays
        text = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not _TAB.search(s) or _HE_PAYS.search(s))
    if not on or speaker not in (_HACHI, _JUN):
        return text
    return " ".join(s for s in re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", text)
                    if not _PRICE.search(s) and not _NOT_MINE.search(s) and not (speaker == _HACHI and re.search(r"\byen\b", s, re.I)))


def after(session: Session, player_id: str, narration: str, handover: str = "") -> None:
    """The narrator had Hachi hand it over in answer to words `step` didn't recognise: it counts."""
    if handover.startswith("Engine: Jun"):
        felt.trust(session, player_id, add_contact(session, player_id, _JUN, "fixer"), *((-1, "the seal on his case was broken") if opened(session) else (1, f"the case came sealed, as {felt.you(session, player_id)} agreed")))
    if (player_id in session.characters and promises.FIRST_JOB in session.active_objectives
            and (_HACHI in session.present or session.location in _HACHI_PLACES) and _HANDED.search(narration)):
        _give_case(session, player_id)


def next_move(session: Session, player_id: str | None = None) -> str | None:
    """The step toward the goal on top, or else on through the city for somebody seeing it."""
    from narrator import aims  # lazy: it reads felt
    if step := _toward(session, player_id):
        return step
    seeing = next((g for g in session.active_objectives if aims.background(g)), None)
    if seeing or session.active_objectives:
        return aims.suggest(session, seeing) if seeing and not session.in_combat else None
    return _more_work(session, player_id)


def _more_work(session: Session, player_id: str | None) -> str | None:
    """Everything done and nothing on top any more (beginner replay, 2026-12-30): somebody here with a job, else Jun, who asked them to come back."""
    from narrator import episode, mysteries, table  # lazy: they read felt
    if not any(j["kind"] == "done" for j in session.journal) or session.in_combat or episode.on(session) or declined(session) or player_id and table.alone(session, player_id):
        return None
    ask = 'I ask {}: "Do you have work for me?"'
    for who in session.present:
        if mysteries.has_offer(session, who) and mysteries.offer(session, ask.format(who)):
            return ask.format(who)
    at = known_place(clock.where(session, _JUN) or _JUN_PLACE)
    return f"I go to {at} to see Jun." if at and at != session.location and mysteries.has_offer(session, _JUN) else None


def _toward(session: Session, player_id: str | None = None) -> str | None:
    """The plain step toward the goal on top, for one of the suggestions: a player who only taps hacked gates for nine turns
    and never met Hachi (test game 2026-12-29). None when the goal names no place, or the player is already there."""
    from narrator import aims  # lazy: it reads felt
    goals = [g for g in promises.goals(session) if g not in aims.not_mine(session, player_id)]
    if not goals or session.in_combat:
        return None
    if step := _step(session, goals[0], player_id):
        return step
    # "Pay Mei Lan's invoice", made up on the way in, lay on top of the case she had the answer to: four turns of looking around (live, 2026-12-31).
    from narrator import mysteries  # lazy: it reads the clocks, which read felt
    return next((s for g in goals[1:] if (s := mysteries.next_step(session, g)) and s.startswith("I ask ")), None)


def _step(session: Session, goal: str, player_id: str | None) -> str | None:
    from narrator import aims  # lazy: it reads felt
    here = session.location or ""
    if step := aims.suggest(session, goal, player_id):
        return step
    if goal in (promises.FIRST_JOB, promises.SECOND_STEP):
        who, usual, ask = ((_HACHI, "Hachi's pier", "I ask Hachi for Jun's case.") if goal == promises.FIRST_JOB else
                           (_JUN, _JUN_PLACE, "I give Jun the sealed case."))
        at = clock.where(session, who) or usual
        there = here == at or who == _HACHI and who in session.present and here in (*_HACHI_PLACES, usual)
        return ask if there else f"I go to {'' if at == usual else 'the '}{at} to see {who.split()[0]}."
    from narrator import mysteries  # lazy: it reads the clocks, which read felt
    if step := mysteries.next_step(session, goal):
        return step
    place = known_place(goal)
    district = _where(kuroshio(), here)[1]
    if not place or place == here or district and district.name == place:
        return None
    return f"I go to {place}."
