"""Several players in one scene: the turn is the turn of whoever took it. Live with three players (2026-12-30): Kit punched the pipe and
"Noa punches the pipe" came back, and every turn told what the two friends did, thought and noticed. No model calls."""

import re

from engine.session import Session
from narrator import apart

_SENTENCE = re.compile(r"(?<=[.!?…])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+")
_THEN = re.compile(r"(?:They|Their|He|His|She|Her)\b")


def _friends(session: Session, player_id: str) -> list[str]:
    return [c.name for p, c in session.characters.items() if p != player_id]


_ALONE = re.compile(r"\b(?:do(?:n['’]?t| not)|never) (?:want|feel like|wish) (?:to )?(?:talk|speak|talking|speaking|see|meet|company)(?:ing)?\b(?: (?:to|with) (?:any|every|some|people)\w*| any\w*| people)?(?=\W*(?:$|[.,;!]|tonight|now|right now|and\b))|"
                    r"\b(?:want|like|need|prefer) to be (?:left )?alone\b|\b(?:sit|stay|stand|walk|be) alone\b|\bleave me alone\b|\bkeep(?:ing)? to myself\b|\bavoid(?:ing)? (?:people|every(?:body|one)|any(?:body|one))\b", re.I)
_REACHES_OUT = re.compile(r"[\"“?]|\b(?:ask|say|tell|talk|speak|greet|call|text|thank|wave|join|meet|help|visit|approach (?!the (?:door|edge|water|window|railing|cat))|order|buy|fight|attack|follow (?:him|her|them)|sit (?:down )?(?:with|next to))\b", re.I)


def reaches_out(text: str) -> bool:
    from narrator.world import _mentions, _normalize, kuroshio
    return bool(_REACHES_OUT.search(text)) or any(_mentions(n, _normalize(text)) for n in kuroshio().npcs)


def alone(session: Session, player_id: str, action: str = "") -> bool:
    """ "I don't want to talk to anybody", and a skewer seller followed the shy poet for five turns (live, 2026-12-30). Holds until the
    player turns to somebody."""
    mine = [line.split(": ", 1)[1] for line in session.log if line.startswith(f"{player_id}: ")]
    for said in [action, *reversed(mine[-8:])]:
        if _ALONE.search(said):
            return True
        if said and reaches_out(said.removeprefix("> ")):
            return False
    return False


def leave_be(session: Session, narration: list) -> None:
    """Nobody walks up: speech goes, and so do sentences about whoever spoke or stood near, while something is left to read."""
    near = {n for n in (*session.present, *(seg.speaker for seg in narration)) if n != "narrator"}
    names = "|".join(re.escape(w) for n in near for w in {n, n.split()[0]})
    kept, cut = [], False
    for seg in narration:
        if seg.speaker == "narrator":
            out = []
            for s in _SENTENCE.split(seg.text.strip()):
                # "No one sees you. No one follows." is the note read out; "He doesn't look up" is about somebody just cut.
                cut = bool(names and re.search(rf"\b(?:{names})\b", s, re.I)) or cut and bool(_THEN.match(s))
                if not cut and not re.match(r"(?:No one|Nobody)\b", s):
                    out.append(s)
            if out:
                kept.append((seg, " ".join(out)))
    if kept:
        for seg, text in kept:
            seg.text = text
        narration[:] = [seg for seg, _ in kept]
    elif told := [seg for seg in narration if seg.speaker == "narrator"]:
        narration[:] = told


def left_behind(session: Session, action: str, narration: list) -> None:
    """The saké seller of the last platform sold on in the izakaya (live, 2026-12-30): a walk-on stays where they were."""
    from narrator.speakers import known
    before = [m[1].lower() for line in session.log[-25:] if (m := re.match(r"([^\[:]{2,40}): ", line))]
    gone = [seg for seg in narration if seg.speaker != "narrator" and seg.speaker.lower() in before and not known(seg.speaker) and seg.speaker.lower() not in action.lower()]
    if gone and len(gone) < len(narration):
        narration[:] = [seg for seg in narration if seg not in gone]


ALONE = ("\n\nEngine: the player wants to be left alone. They are the only person in this scene; do not point that out. Tell what they do, "
         "the weather, the light, and one small quiet thing worth noticing. No danger and no hook.")


def note(session: Session, player_id: str) -> str:
    """For the storyteller."""
    friends = _friends(session, player_id)
    if not friends or player_id not in session.characters:
        return ""
    me = session.characters[player_id].name
    return f"\n\nEngine: this is {me}'s turn. {me} does this, nobody else. {' and '.join(friends)} {'is' if len(friends) == 1 else 'are'} played by other people: never write what they do, say, think or notice."


def _named(names: list[str]) -> str:
    return "|".join(re.escape(n) for full in names for n in dict.fromkeys((full, full.split()[0])))


def spoken_to(session: Session, player_id: str, action: str) -> str | None:
    """The other player this is said to. "I ask Kit why they came to this city", and Mama Sato answered for Kit (two players, 2026-12-31)."""
    friends = _friends(session, player_id)
    said = re.sub(r"[\"“][^\"”]*[\"”]", " ", action)
    m = friends and re.search(rf"\b(?:ask|tell|answer|warn|thank|text|message|call|phone|(?:say|write|send|talk|speak|whisper|reply|explain|admit|confess|promise|apologi[sz]e)\b[^.!?]{{0,30}}?\b(?:to|with))\s+(?P<who>{_named(friends)})\b", said, re.I)
    return next((f for f in friends if m["who"].lower() in (f.lower(), f.split()[0].lower())), None) if m else None


_TOUCH = (r"\bI\s+(?:\w+ly\s+)?(?P<verb>punch|hit|kick|slap|shove|push|tackle|trip|stab|shoot|attack|fight|headbutt|elbow|strangle|choke|wrestle|grab|hug|kiss|pat|poke|tickle|"
          r"high-five|hold|pull|lift|carry|nudge|embrace|pinch)\b[^.!?,]{{0,25}}?\b(?P<who>{names})\b(?!['’]s (?!face|arm|hand|shoulder|collar|head|back|nose))")


def touched(session: Session, player_id: str, action: str) -> str | None:
    """The other player this is done to. Kit punched Ren, the dice said no, and Kit lost the health while Ren's nose bled; a hug was
    answered with one line about a collar (live, 2027-01-01). At a table, whoever it is done to says what comes of it."""
    friends = [f for f in _friends(session, player_id) if f not in apart.away(session, player_id)]
    m = friends and re.search(_TOUCH.format(names=_named(friends)), re.sub(r"[\"“][^\"”]*[\"”]", " ", action), re.I)
    return next((f for f in friends if m["who"].lower() in (f.lower(), f.split()[0].lower())), None) if m else None


def touch_note(session: Session, player_id: str, friend: str) -> str:
    me = session.characters[player_id].name
    return (f"\n\nEngine: {me} does this to {friend}, who is played by another person and says in their own turn what comes of it. Show exactly this act in the first "
            f"sentence, with both names. Nobody is wounded or bleeding, and do not say what {friend} does or feels. Nobody else joins in or speaks. Then one thing "
            "the place does around the two of them. Two or three sentences. Then stop.")


def _third_person(name: str, action: str) -> str:
    """"I hug Kit." is "Ren hugs Kit." """
    m = re.search(r"\bI\s+((?:\w+ly\s+)?)(\w+)\b([^.!?,;]*?)(?=\s+and\b|[.!?,;]|$)", action)
    if not m:
        return ""
    verb = m[2].lower()
    verb = verb[:-1] + "ies" if re.search(r"[^aeiou]y$", verb) else verb + ("es" if re.search(r"(?:s|sh|ch|x|z|o)$", verb) else "s")
    rest = re.sub(r"\bmy\b", "their", re.sub(r"\bme\b", "them", m[3]))
    return f"{name} {m[1]}{verb}{rest}."


def show_touch(session: Session, player_id: str, action: str, narration: list) -> None:
    """The act itself is always told: a hug came back as "Ren looks at Kit. The room goes on around them." (live, 2027-01-01)."""
    act = _third_person(session.characters[player_id].name.split()[0], action)
    told = next((seg for seg in narration if seg.speaker == "narrator"), None)
    if not act or not told:
        return
    stem = act.split()[1 + act.split()[1].endswith("ly")][:4].lower()
    if stem[:3] not in told.text.lower():
        told.text = act if "The room goes on around them." in told.text else f"{act} {told.text}"


def between_players(session: Session, player_id: str, friend: str) -> str:
    me = session.characters[player_id].name
    if friend in apart.away(session, player_id):
        return (f"\n\nEngine: {friend} is somewhere else, so {me} sends this by phone. {friend} is played by another person and answers in their own turn. Nobody else "
                f"answers or comments. Two sentences: {me} sending it, and one thing the place does around {me}. Then stop.")
    return (f"\n\nEngine: {me} says this to {friend}, who is played by another person and answers in their own turn. Nobody else answers, comments or "
            f"interrupts. Two or three sentences: how {me} says it, and one thing the room does around the two of them. Then stop.")


def only_the_room(session: Session, player_id: str, friend: str, narration: list) -> None:
    """The others keep quiet while two players talk."""
    story = [seg for seg in narration if seg.speaker == "narrator"]
    if story:
        narration[:] = story
    elif narration:
        me = session.characters[player_id].name.split()[0]
        narration[0].speaker = "narrator"
        narration[0].text = (f"{me}’s message goes out. The screen dims." if friend in apart.away(session, player_id)
                             else f"{me} looks at {friend.split()[0]}. The room goes on around them.")
        del narration[1:]


def no_guessed_gender(session: Session, narration: list) -> None:
    """"Kit leans close, her voice low": the game never asks what a player is (live, 2026-12-31). Their own sentences say their, and the
    name again where one starts with She or He. Left alone when somebody else in the scene could be meant."""
    if len(session.characters) < 2:
        return
    from narrator.speakers import gender
    players = "|".join(re.escape(c.name.split()[0]) for c in session.characters.values())
    here = {gender(session, n) for n in session.present}
    words = {w: g for g, ws in (("female", ("her", "she")), ("male", ("his", "he"))) for w in ws if g not in here and None not in here}
    own, start = ("|".join(w for w in words if w in ws) for ws in (("her", "his"), ("she", "he")))
    if not own:
        return
    who = None
    for seg in narration:
        if seg.speaker != "narrator":
            continue
        out = []
        for s in _SENTENCE.split(seg.text.strip()):
            if m := re.match(rf"({players})\b", s):
                who = m[1]
            elif re.match(r"(?:An?|The)\s", s):
                who = None
            if who:
                s = re.sub(rf"^(?:{start})\b(?=\s+\w+s\b)", who, s, flags=re.I)
                s = re.sub(rf"\b(?:{own})\b(?=\s+[a-z])(?!\s+(?:to|and|with|for|in|on|at|as|from)\b)", lambda m: "Their" if m[0][0].isupper() else "their", s, flags=re.I)
                if "his" in own.split("|"):
                    s = re.sub(r"\b([Hh])im\b", lambda m: "Them" if m[1] == "H" else "them", s)  # "it belongs to him now": Bo (live, 2027-01-01)
            out.append(s)
        seg.text = " ".join(out)


def still_failed(session: Session, player_id: str) -> str:
    """She fell off the fire escape and looked for a bed on the roof the turn after (live, 2026-12-31)."""
    if player_id not in session.characters:
        return ""
    name = session.characters[player_id].name
    for n in range(len(session.log) - 1, -1, -1):
        if session.log[n].startswith(f"{player_id}: "):
            lost = any(re.match(rf"{re.escape(name)} rolls (?:Athletics|Stealth)\b.*\ba (?:critical )?failure\b", l) for l in session.log[n:])
            tried = session.log[n].split(": ", 1)[1].removeprefix("> ").strip()
            return (f"\n\nEngine: {name}'s last try (\"{tried[:120]}\") failed and stays failed: they are not where it would have brought them. "
                    "What they do now starts from where they ended up.") if lost else ""
    return ""


def keep_to_turn(session: Session, player_id: str, action: str, narration: list) -> None:
    friends = _friends(session, player_id)
    if not friends or player_id not in session.characters:
        return
    me, names = session.characters[player_id].name.split()[0], _named(friends)
    own = action.split(": ", 1)[-1] if re.match(r"[\w-]+: > ", action) else action
    verb = re.match(r"\W*I\s+(?:\w+ly\s+)?(\w{4,})", own)
    told = [seg for seg in narration if seg.speaker == "narrator"]
    first = _SENTENCE.split(told[0].text.strip())[0] if told else ""
    if verb and (who := re.match(rf"({names})\b(?!,| and\b)", first)) and re.search(rf"\b{verb[1][:4]}", first, re.I) and not re.search(rf"\b{who[1]}\b", own):
        for seg in told:  # the right deed, the wrong name
            seg.text = re.sub(rf"\b{re.escape(who[1])}\b", me, seg.text)
    kept = []
    for seg in told:
        out, cut = [], False
        for s in _SENTENCE.split(seg.text.strip()):
            theirs = bool(re.match(rf"(?:{names})(?:['’]s?)?(?:, [^,.]{{2,30}},)?\s+(?!and\b)", s))  # "Kit, below, crouches low"
            cut = theirs or cut and not re.match(rf"(?:{re.escape(me)}|An?|The)\b", s)  # until somebody else is the subject
            if not (theirs or cut and _THEN.match(s)):
                out.append(s)
        kept.append(" ".join(out))
    if any(kept):  # nothing else in it: better their friend than an empty turn
        for seg, text in zip(told, kept):
            seg.text = text
        narration[:] = [seg for seg in narration if seg.text.strip()]
