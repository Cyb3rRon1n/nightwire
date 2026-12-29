"""Takes a picture of the player in the story (narrator/moments.py) and puts it in the log and the gallery."""

import time

import httpx

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import cinema, moments, together
from narrator.cast import _player_turns

_ERRORS = (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError)


def check(session: Session, image_backend, player_id: str) -> None:
    """Refusals written for the player."""
    character = session.characters.get(player_id)
    if character is None:
        raise ValueError("Join the game first.")
    if not character.portrait_path:
        raise ValueError("Make your portrait first (Status, Make your portrait), so the picture shows you.")
    if not hasattr(image_backend, "generate_moment"):
        raise ValueError("This game can't take pictures.")


async def take(session: Session, store: JSONFileSessionStore, narrator_client, image_backend, tts_backend, player_id: str,
               scene: cinema.Scene | None = None, then: Session | None = None) -> None:
    """then: the game as it was at that moment, for a big moment drawn later because the story went first."""
    character = session.characters[player_id]  # today's, so the portrait is read once
    live, session = session, then or session
    pid = f"{player_id}: "
    at = next((i for i in range(len(session.log) - 1, -1, -1) if session.log[i].startswith(pid)), 0)
    action = session.log[at][len(pid):] if session.log[at:at + 1] and session.log[at].startswith(pid) else ""
    story = "\n".join(l for l in session.log[at + 1:] if not l.startswith("["))
    pose = scene.pose if scene and "counter" not in moments.place(session.location)[0] else "sitting" if scene else await moments.pose(narrator_client, action, story)
    person = await moments.look(narrator_client, character, (store.directory / character.portrait_path).read_bytes())
    words, start = moments.place(session.location)
    words = cinema.lit(words, scene)
    other = together.company(session, pose, words, action, scene.who if scene else "") if start and hasattr(image_backend, "generate_together") else None
    if other is None and start and hasattr(image_backend, "generate_together") and "counter" not in words and pose != "hurt" and (scene or pose in together.POSES):
        if friend := together.friend(session, player_id):
            try:
                tags = await moments.look(narrator_client, friend, (store.directory / friend.portrait_path).read_bytes())
                other = together.player_as_design(friend, tags)
            except _ERRORS:
                pass  # their portrait couldn't be read: the player alone is still a picture
    standing = scene and start and pose not in ("hiding", "hurt") and "counter" not in words
    if scene and start:
        start = together.tint(start, scene.colour)
    if standing and not other:
        start = together.start(start, (1216, 832), person)
    prompt = together.player_prompt(person, words) if other or standing else moments.prompt(person, pose, words)
    for backend in (narrator_client, tts_backend):  # room on the card, as for every picture
        try:
            await backend.unload()
        except _ERRORS:
            pass
    if other:
        png, alone = await image_backend.generate_together(prompt, moments.negative(words), start, person, other)
        if png is alone or not await together.both_there(narrator_client, png):
            live.log.append(f"[picture note: {other.name} was not in the picture, the player alone kept]")
            png, other = alone, None
    else:
        png = await image_backend.generate_moment(prompt, moments.negative(words), start)
    path = f"images/{session.session_id}/moment-{int(time.time())}.jpg"
    out = store.directory / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(moments.small(png))
    live.moments.append({"path": path, "player": player_id, "place": session.location or "Kuroshio", "night": session.night,
                            "turn": _player_turns(session), "with": other.name if other else "",
                            **({"title": scene.title, "line": scene.line} if scene else {})})
    live.log.append(f"[moment prompt: {pose}: {prompt}]")
    live.log.append(f"[moment: {path}]")
