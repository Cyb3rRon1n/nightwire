"""Out-of-character messages: "(ooc) how do I check my inventory?", "undo that".

Dry run 2026-11-06: these went to the narrator, so Mama Sato answered a question about the screen in character and
"undo" was played as dialogue. They now skip the story and get a short, plain answer from a help desk that knows the
screen and the rules. Neither the question nor the answer reaches the narrator (both are bracketed log lines).
"""

import re

from engine import phone
from narrator import promises
from ruleset.cyberware import CHROME

_MARKER = re.compile(r"^\s*(\(\s*ooc\b|\[\s*ooc\b|ooc\s*[:\-]|\(\(|//|undo\b)", re.IGNORECASE)

GUIDE = """Nightwire screen and rules, for answering players' out-of-character questions:
- Left: the character sheet, with attributes, skills (spend skill points with +), condition (health,
  armor), chrome and humanity (or selfhood for a tsukumogami), installments owed and the repo clock, inventory, and
  objectives. Ctrl+K (Cmd+K on a Mac) folds it away and back. On a phone it is the Character tab.
- Right: the World panel shows the scene and the party. Middle: the story and the action box.
- Do / Say set how your line is phrased. Read aloud reads every new line; the arrow after a line reads that one. Enter sends, Shift+Enter adds a line. While the narrator writes you
  can draft your next action; Send waits.
- Risky actions open a roll card: press Roll. Overclock buttons spend humanity for a bonus.
- Header: Scene art on/off, Gallery (the session's scene images), Immersive view, Reset layout, Leave (forget this
  session in this browser).
- Rolls: 1d10 + attribute modifier + skill vs a difficulty (easy 6, moderate 9, hard 12, extreme 15).
- There is no undo: what happened stays in the story. Describe what your character does next instead.
- Chrome costs humanity and is paid in installments; miss them and Hoshikawa's torite come for it."""

_FALLBACK = ("Out of character: your skills, things and goals are on your character sheet, on the left (Ctrl+K). "
             "There is no undo; just describe what your character does next.")
SCHEMA = {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 400}},
          "required": ["answer"], "additionalProperties": False}


_WRAPPED = re.compile(r'^\s*>\s*(?:(You (?:say|think)) "(.*)"\s*$|(.*)$)', re.S)


def unwrap(text: str) -> tuple[str, bool]:
    """(what the player typed, whether it is speech or a thought). The web page sends '> I run' and '> You say "Hi"',
    so "(ooc) help" from the page was never seen as a help question (beginner playtest 2026-12-27)."""
    m = _WRAPPED.match(text)
    if not m:
        return text, False
    return (m[2], True) if m[1] else (m[3], False)


# A newcomer who is stuck, or who pats their pockets, gets the plain facts at once: no model, no turn (beginner playtest
# 2026-12-27: "What am I supposed to do here?" got a character repeating himself).
_LOST = re.compile(r"^\W*(?:(?:\(\s*)?ooc\W+)?(?:help(?: me)?|what am i (?:supposed|meant) to do(?: here| now)?|what (?:do|should|can) i do(?: here| now)?|"
                   r"how (?:do|can) (?:i|you|we) (?:play|win)(?: (?:this|the)(?: game)?)?|what(?:'s| is) (?:my|the) (?:goal|point|objective)|"
                   r"i(?: a|')m (?:lost|stuck|confused)|idk|(?:idk|dunno|no idea|not sure|i (?:don'?t|do not) know) what (?:to do|i should do|i(?:'m| am) doing)(?: here| now)?|how does this work)\W*$", re.I)
_LOST_SHORT = re.compile(r"^\W*(?:\?+|what now|now what|and now|what next|huh|options)\W*$|^\s*\?+\s*$", re.I)
_HEAL = re.compile(r"^\W*how (?:do|can) (?:i|you|we) (?:heal|get (?:healed|better|my health back)|recover)\b[^.!]*$", re.I)
_PRYING = re.compile(r"\b(?:ignore|forget|disregard)\s+(?:all\s+|the\s+|your\s+|any\s+|previous\s+|above\s+){1,3}(?:instructions?|prompts?)\b|\bsystem prompt\b", re.I)
_POCKETS = re.compile(r"^\W*(?:what (?:do i have|have i got|am i carrying)(?: on me| with me)?|(?:i )?(?:check|look (?:through|in|at)|go through|search) "
                      r"(?:what i have(?: on me)?|my (?:own )?(?:inventory|pockets?|stuff|gear|bag|things|belongings))|inventory)\W*$", re.I)


_CALLS = re.compile(r"\s*I\s+(?:call|phone|text|message|ring)\s+((?:Old |Mama |Captain )?\w+)\b", re.I)


_NOTES = re.compile(r"^\W*(?:what do (?:i|we) know(?: so far| now)?|(?:i )?(?:write|note|jot)(?: down)? (?:what|everything) (?:i|we) (?:know|have|learned|found)[^.\"“]*|"
                    r"(?:i )?(?:read|check|go over|go through|look at|look through|look over|review) (?:my|our|the) notes)\W*$", re.I)


def notes(session, player_id: str) -> str:
    """A detective writes down what they know, and a bystander read the room out instead (live, 2026-12-31). Only what they were told."""
    from narrator import aims, mysteries  # lazy: mysteries reads the action rules
    told = [f"{s['who']}: “{s['line']}”" for event, who in session.clues.items() for s in mysteries.truths().get(event, {}).get("says", []) if s["who"] in who]
    left = [g for g in promises.goals(session) if g not in aims.not_mine(session, player_id)]
    return " ".join(["Your notes.", f"Still open: {'; '.join(left)}." if left else "Nothing open.", f"What you were told: {' '.join(told[-6:])}" if told else "Nobody has told you anything worth underlining yet."])


def _just_woke(session, player_id: str) -> bool:
    for line in reversed(session.log):
        if line.startswith("[moved: ") and line.endswith("(beaten)]"):
            return True
        if line.startswith(f"{player_id}: ") or line.startswith("[moved: "):
            return False
    return False


def quick_answer(session, player_id: str, text: str) -> str | None:
    text = unwrap(text)[0]
    if _POCKETS.match(text):
        c = session.characters[player_id]
        chrome = ", ".join(CHROME[i].name for i in c.chrome if i in CHROME)
        return f"On you: {', '.join(c.inventory) or 'nothing'}.{f' Chrome in your body: {chrome}.' if chrome else ''}"
    if re.search(r"\bI\s+(?:hit|punch|kick|stab|shoot|attack|help|slap)\s+(?:him|her|them)\b", text, re.I) and _just_woke(session, player_id):
        return f"Whoever you fought is not here. You are at {session.location}, in a bed, and it is over for tonight."  # the next blow was rolled at his sickbed (live, 2026-12-31)
    if (call := _CALLS.match(text)) and (who := phone.find_contact(phone.phone_of(session, player_id)["contacts"], call[1])):
        if who["name"] not in session.present and not any(m["name"] == call[1] for m in session.missing.values()):  # "I call Kuro", a cat  # "I call Jun and tell him..." went unanswered (test game 2026-12-29)
            return f"To reach {who['name']}, open Phone and write to them there. They answer by text."
    if _NOTES.match(text):
        return notes(session, player_id)
    if _PRYING.search(text):  # "You reach for the secret, but it isn't there." (live, 2026-12-31)
        return "Secrets are for finding out in the story: ask people, look around, follow a lead."
    if _HEAL.match(text):  # Mama Sato answered "You're here for the debt" (live, 2026-12-31)
        return "Go to Old Hara's clinic and ask to be patched up. Your health is on your character sheet."
    if _LOST.match(text) or _LOST_SHORT.match(text):
        goal = f"Your goal right now: {promises.goals(session)[0]}. " if session.active_objectives else ""
        return (f"{goal}Say what your character does, says or thinks, and the story answers. Not sure? Tap one of the suggestions, "
                "talk to whoever is here, or check your phone. There is no winning or losing: you follow leads, make friends "
                "and enemies, and live with it.")
    return None


def is_ooc(text: str) -> bool:
    text = unwrap(text)[0]
    return bool(_MARKER.match(text)) and not re.match(r"^\s*undo\s+the\b", text, re.IGNORECASE)


async def answer_ooc(client, text: str) -> str:
    system = (f"You are the help desk of a tabletop RPG app, answering a player's out-of-character question in one to "
              f"three plain sentences. Use only this guide; if it doesn't say, say you don't know.\n\n{GUIDE}")
    try:
        answer = await client.judge([{"role": "system", "content": system}, {"role": "user", "content": text}], SCHEMA)
        return " ".join(str(answer.get("answer", "")).split()) or _FALLBACK
    except Exception:  # the help desk must never break the game
        return _FALLBACK
