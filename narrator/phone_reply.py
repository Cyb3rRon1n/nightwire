"""Phone replies: one structured judge call writes an NPC's text message."""
import re

_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string", "maxLength": 240}},
           "required": ["reply"], "additionalProperties": False}
_FALLBACK = {"creditor": "Payment's due.", "fixer": "Busy. Later.", "family": "I'm here. Come over when you can, I'll put the soup on.", "partner": "I'm here. Come home when you can."}


async def write_reply(client, contact: dict, tone: str, thread: list[dict], character_name: str,
                      facts: str = "") -> str:
    name = contact["name"]
    system = (f"You write one text message from {name} to {character_name} in a cyberpunk RPG. "
              f"Role: {contact['role']}. Tone: {tone}. Under 2 sentences, no emoji spam, "
              f"never act for {character_name}. You know only: {contact['knows'][-6:]}."
              + (f" True right now, never contradict it: {facts}" if facts else ""))
    lines = [f"{character_name if m['sender'] == 'me' else m['sender']}: {m['text']}"
             for m in thread if m.get("text")][-6:]
    if lines:
        lines.append(f"(Write what {name} texts back. It answers the last text directly and in plain words.)")
    user = "\n".join(lines) or f"Write the first text of a new conversation with {character_name}."
    last = next((m["text"] for m in reversed(thread) if m["sender"] == "me" and m.get("text")), "") if lines else ""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    reply = ""
    try:
        for _ in range(2):  # "I think I'm in trouble" came back word for word, twice out of two (tried 2027-01-02)
            reply = _own_words(name, last, (await client.judge(messages, _SCHEMA))["reply"])
            if reply or not last or contact["role"] in ("family", "partner"):  # their written line beats a second try about socks
                break
            messages[1] = {"role": "user", "content": f"{character_name} wrote to {name} that: {last} What does {name} answer? Start with \"{character_name},\"."}
    except Exception:  # a failed reply must never break the game
        reply = ""
    return reply or _FALLBACK.get(contact["role"], "Can't talk now.")


def _own_words(name: str, last: str, reply: str) -> str:
    """Without "Saeko Kirigaya: " in front, and without what the other one just wrote."""
    reply = reply.strip()
    for prefix in (name, name.split()[0]):
        if m := re.match(rf"{re.escape(prefix)}\s*:\s*", reply, re.I):
            reply = reply[m.end():].strip()
            break
    bare = last.strip(" .!?")
    if len(bare) > 8 and reply.lower().startswith(bare.lower()):
        reply = reply[len(bare):].lstrip(" .!?,")
        return reply[:1].upper() + reply[1:]
    return "" if last and reply.lower().strip(" .!?") in last.lower() else reply
