from types import SimpleNamespace

from tools import soak_test as soak


def _session():
    return SimpleNamespace(pending_rolls={}, suggestions={"rin": [{"text": "Run", "skill": "athletics", "difficulty": 9}]})


async def test_an_action_that_asks_for_a_roll_is_rolled_and_narrated(monkeypatch):
    calls = []
    async def action(session, client, store, images, tts, player, msg):
        calls.append(("action", msg["text"]))
        session.pending_rolls[player] = {"skill": "stealth", "attribute": "reflexes", "difficulty": 12}
    async def due(*a):
        calls.append(("due",))
    async def narrate(*a):
        calls.append(("narrate",))
    monkeypatch.setattr(soak, "handle_action", action)
    monkeypatch.setattr(soak, "deliver_due", due)
    monkeypatch.setattr(soak, "resolve_roll", lambda s, p: {"outcome": "partial"})
    monkeypatch.setattr(soak, "narrate_roll", narrate)
    row = {}
    await soak.play_turn(_session(), None, None, None, None, "rin", "I sneak in.", row)
    assert row["roll"] == "stealth (reflexes) vs 12" and row["outcome"] == "partial"
    assert [c[0] for c in calls] == ["action", "due", "narrate", "due"] and row["offered"] == ["Run · athletics · 9"]


async def test_a_text_goes_to_the_phone_and_an_error_is_recorded_not_raised(monkeypatch):
    async def text(session, client, player, msg):
        raise RuntimeError("model timed out")
    monkeypatch.setattr(soak, "handle_text", text)
    row = {}
    await soak.play_turn(_session(), None, None, None, None, "rin", ("text", "Jun Arakawa", "Work?"), row)
    assert row["text_to"] == "Jun Arakawa" and row["error"] == "RuntimeError: model timed out"
