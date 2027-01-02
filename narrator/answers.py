"""One person answers one question. Asked "How is your nephew?", the storyteller described the rain, twice (live test
2026-12-28): a whole scene is too much to ask for when one line is missing. This asks for that line only, with the
person's own card. Replaces redoing the scene, so it is quicker too."""

import re

from engine.session import Session
from narrator import makeover, missing, people
from narrator.memory import knows, not_a_stranger, their_own
from narrator.risk import _BLOW
from narrator.souls import play
from narrator.ties import ties_line
from narrator.world import kuroshio

_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 300}}, "required": ["answer"],
           "additionalProperties": False}
_RULES = ("You are {name}, a person in a cyberpunk city. {card}\n{ties}\nWhat goes on inside you, which you never say out loud: {soul}\n{known}You are at {place}. Someone in front of you speaks to you or does something. "
          "Answer out loud, in one or two short sentences, in your own voice. Really answer: say a plain fact, name a price, or "
          "say plainly that you don't know or won't tell. Never give away your secret outright. No riddles, no actions, no "
          "stage directions, and don't repeat the question.")


def only_words(text: str, action: str = "") -> str:
    """What they say, without the story around it: "He orders ramen. I say, 'A fee applies.'" and "You punch him." came back as
    Captain Ide's own words (live, 2026-12-31)."""
    said = re.findall(r"(?:^|(?<=\s))['‘\"“]([A-Z](?:(?<=\w)['’](?=\w)|[^'‘’\"“”])+[.!?…,])['’\"”](?=\s|$)", text)
    if said and re.search(r"\b(?:I|he|she|they) (?:say|says|ask|asks|reply|replies|answer|answers)\b|^(?:A|The|He|She|They)\b", text):
        return " ".join(said)
    did = set(re.findall(r"\w+", action.lower())) - {"i"}
    if re.match(r"You\s+[a-z]+", text) and set(re.findall(r"\w+", text.lower())) - {"you"} <= did:
        return ""
    return text


def _reads_out(text: str, note: str) -> bool:
    """"Child, they promised you this and have now kept it: come back tomorrow. Say what that means to you." (Mama Sato, live 2027-01-02)."""
    said, told = (" ".join(re.findall(r"\w+", t.lower())) for t in (text, note))
    words = said.split()
    return any(" ".join(words[i:i + 5]) in told for i in range(len(words) - 4))


async def answer(client, session: Session, who: str, action: str, card: str = "", note: str = "") -> str:
    """Their line, or "" when they aren't someone we know or the model fails."""
    if _BLOW.search(action):  # nobody answers a punch: it came back as "You hit him again." twice (live, 2026-12-31)
        return ""
    npc = next((n for n in kuroshio().npcs if n.name == who), None)
    met = session.people.get(who)
    shop = who == makeover.TAILOR and session.location == makeover.SHOP
    if npc is None and met is None and not shop and not card:
        return ""
    card = card or (next(p.card for p in kuroshio().places if p.name == makeover.SHOP) if shop else npc.card if npc else f"You are {met['who']}. On your mind tonight: {people.mind(session, who)}. You know no secrets.")
    known = "; ".join(knows(session, who)[-4:])[:500]
    known = f"You know the one in front of you well enough. You remember: {known}. Never ask their name or treat them as new.\n" if known else ""
    if search := missing.line(session):
        known += search + "\n"
    recent = "\n".join(l for l in session.log if not l.startswith("["))[-600:]
    try:
        got = await client.judge([
            {"role": "system", "content": _RULES.format(name=who, known=known, card=card, soul=play(who) or "nothing you would tell", ties=ties_line(session, action) or "", place=session.location or "home")},
            {"role": "user", "content": f"Just before:\n{recent}\n\nNow: {action}" + (f"\n\n({note})" if note else "")}], _SCHEMA)
        text = " ".join(str(got.get("answer", "")).split()).strip('"“” ')
        text = only_words(text.removeprefix(f"{who}:").strip(), action)
    except Exception:  # noqa: BLE001 - the redo is still there
        return ""
    if note and _reads_out(text, note):
        return ""
    if re.search(r"[.!?]\s+[\"“]", text):  # 'You hit him again. ... "You don't get to leave here, Tetsu."': a scene, no answer (live, 2026-12-31)
        return ""
    # "There is no train. You'll have to pay extra for the delay." five turns running: the last line was right there to copy
    # (test game 2026-12-29).
    if text and any(text.lower() in l.lower() for l in [l for l in session.log if not l.startswith("[")][-12:]):
        return ""
    return not_a_stranger(session, who, their_own(session, who, text.removeprefix(f"{who}:").strip()))
