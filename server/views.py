import re
from dataclasses import asdict
from pathlib import Path

from engine.chrome import usable_overclocks
from engine.phone import unread
from engine.session import Session
from engine.turns import current_turn, is_players_turn
from narrator import aims, apart, citymap, climb, clock, clocks, crimescene, episode, gossip, hands, hook, music, places, promises, recap, room
from narrator.cast import _player_turns
from narrator.place_art import location_art
from narrator.tools import roll_chance
from server import takeback

CHARACTER_ART = Path(__file__).parent.parent / "narrator" / "worlds" / "character_art"
_REDACTED_FIELDS = ("name", "role", "health", "max_health", "armor", "conditions")


def _portrait(name: str) -> str | None:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"character-art/{slug}.jpg" if (CHARACTER_ART / f"{slug}.jpg").is_file() else None


def _phone_view(session: Session, viewer_id: str) -> dict:
    phone = session.phone.get(viewer_id)  # never create one just by looking
    if phone is None:
        return {"contacts": [], "threads": {}, "typing": []}
    counts = unread(session, viewer_id)
    threads = {name: sorted((m for m in msgs if m["text"] is not None and m["deliver_at"] <= phone["turn"]),
                            key=lambda m: m["deliver_at"])  # stable: ties keep posting order
               for name, msgs in phone["threads"].items()}
    return {
        "contacts": [{"name": c["name"], "role": c["role"], "trust": int(c["trust"]),
                      "unread": counts.get(c["name"], 0), "portrait": _portrait(c["name"])}
                     for c in phone["contacts"].values()],
        "threads": {name: [{"sender": m["sender"], "text": m["text"], "turn": m["turn"]} for m in msgs]
                    for name, msgs in threads.items()},
        "typing": [name for name, msgs in phone["threads"].items() if any(m["text"] is None for m in msgs)],
    }


_SHOWN = ("[audio: ", "[image: ", "[moment: ", "[roll: ", "[roll pending: ", "[mood: ",  # the page draws these
          "[initiative: ", "[chrome installed: ", "[chrome removed: ", "[torite: ", "[selfhood: ", "[utsusemi: ", "[ooc question: ", "[ooc: ", "[phone: ", "[felt: ", "[ending: ")  # PLAYER_FACING in feed.ts


def story_lines(log: list[str]) -> list[str]:
    """What the page shows, and nothing else. The last 50 lines of the whole log were three to five turns, and the notes among them, with
    what people hide, went to the browser too (live, 2027-01-02). The start moves a hundred at a time, so a new line makes the list longer."""
    lines = [line for line in log if not line.startswith("[") or line.startswith(_SHOWN)]
    return lines[max(0, len(lines) - 300) // 100 * 100:]  # ponytail: about fifty turns; a page of its own for the whole story when somebody plays longer


def build_view(session: Session, viewer_id: str) -> dict:
    session = apart.seen_by(session, viewer_id)
    characters = {}
    for player_id, character in session.characters.items():
        if player_id == viewer_id:
            characters[player_id] = asdict(character)
        else:
            full = asdict(character)
            characters[player_id] = {field: full[field] for field in _REDACTED_FIELDS}

    return {
        "type": "state",
        "session_id": session.session_id,
        "in_combat": session.in_combat,
        "current_turn": current_turn(session),
        "is_your_turn": is_players_turn(session, viewer_id),
        "log": story_lines(session.log),
        # Grows when this player's own message is answered: suggestions and pictures broadcast too, and the page took one
        # for the answer and looked dead for 10 seconds (live, 2026-12-29).
        "answered": sum(line.startswith((f"{viewer_id}: ", "[ooc: ")) for line in session.log) + session.taken_back,
        "can_take_back": takeback.may(session, viewer_id),
        # The whole session's images: the gallery was built from the last 50 lines and lost older ones (playthrough).
        "images": [line[len("[image: "):-1] for line in session.log if line.startswith("[image: ") and line.endswith("]")],
        "moments": [{"path": m["path"], "place": m["place"], "night": m["night"], "with": m.get("with", ""), "title": m.get("title", ""), "line": m.get("line", ""), "eyes": m.get("eyes", False),
                     "who": session.characters[m["player"]].name if m["player"] in session.characters else ""} for m in session.moments],
        "music": music.track(session),
        "ambience": music.ambience(session),
        "drawing": session.drawing is not None,
        # Whose voice is a woman's or a man's, so a stranger's stand-in picture matches it.
        "speakers": {who: {"f": "female", "m": "male"}[v[1]] for who, v in session.speaker_voices.items() if re.match(r"[a-z][fm]_", v)},
        "sketching": session.sketching.get(viewer_id),
        "location": session.location,
        # Approved art for the current place, shown behind the conversation until a scene image arrives.
        "location_art": location_art(session.location),
        "around": hands.around(session, viewer_id),  # who could be shown or given something
        "scene_mood": session.scene_mood,
        "active_objectives": [g for g in promises.goals(session) if g not in aims.not_mine(session, viewer_id)],
        "promises": [{"who": p["who"], "what": p["what"], "ago": _turns_ago(session, p["turn"])} for p in session.promises],
        "can_rate": session.last_turn is not None,
        "last_rating": session.last_rating,
        "checkin": session.checkin_open,
        "people": [{"name": n, "who": p["who"], "what": p["what"], "place": p.get("place") or p.get("district"),
                    "ago": _turns_ago(session, p["turn"])} for n, p in reversed(session.people.items())],
        "episode": episode.view(session),
        "climb": climb.view(session),
        "venues": [{"owner": session.characters[p].name, "name": v["name"], "kind": v["kind"], "district": v["district"], "regulars": v["guests"]}
                   for p, v in session.venues.items() if p in session.characters],
        "room": room.things(session, viewer_id),
        "here": places.view(session),
        "pressure": clocks.view(session),
        "map": citymap.view(session),
        "crime_scene": crimescene.view(session),
        "hook": hook.tonight(session),
        "last_night": recap.last_night(session),
        "clock": {"night": session.night, "stretch": clock.stretch(session)},
        "street": gossip.street(session),
        "journal": [{**j, "ago": _turns_ago(session, j["turn"])} for j in reversed(session.journal)],
        "pending_chrome_offers": (
            {viewer_id: session.pending_chrome_offers[viewer_id]} if viewer_id in session.pending_chrome_offers else {}
        ),
        "pending_rolls": {
            pid: {**pending, "overclocks": usable_overclocks(session.characters[pid], pending["skill"])
                  if pid == viewer_id and pid in session.characters and "skill" in pending else []}
            for pid, pending in session.pending_rolls.items()
        },
        "characters": characters,
        "phone": _phone_view(session, viewer_id),
        "suggestions": _suggestions_view(session, viewer_id),
    }


def _suggestions_view(session: Session, viewer_id: str) -> list[dict]:
    character = session.characters.get(viewer_id)
    if character is None:
        return []
    return [{**{k: chip.get(k) for k in ("id", "text", "skill", "attribute", "difficulty")},
             # computed here so it always matches the current sheet
             "goal": bool(chip.get("goal")),
             "chance": roll_chance(character, chip["attribute"], chip["skill"], chip["difficulty"]) if chip.get("skill") else None}
            for chip in session.suggestions.get(viewer_id, [])]


def _turns_ago(session: Session, turn: int) -> int:
    return max(0, _player_turns(session) - turn)
