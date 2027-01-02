"""Sending a text and delivering replies on the contact's schedule. The words of a text never reach session.log."""

import re

from engine import phone
from narrator import calls, clock, first_job, promises
from narrator.phone_reply import write_reply
from narrator.world import kuroshio

MAX_TEXT = 500


async def _fill(session, client, player_id, msg, contact_name) -> None:
    p = phone.phone_of(session, player_id)
    contact = p["contacts"][contact_name]
    if contact["role"] == "creditor" and session.characters[player_id].installments_owed <= 0:
        contact = {**contact, "role": "debt collector they owe nothing"}  # "creditor" alone made her collect anyway
    msg["text"] = await write_reply(client, contact, phone.tone(contact, p["turn"]), p["threads"][contact_name],
                                    session.characters[player_id].name,
                                    " ".join(filter(None, (_about(contact_name) or calls.about(contact, session.characters[player_id].name), first_job.for_jun(session) if contact_name == "Jun Arakawa" else "",
                                                          _owed(session.characters[player_id]) if "creditor" in contact["role"] or "collector" in contact["role"] else ""))))


def _about(name: str) -> str:
    """Who is writing, without what they hide: "who is this?" is a fair question to Saeko."""
    card = next((n.card for n in kuroshio().npcs if n.name == name), "")
    card = re.sub(r"Secret:[^.]*[.] ?| while her crew takes your arm", "", card)
    return f"You are this person: {card}" if card else ""


def _owed(character) -> str:
    """Asked who she was, she collected a debt that wasn't there (tried 2027-01-02)."""
    n = character.installments_owed
    return (f"{character.name} owes {n} installment{'s' if n > 1 else ''}; you want the next one soon, and there is no other job or package." if n > 0 else
            f"{character.name} is not on your list and owes nothing, so there is nothing to pay, collect or deliver. Asked who you are, you say your name, that you collect "
            f"for the Kuze-gumi, and that you hope they never need your number.")


def _at_once(session, contact: dict) -> bool:
    """Written in the design (2026-11-06), never built: Saeko answers debtors instantly, a fixer whose job you have too. They are
    everybody's first two contacts, and "is this job dangerous?" got no answer (live, 2027-01-02)."""
    return contact["role"] in ("family", "partner") or contact["role"] == "creditor" and contact["pace"] < 0 or contact["name"] == "Jun Arakawa" and any(
        g in session.active_objectives for g in (promises.FIRST_JOB, promises.SECOND_STEP))


async def deliver_due(session, client, player_id) -> None:
    phone.advance(session, player_id)
    p = phone.phone_of(session, player_id)
    for name, msgs in p["threads"].items():
        for m in msgs:
            if m["text"] is None and m["deliver_at"] <= p["turn"]:
                if clock.asleep(session, name):  # the night clock: checked at delivery, so a sleep jump wakes them
                    m["deliver_at"] = p["turn"] + 1
                    continue
                await _fill(session, client, player_id, m, name)
    if phone.may_text_first(session, player_id):
        for name, c in p["contacts"].items():
            msgs = p["threads"].get(name, [])
            last = msgs[-1]["turn"] if msgs else 0
            if c["role"] in ("family", "partner") and c["trust"] >= 3 and last <= p["turn"] - 8 \
                    and not clock.asleep(session, name):
                text = await write_reply(client, c, phone.tone(c, p["turn"]), [], session.characters[player_id].name, calls.about(c, session.characters[player_id].name))
                phone.post(session, player_id, name, name, text, p["turn"])
                phone.mark_unprompted(session, player_id)
                break


_WORK = re.compile(r"\b(work|job|jobs|gig|gigs|cash|money|pay|paid|eddies|yen)\b", re.I)


async def handle_text(session, client, player_id, message) -> None:
    p = phone.phone_of(session, player_id)
    contact = p["contacts"].get(message.get("to"))
    if contact is None:
        raise ValueError("not in your contacts")
    text = (message.get("text") or "").strip()
    if not text or len(text) > MAX_TEXT:
        raise ValueError(f"text must be 1-{MAX_TEXT} characters")
    name = contact["name"]
    phone.post(session, player_id, name, "me", text, p["turn"])
    contact["knows"] = (contact["knows"] + [text])[-20:]
    if (event := f"{session.characters[player_id].name} quietly texts someone on their phone.") not in session.pending_world_events:
        session.pending_world_events.append(event)
    await deliver_due(session, client, player_id)
    if contact["role"] == "enemy" and contact["trust"] < 1:
        return
    d = phone.delay(contact)
    if contact["role"] == "fixer" and _WORK.search(text):
        d = min(d, 1)  # a fixer asked for work answers next turn (playthrough 2026-11-07: Jun took 6)
    if _at_once(session, contact):
        d = 0
    if d == 0 and clock.asleep(session, name):
        d = 1  # asleep: deliver_due holds the reply until they wake
    if waiting := next((m for m in p["threads"][name] if m["text"] is None), None):  # two texts, one answer to both, after the second
        p["threads"][name].remove(waiting)
        d = min(d, max(0, waiting["deliver_at"] - p["turn"]))
    msg = phone.post(session, player_id, name, name, None, p["turn"] + d)
    if d == 0:
        await _fill(session, client, player_id, msg, name)
