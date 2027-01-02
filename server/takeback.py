"""Taking back the last move, once. "wait, no. undo that" was played as a move and the cook came anyway; "can I go back one turn?" got a
shrug from Mama Sato (live, 2027-01-02). A table allows it: Script Change has a Rewind card (https://thoughty.itch.io/script-change),
AI Dungeon an Undo (https://help.aidungeon.com/faq/how-to-play). Not after dice and not in a fight: there it would be a second throw."""

import copy
import re
from dataclasses import fields

from engine.session import Session
from narrator.ooc import unwrap

# ponytail: in memory, one move per game; gone after a restart of the server, and then the answer says so
_kept: dict[str, tuple[str, Session, str]] = {}
_STAY = {"session_id", "drawing", "sketching", "taken_back"}
_ASKS = re.compile(r"^\W*(?:\(?\s*ooc\W+)?(?:(?:oh|oops|ah|no|wait|sorry|please|hey|um+)\W+)*(?:(?:can|could|may) (?:i|we) (?:please )?|(?:i|we) (?:want|need|would like|['’]?d like) to |let(?: me|['’]s) )?"
                   r"(?:undo(?: (?:that|it|this|my last (?:move|action|turn)|the last (?:move|action|turn)|last turn))?|take (?:that|it|this) back|(?:go|step|turn) back (?:one|a|1) (?:turn|move|step)|"
                   r"rewind(?: (?:that|it|one turn|a turn))?|(?:redo|take back) (?:that|my last (?:move|action|turn)|the last (?:move|action|turn)))(?: please)?(?:,? (?:i|that|it) (?:didn['’]?t|did not|was|wasn['’]?t)\b[^.!?]*)?\W*$|^\s*<<\s*$", re.I)


def asks(message: dict) -> bool:
    """Typed alone. "I take that back. I say sorry" is said to somebody, and stays in the story."""
    text, speech = unwrap(str(message.get("text") or ""))
    return message.get("type") == "action" and message.get("chip") is None and not speech and bool(_ASKS.match(text))


def before(session: Session, message: dict) -> Session | None:
    return copy.deepcopy(session) if message.get("type") == "action" and not session.in_combat else None


def after(session: Session, player_id: str, message: dict, old: Session | None) -> None:
    """Keeps the story as it was before this move, or forgets it when something happened that can't be taken back."""
    if message.get("type") in ("read", "rate_turn", "dismiss_checkin"):
        return
    new = session.log[len(old.log):] if old else []
    if old and session.log[-1:] and session.log[-1].startswith("[ooc: ") and session.phone == old.phone:
        return  # a question to the game: the move before it can still go
    mine = next((line for line in new if line.startswith(f"{player_id}: ")), None)
    if mine and not session.in_combat and not any(line.startswith("[roll: ") for line in new):
        _kept[session.session_id] = (player_id, old, unwrap(mine.partition(": ")[2])[0].strip())
    else:
        forget(session)


def forget(session: Session) -> None:
    _kept.pop(session.session_id, None)


def may(session: Session, player_id: str) -> bool:
    return session.session_id in _kept and _kept[session.session_id][0] == player_id


def take(session: Session, player_id: str, message: dict) -> None:
    """Puts the story back where it was before the last move, and says so."""
    name = session.characters[player_id].name if player_id in session.characters else player_id
    asked = f"[ooc question: {name}: {unwrap(str(message['text']))[0].strip()}]"
    if not may(session, player_id):
        session.log += [asked, "[ooc: That can't be taken back. Only your very last move can, and not once dice were rolled, in a fight, or after somebody else moved. Say what you do now: an apology works on most people.]"]
        return
    answers = _answers(session, player_id)
    _, old, said = _kept.pop(session.session_id)
    for f in fields(Session):
        if f.name not in _STAY:
            setattr(session, f.name, getattr(old, f.name))
    session.log += [asked, f"[ooc: Taken back: “{said}” It never happened. What do you do instead?]"]
    session.taken_back += answers + 1 - _answers(session, player_id)  # the page waits for this number to change


def _answers(session: Session, player_id: str) -> int:
    return sum(line.startswith((f"{player_id}: ", "[ooc: ")) for line in session.log)
