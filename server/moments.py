"""Takes a picture of the player in the story (narrator/moments.py) and puts it in the log and the gallery."""

import time

import httpx

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import cinema, moments, shot, together
from narrator.cast import _player_turns
from narrator.image_prompt import QUALITY
from server.views import CHARACTER_ART

_ERRORS = (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError)


def check(session: Session, image_backend, player_id: str) -> None:
    """Refusals written for the player."""
    character = session.characters.get(player_id)
    if character is None:
        raise ValueError("Join the game first.")
    if not character.portrait_path:
        raise ValueError("Make your portrait first (on your character sheet), so the picture shows you.")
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
    if hasattr(image_backend, "compose"):
        try:
            png, other, told = await _as_told(session, store, narrator_client, image_backend, tts_backend, character, player_id, action, story, scene)
            return _keep(live, session, store, player_id, png, other, scene, told)
        except _ERRORS as e:  # the older way still makes a picture
            live.log.append(f"[picture note: not from the story, {type(e).__name__}: {str(e)[:120]}]")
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
    _keep(live, session, store, player_id, png, other.name if other else "", scene, f"{pose}: {prompt}")


async def _as_told(session: Session, store: JSONFileSessionStore, narrator_client, image_backend, tts_backend, character, player_id: str, action: str,
                   story: str, scene: cinema.Scene | None) -> tuple[bytes, str, str]:
    """(picture, who is with the player, what was asked for), from what the story says and everybody's own portrait (narrator/shot.py)."""
    words, art = moments.place(session.location)
    if art is None:
        raise ValueError("no picture of this place")
    portrait = (store.directory / character.portrait_path).read_bytes()
    person = await moments.look(narrator_client, character, portrait)
    if character.figure.get("of") == character.portrait_path:  # they finished their character: these are their clothes
        portrait = moments.sheet(portrait, (store.directory / character.figure["front"]).read_bytes())
        person = [t for t in person if not together._COAT.search(t) and "shirt" not in t] + [character.figure["outfit"]]
    other, seen, stranger, tags = together.beside(session, action, story, scene.who if scene else ""), None, "", []
    if other is not None and other.slug:
        seen = (CHARACTER_ART / other.slug / "neutral.jpg").read_bytes()
        tags = [{"feminine": "1girl", "masculine": "1boy"}.get(other.presentation, "1other"), *together.on_the_street(other)]
    elif other is not None:
        stranger, tags = other.who, ["1other"]
    elif friend := together.friend(session, player_id):
        other, seen = friend, (store.directory / friend.portrait_path).read_bytes()
        tags = await moments.look(narrator_client, friend, seen)
    told = await shot.describe(narrator_client, character.name, other.name if other else None, action, story)
    asked = shot.prompt(told, scene.light if scene else "", words, person, stranger or tags, seen is not None)
    for backend in (narrator_client, tts_backend):  # room on the card, as for every picture
        try:
            await backend.unload()
        except _ERRORS:
            pass
    png = await image_backend.compose([art, portrait, *([seen] if seen else [])], asked,
                                      ", ".join([QUALITY, *shot.finish(person, tags, told, moments.STYLE, words)]),
                                      moments.negative(words).replace("multiple people, 2girls, 2boys, ", "") if other else moments.negative(words))
    there = other is not None and await together.both_there(narrator_client, png)
    return png, other.name if there else "", asked


def _keep(live: Session, session: Session, store: JSONFileSessionStore, player_id: str, png: bytes, other: str, scene: cinema.Scene | None, asked: str) -> None:
    path = f"images/{session.session_id}/moment-{int(time.time())}.jpg"
    out = store.directory / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(moments.small(png))
    live.moments.append({"path": path, "player": player_id, "place": session.location or "Kuroshio", "night": session.night,
                            "turn": _player_turns(session), "with": other,
                            **({"title": scene.title, "line": scene.line} if scene else {})})
    live.log.append(f"[moment prompt: {asked}]")
    live.log.append(f"[moment: {path}]")
