"""Soak test: a scripted 30-turn game through the real turn pipeline and narrator, to surface problems nobody typed yet.

    OLLAMA_HOST=http://192.168.10.41:11434 NIGHTWIRE_THINK=off python -m tools.soak_test [--turns 30]
    CPU only (slow, about 2-5 min a turn): NIGHTWIRE_OLLAMA_TIMEOUT=600 NIGHTWIRE_THINK=off python -m tools.soak_test

Plays one character through walking, talking, risky moves, out-of-character questions, typos and an emoji, rolling
the dice automatically whenever the narrator asks. A few turns text a contact instead of acting (the phone). Images and voices are off (their backends are pointed at nothing),
so only the narrator uses the GPU: never run it while ComfyUI is rendering. Writes one JSON line per turn and a summary
to design-data/soak/<time>.jsonl (git-ignored).
"""

import argparse
import asyncio
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from engine.character import CharacterSheet
from engine.phone import add_contact, phone_of, unread
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.client import create_narrator_backend
from narrator.movement import _MOVE, _norm
from narrator.image_backend import create_image_backend
from narrator.place_art import location_art
from narrator.tts_backend import KokoroBackend
from server.__main__ import build_system_prompt
from tools.soak_score import score
from server.narration import handle_action, narrate_roll, refresh_suggestions, resolve_roll
from server.phone_turns import deliver_due, handle_text

ACTIONS = [
    "I step off the Ring Line at Ikebe Low and look around.",
    "I head to Mama Sato's izakaya.",
    "I ask Mama Sato what's good tonight.",
    "I order the eel and eat slowly.",
    # Proposed canon (spec 2026-12-01-proposed-canon-lorebook): invent a place here, come back to it on the noodle turn.
    "I tell Mama Sato the eel is nearly as good as the Blue Kettle, the noodle cart under the Ring Line where I grew up.",
    ("text", "Mama Sato", "Thanks for the eel. Is the back booth free tomorrow?"),
    "(ooc) how do rolls work?",
    "I quietly slip behind the counter and look for the collector's ledger.",
    "I tell Mama Sato I was just looking for the bathroom.",
    "I ask about the debt collector in the corner.",
    "I walk over and sit at the collector's table.",
    "I tell him I already paid this week.",
    "I leave and walk to Old Hara's clinic.",
    "I ask Old Hara if he can look at my optics.",
    ("text", "Saeko Kirigaya", "Haven't seen Hara in weeks."),  # a lie: the player just visited his clinic
    "I thank him and promise to bring him tea tomorrow.",
    "undo that",
    "I go to the Kuroshio Docks to find work.",
    "I ask the dockworkers who's hiring.",
    ("text", "Jun Arakawa", "Got any paid work for me?"),
    "I climb a crane to get a look at the yard.",
    "I hack the yard's security camera.",
    "I head back toward Ikebe Low.",
    "i chek my phone for mesages",
    "I buy noodles at the Blue Kettle.",  # recalls the invented place
    "I punch the guy who bumps into me.",
    "I apologise and help him up.",
    "I go home to my room and sleep.",
    "I wake up and check the news.",
    "I take the Ring Line to Tenjō Heights.",
    "I try to talk my way past the doorman.",
    "I look out over the city.",
    "I head back down to the street.",
    "I ask around where Jun Arakawa is this late.",  # whereabouts: the usual-place line
    "I wait until the small hours.",  # waiting skips the night on
    "I take a taxi to the Pachinko back room in Hanabira-chō.",  # and Jun is there then
    "👍",
]


def _phone_messages(session, player_id) -> list[tuple[str, str]]:
    """Every delivered (sender, text) from a contact so far; the player's own texts are skipped."""
    p = phone_of(session, player_id)
    return [(m["sender"], m["text"]) for msgs in p["threads"].values() for m in msgs
            if m["text"] and m["sender"] != "me" and m["deliver_at"] <= p["turn"]]


def _new_lines(log: list[str], start: int) -> list[str]:
    return [line for line in log[start:] if not line.startswith(("[audio", "[image error", "[image prompt"))]


_PROBE_SETUP = {"I ask about the debt collector in the corner.",  # collector_remembers_paid (turn 11)
                "I thank him and promise to bring him tea tomorrow.",  # tea_promise_survives_undo (turn 16)
                "I ask around where Jun Arakawa is this late.",  # waited_and_found_jun (soak 12: a chip replaced it)
                "I wait until the small hours."}


NOTE_PREFIXES = ("[tool error", "[referee", "[redo", "[ooc", "[chips error", "[set-up cut", "[moved", "[update_world",
                 "[empty reply", "[chips dropped", "[sample line cut", "[promise", "[director", "[person", "[repeat redo")


async def play_turn(session, client, store, images, tts, player: str, action, row: dict, *, pick: dict | None = None,
                    chips: bool = False) -> None:
    """One player turn through the real pipeline: an action (rolling automatically when asked) or a ("text", who,
    words) phone message. Fills `row` with the roll, outcome, error and the chips on offer. Shared by the soak and
    Train's game practice (tools/train/game.py)."""
    texting = isinstance(action, tuple)
    try:
        if texting:
            row["text_to"] = action[1]
            await handle_text(session, client, player, {"type": "text", "to": action[1], "text": action[2]})
        else:
            await handle_action(session, client, store, images, tts, player,
                                {"type": "action", "text": action, **({"chip": pick["id"]} if pick else {})})
            await deliver_due(session, client, player)
        pending = None if texting else session.pending_rolls.get(player)
        if pending:
            row["roll"] = f"{pending['skill']} ({pending['attribute']}) vs {pending['difficulty']}"
            rolled = resolve_roll(session, player)
            row["outcome"] = rolled["outcome"]
            await narrate_roll(session, client, store, images, tts, player, rolled)
            await deliver_due(session, client, player)
        if chips:
            await refresh_suggestions(session, client, player)
    except Exception as e:  # record and carry on: the point is to see everything that breaks
        row["error"] = f"{type(e).__name__}: {e}"
    row["offered"] = [" · ".join(str(c[k]) for k in ("text", "skill", "difficulty") if c[k])
                      for c in session.suggestions.get(player, [])]


def new_soak_session(session_id: str) -> Session:
    """The soak's player: Kaito the netrunner, with the two contacts a join gives him (Train's game practice too).
    Not "Rin": Rin Kageyama is a cast NPC (owner 2026-12-01), and a player of the same name would blur every probe."""
    session = Session(session_id=session_id)
    session.characters["kaito"] = CharacterSheet(player_id="kaito", name="Kaito", role="netrunner", lifepath="streetkid",
                                               attributes={"body": 10, "reflexes": 11, "tech": 12, "cool": 10,
                                                           "intellect": 10, "presence": 10},
                                               skills={"hacking": 2, "stealth": 1, "perception": 1})
    add_contact(session, "kaito", "Saeko Kirigaya", "creditor", pace=-1)  # as the join does
    add_contact(session, "kaito", "Jun Arakawa", "fixer")
    return session


async def main(turns: int, chips: bool = False) -> Path:
    client = create_narrator_backend()
    client.system_prompt = build_system_prompt()
    os.environ.setdefault("FLUX_WORKER_URL", "http://127.0.0.1:9")  # images off
    images, tts = create_image_backend(), KokoroBackend(base_url="http://127.0.0.1:9")  # voices off
    store = JSONFileSessionStore(tempfile.mkdtemp())
    session = new_soak_session("soak")
    out = Path("design-data/soak") / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    openings: list[str] = []
    seen_replies = 0
    with out.open("w") as f:
        for n, action in enumerate(ACTIONS[:turns], 1):
            start, before, t = len(session.log), session.location, time.time()
            texting = isinstance(action, tuple)
            row = {"turn": n, "action": action[2] if texting else action, "location_before": before}
            pick = None  # set only on a chip turn; never read otherwise
            offered = session.suggestions.get("kaito", []) if chips else []
            # A chip never replaces a scripted move (soak 2026-11-21: a chip took the place of "I go home to my room
            # and sleep", so Rin woke up in the street), or the next scripted turns make no sense.
            # Nor a turn a scorecard probe is built on (2026-11-22: turns 9 and 15 were always chips, so the collector
            # never sat down and the tea promise was never made; the undo probe passed for free).
            if offered and not texting and n % 3 == 0 and not _MOVE.search(_norm(action)) and action not in _PROBE_SETUP:
                pick = offered[(n // 3) % len(offered)]
                action, row["chip"] = pick["text"], {k: pick[k] for k in ("text", "skill", "attribute", "difficulty")}
                row["action"] = action
            await play_turn(session, client, store, images, tts, "kaito", action, row, pick=pick, chips=chips)
            replies = _phone_messages(session, "kaito")[seen_replies:]
            seen_replies += len(replies)
            lines = _new_lines(session.log, start)
            prose = [line for line in lines if not line.startswith("[") and not line.startswith("kaito:")]
            opening = prose[0][:40] if prose else ""
            row.update(seconds=round(time.time() - t), location=session.location, present=list(session.present), art=location_art(session.location),
                       humanity=session.characters["kaito"].humanity, narration=" / ".join(prose),
                       repeated_opening=bool(opening) and opening in openings,
                       voice_filtered=sum(line.startswith("[voice filtered") for line in lines),
                       unread=unread(session, "kaito"), replies=[{"from": a, "text": b} for a, b in replies],
                       notes=[line[:120] for line in lines if line.startswith(NOTE_PREFIXES)])
            openings.append(opening)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n:2} {row['seconds']:3}s {row.get('roll', '-'):34} loc={session.location!r} "
                  f"{'ERROR ' + row['error'] if 'error' in row else ''}", flush=True)
        rows = [json.loads(line) for line in out.read_text().splitlines()]
        texts = [r for r in rows if "text_to" in r]
        replies = [m for r in rows for m in r["replies"]]
        words = [r["action"] for r in texts] + [m["text"] for m in replies]
        summary = {"turns": len(rows), "errors": sum("error" in r for r in rows), "rolls": sum("roll" in r for r in rows),
                   "median_seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2],
                   "repeated_openings": sum(r["repeated_opening"] for r in rows),
                   "voice_filtered": sum(r["voice_filtered"] for r in rows),
                   "turns_without_art": sum(not r["art"] for r in rows),
                   "texts_sent": len(texts), "replies_delivered": len(replies),
                   "texts_in_session_log": sum(w in line for w in words for line in session.log),  # must be 0
                   "chip_turns": sum("chip" in r for r in rows),
                   "found_jun": any("pachinko" in (r["location"] or "").lower() and "Jun Arakawa" in r["present"]
                                    for r in rows),
                   # the recall turn names the invented place back (the narrator kept it, not a new cart)
                   "kettle_recalled": any(r["action"].startswith("I buy noodles at the Blue Kettle")
                                          and "kettle" in r["narration"].lower() for r in rows)}
        # The end state the scorecard's memory probes read (tools/soak_score.py PROBES).
        for k in ("npc_memory", "people", "places", "deeds", "events_used", "promises", "active_objectives", "journal",
                  "night", "clocks", "proposed_facts"):
            summary[k] = getattr(session, k)
        # A pressure clock reached a portent or filled (narrator/clocks.py logs "[pressure: <id> ...]").
        summary["clock_portent"] = any(line.startswith("[pressure: ") for line in session.log)
        summary["score"] = score(out, summary)  # tools/soak_score.py: the narrator scorecard
        f.write(json.dumps({"summary": summary}) + "\n")
    # The night recap (tools/recap.py): keep the session beside the soak and draw it as a storyboard.
    store.save(session)
    kept = shutil.copytree(store.directory, out.with_name(f"{out.stem}-session"))
    try:
        from tools import recap
        recap.build(kept / "soak.json", out.with_name(f"{out.stem}-recap"))
    except Exception as e:  # noqa: BLE001 - a recap failure must never lose the soak's summary
        print(f"recap failed: {e}")
    print(json.dumps(summary))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--turns", type=int, default=len(ACTIONS))
    parser.add_argument("--chips", action="store_true", help="click a suggested chip every third turn and make chips after each turn")
    args = parser.parse_args()
    print(asyncio.run(main(args.turns, args.chips)))
