"""Out-of-character messages: "(ooc) how do I check my inventory?", "undo that".

Dry run 2026-11-06: these went to the narrator, so Mama Sato answered a question about the screen in character and
"undo" was played as dialogue. They now skip the story and get a short, plain answer from a help desk that knows the
screen and the rules. Neither the question nor the answer reaches the narrator (both are bracketed log lines).
"""

import re

from engine import phone
from narrator.world import kuroshio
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
- Typing "undo", or "Take back" under your last move, takes back that one move. Not after dice or in a fight: then what happened stays.
- Chrome costs humanity and is paid in installments; miss them and Hoshikawa's torite come for it."""

_FALLBACK = ("Out of character: your skills, things and goals are on your character sheet, on the left (Ctrl+K). "
             "Type \"undo\" to take back your last move, or just describe what your character does next.")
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


_TEXTS = re.compile(r"\W*I\s+(?:(?:text|message)|(?:send|write)\s+(?:a\s+)?(?:text|message)\s+to)\s+((?:Old |Mama |Captain )?\w+)(?:\s+(?:Arakawa|Kirigaya|Hara|Sato))?\b\s*[:,]?\s*"
                    r"(?:(?:back|and (?:say|tell \w+|ask(?: (?!about\b)\w+)?)|to (?:say|tell \w+|ask(?: (?!about\b)\w+)?)|saying|that)\b\s*[:,]?\s*)?(.+)$", re.I | re.S)


# "I call Jun to ask about the case": nobody picks up in this city, they write. So it goes out as a text (suggested twice, live, 2027-01-02).
_RINGS = re.compile(r"^(\W*I\s+)(?:call|phone|ring)(\s+(?:Old |Mama |Captain )?\w+(?:\s+(?:Arakawa|Kirigaya|Hara|Sato))?\s+(?:and|to)\s+(?:say|tell|ask)\b)", re.I)


def texts(session, player_id: str, action: str) -> tuple[str, str] | None:
    """"I text Saeko: want to get tea with me?": (who, what). She was told to open Phone and write it all again, twice (live, 2027-01-02)."""
    m = _TEXTS.match(_RINGS.sub(r"\1text\2", action))
    who = m and phone.find_contact(phone.phone_of(session, player_id)["contacts"], m[1])
    words = m[2].strip().strip("\"“”").strip() if m else ""
    words = f"I wanted to ask {words}" if words.lower().startswith("about ") else words
    return (who["name"], words) if who and who["name"] not in session.present and words else None


_NOTES = re.compile(r"^\W*(?:what do (?:i|we) know(?: so far| now)?|(?:i )?(?:write|note|jot)(?: down)? (?:what|everything) (?:i|we) (?:know|have|learned|found)[^.\"“]*|"
                    r"(?:i )?(?:read|check|go over|go through|look at|look through|look over|review) (?:my|our|the) notes)\W*$", re.I)


def notes(session, player_id: str) -> str:
    """A detective writes down what they know, and a bystander read the room out instead (live, 2026-12-31). Only what they were told."""
    from narrator import aims, mysteries  # lazy: mysteries reads the action rules
    told = [f"{s['who']}: “{s['line']}”" for event, who in session.clues.items() for s in mysteries.truths().get(event, {}).get("says", []) if s["who"] in who]
    left = [g for g in promises.goals(session) if g not in aims.not_mine(session, player_id)]
    return " ".join(["Your notes.", f"Still open: {'; '.join(left)}." if left else "Nothing open.", f"What you were told: {' '.join(told[-6:])}" if told else "Nobody has told you anything worth underlining yet."])


# Somebody back after days away: eleven ways of asking, and every one went to the storyteller, who guessed (test 2027-01-02).
_BACK = re.compile(r"^\W*(?:(?:so )?where (?:was|were) (?:i|we)(?: again)?|what (?:was i|were we|am i) doing(?: again| here)?|what(?: has|'s|’s)? happened (?:so far|last time|before|until now)|(?:please )?remind me|recap|"
                   r"(?:i(?: a|['’])?m? ?(?:have |ve )?)?forg[oe]t(?:ten)? (?:what|where|everything)[^.\"“]*|i (?:try to )?remember what happened(?: (?:so far|last time|before|last night))?)\W*$", re.I)
_WHO_IS = re.compile(r"^\W*who(?:['’]s| is| was) ([A-ZŌ][\w'’ -]{2,30}?)(?: again)?\W*$", re.I)
_WHERE = re.compile(r"^\W*where (?:am i|are we)(?: now)?\W*$", re.I)


def _last_said(session, who: str) -> str:
    line = next((line for line in reversed(session.log) if line.startswith(f"{who}: ")), "")
    return f"Last heard: “{line.partition(': ')[2].strip()}”" if line else ""


def back(session, player_id: str) -> str:
    """Where you are, who is here, what you did last and what you are after. Only what the save knows."""
    from narrator import aims  # lazy: it reads the action rules
    did = [unwrap(line.partition(": ")[2])[0].strip() for line in session.log if line.startswith(f"{player_id}: ")][-3:]
    goals = [g for g in promises.goals(session) if g not in aims.not_mine(session, player_id)][:3]
    known = [f"{n} ({p['who']}, {p['place']})" if p.get("place") else f"{n} ({p['who']})" for n, p in sorted(session.people.items(), key=lambda x: -x[1].get("turn", 0))][:3]
    return " ¶ ".join(x for x in (f"Where: {session.location}" if session.location else "", f"With you: {', '.join(session.present)}" if session.present else "With you: nobody",
                                f"You did last: {' '.join(did)}" if did else "", f"You are after: {'; '.join(goals)}" if goals else "", f"You met: {'; '.join(known)}" if known else "") if x)


def _just_woke(session, player_id: str) -> bool:
    for line in reversed(session.log):
        if line.startswith("[moved: ") and line.endswith("(beaten)]"):
            return True
        if line.startswith(f"{player_id}: ") or line.startswith("[moved: "):
            return False
    return False


def by_phone(session, player_id: str, chip: str) -> str | None:
    """A suggested call as the text it is; "" when it says nothing to write. None: no call to anybody they know."""
    m = _CALLS.match(chip)
    who = m and phone.find_contact(phone.phone_of(session, player_id)["contacts"], m[1])
    if not who or who["name"] in session.present:
        return None
    mail = texts(session, player_id, chip)
    return f"I text {who['name'].split()[0] if who['name'].split()[0] not in ('Old', 'Mama', 'Captain') else who['name']}: {mail[1]}" if mail else ""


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
    if _BACK.match(text):
        return back(session, player_id)
    if _WHERE.match(text) and session.location:
        return f"You are at {session.location}." + (f" Here with you: {', '.join(session.present)}." if session.present else "")
    if m := _WHO_IS.match(text):
        who = next((n for n in (*session.people, *(n.name for n in kuroshio().npcs)) if m[1].lower() in (n.lower(), n.split()[0].lower(), n.split()[-1].lower())), None)
        if who and (said := _last_said(session, who)):  # somebody never met stays a question for the story
            p = session.people.get(who)
            return f"{who}{': ' + p['who'] + ', met in ' + p['district'] if p and p.get('district') else ', somebody you have met'}. {said}"
    if _PRYING.search(text):  # "You reach for the secret, but it isn't there." (live, 2026-12-31)
        return "Secrets are for finding out in the story: ask people, look around, follow a lead."
    if re.match(r"^\W*I\s+(?:call|hail|order|get|take|grab|catch)\s+(?:a|the)\s+(?:taxi|cab)\W*$", text, re.I):
        return "Where to? Write the place, like \"I take a taxi to Hachi's pier\", or tap it on the map."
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
