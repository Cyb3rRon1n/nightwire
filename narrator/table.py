"""Several players in one scene: the turn is the turn of whoever took it. Live with three players (2026-12-30): Kit punched the pipe and
"Noa punches the pipe" came back, and every turn told what the two friends did, thought and noticed. No model calls."""

import re

from engine.session import Session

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
    names = "|".join(re.escape(w) for n in near for w in {n, n.split()[0]} if len(w) > 2)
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
            theirs = bool(re.match(rf"(?:{names})(?:['’]s?)?\s+(?!and\b)", s))
            cut = theirs or cut and not re.match(rf"(?:{re.escape(me)}|An?|The)\b", s)  # until somebody else is the subject
            if not (theirs or cut and _THEN.match(s)):
                out.append(s)
        kept.append(" ".join(out))
    if any(kept):  # nothing else in it: better their friend than an empty turn
        for seg, text in zip(told, kept):
            seg.text = text
        narration[:] = [seg for seg in narration if seg.text.strip()]
