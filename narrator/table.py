"""Several players in one scene: the turn is the turn of whoever took it. Live with three players (2026-12-30): Kit punched the pipe and
"Noa punches the pipe" came back, and every turn told what the two friends did, thought and noticed. No model calls."""

import re

from engine.session import Session

_SENTENCE = re.compile(r"(?<=[.!?…])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+")
_THEN = re.compile(r"(?:They|Their|He|His|She|Her)\b")


def _friends(session: Session, player_id: str) -> list[str]:
    return [c.name for p, c in session.characters.items() if p != player_id]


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
