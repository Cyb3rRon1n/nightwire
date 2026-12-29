"""One person answers one question. Asked "How is your nephew?", the storyteller described the rain, twice (live test
2026-12-28): a whole scene is too much to ask for when one line is missing. This asks for that line only, with the
person's own card. Replaces redoing the scene, so it is quicker too."""

from engine.session import Session
from narrator.souls import play
from narrator.ties import ties_line
from narrator.world import kuroshio

_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 300}}, "required": ["answer"],
           "additionalProperties": False}
_RULES = ("You are {name}, a person in a cyberpunk city. {card}\n{ties}\nWhat goes on inside you, which you never say out loud: {soul}\nYou are at {place}. Someone in front of you speaks to you or does something. "
          "Answer out loud, in one or two short sentences, in your own voice. Really answer: say a plain fact, name a price, or "
          "say plainly that you don't know or won't tell. Never give away your secret outright. No riddles, no actions, no "
          "stage directions, and don't repeat the question.")


async def answer(client, session: Session, who: str, action: str) -> str:
    """Their line, or "" when they aren't someone we know or the model fails."""
    npc = next((n for n in kuroshio().npcs if n.name == who), None)
    if npc is None:
        return ""
    recent = "\n".join(l for l in session.log if not l.startswith("["))[-600:]
    try:
        got = await client.judge([
            {"role": "system", "content": _RULES.format(name=who, card=npc.card, soul=play(who) or "nothing you would tell", ties=ties_line(session, action) or "", place=session.location or "home")},
            {"role": "user", "content": f"Just before:\n{recent}\n\nNow: {action}"}], _SCHEMA)
        text = " ".join(str(got.get("answer", "")).split()).strip('"“” ')
    except Exception:  # noqa: BLE001 - the redo is still there
        return ""
    return text.removeprefix(f"{who}:").strip()
