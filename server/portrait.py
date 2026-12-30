import base64
import time

import httpx
from pathlib import Path

from engine.character import CharacterSheet, is_tsukumogami
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.client import NarratorClient
from narrator.face import describe, sketch_prompt
from narrator.image_backend import ImageBackend
from narrator.image_prompt import resolve

# Visual (not mechanical) descriptors for portrait prompts. ROLES/LIFEPATHS
# in ruleset/ describe game mechanics, not appearance, so this is genuinely
# new content, not a duplicate of something already in the codebase.
_ROLE_VISUALS: dict[str, str] = {
    "solo": "battle-scarred, tactical armor plating, holstered sidearm, alert combat stance",
    "netrunner": "sleek matte-black jacket, temple-jack cyberware behind the ear, faint neon glow from a wrist deck",
    "techie": "grease-stained coveralls, tool harness, magnifying optic goggles pushed up on the forehead",
    "fixer": "sharp tailored coat, understated jewelry, calm and calculating expression",
}

_LIFEPATH_VISUALS: dict[str, str] = {
    "corpo": "crisp corporate-cut clothing softened by street wear, faint megacorp branding",
    "streetkid": "layered street fashion, hand-me-down cyberware, scuffed boots",
    "nomad": "weathered leather and denim, dust-scoured gear, a clan patch",
    "tsukumogami": "a too-still synthetic shell with seams at the joints, a faint machine glow behind the eyes",
}


TAKES, MAX_KEPT = 3, 9
_MAX_REFERENCE_PHOTOS = 2
_MAX_REFERENCE_PHOTO_BYTES = 4 * 1024 * 1024
_ALLOWED_REFERENCE_PHOTO_TYPES = ("image/png", "image/jpeg", "image/webp")


def _validate_reference_photos(raw: object) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"reference_photos must be a list, got {type(raw).__name__}")
    if len(raw) > _MAX_REFERENCE_PHOTOS:
        raise ValueError(f"reference_photos: at most {_MAX_REFERENCE_PHOTOS} photos allowed, got {len(raw)}")
    for photo in raw:
        if not isinstance(photo, str):
            raise ValueError(f"reference_photos: each entry must be a string, got {type(photo).__name__}")
        header, sep, encoded = photo.partition(",")
        if not sep or not header.startswith("data:") or ";base64" not in header:
            raise ValueError("reference_photos: each entry must be a base64 data URL (data:image/...;base64,...)")
        media_type = header[len("data:"):header.index(";")]
        if media_type not in _ALLOWED_REFERENCE_PHOTO_TYPES:
            raise ValueError(f"reference_photos: unsupported image type {media_type!r}")
        # Reject on encoded length before decoding, so a huge data URL isn't
        # fully materialized in memory just to be rejected. base64 inflates
        # ~4/3, so this is a loose upper bound; the exact check on the
        # decoded bytes below still applies.
        if len(encoded) > _MAX_REFERENCE_PHOTO_BYTES * 4 // 3 + 4:
            raise ValueError(
                f"reference_photos: encoded image exceeds the {_MAX_REFERENCE_PHOTO_BYTES} byte limit"
            )
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except ValueError as e:
            raise ValueError(f"reference_photos: invalid base64 data: {e}") from e
        if not decoded:
            raise ValueError("reference_photos: image data is empty")
        if len(decoded) > _MAX_REFERENCE_PHOTO_BYTES:
            raise ValueError(
                f"reference_photos: image is {len(decoded)} bytes, exceeds {_MAX_REFERENCE_PHOTO_BYTES} byte limit"
            )
    return raw


def _build_portrait_prompt(character: CharacterSheet) -> str:
    role_visual = _ROLE_VISUALS.get(character.role.lower())
    lifepath_visual = _LIFEPATH_VISUALS.get(character.lifepath.lower())
    visual_tags = ", ".join(tag for tag in (lifepath_visual, role_visual) if tag)

    base = f"{character.name}, a {character.lifepath} {character.role}"
    style = "moody neon lighting, rain-slicked cyberpunk city backdrop"
    if visual_tags:
        return f"{base} — {visual_tags}, {style}"
    return f"{base} — {style}"


async def handle_approve_character(
    session: Session,
    store: JSONFileSessionStore,
    narrator_client: NarratorClient,
    image_backend: ImageBackend,
    player_id: str,
    message: dict,
    tts_backend=None,
    show=None,
    stop=lambda: False,
) -> None:
    """Draws up to TAKES portraits, each on the player's screen as soon as it is done. `show` sends the game out; `stop` says
    somebody is waiting for the story, so the rest are skipped."""
    if player_id not in session.characters:
        raise ValueError(f"no joined character for player_id {player_id!r}")
    character = session.characters[player_id]
    reference_photos = _validate_reference_photos(message.get("reference_photos"))

    async def say(text: str) -> None:
        session.sketching[player_id] = text
        if show:
            await show()

    try:
        await _draw(session, store, narrator_client, image_backend, player_id, character, reference_photos, tts_backend, say, stop)
    finally:
        session.sketching.pop(player_id, None)


async def _draw(session, store, narrator_client, image_backend, player_id, character, reference_photos, tts_backend, say, stop) -> None:
    description = _build_portrait_prompt(character)
    negative = face = None
    if getattr(image_backend, "wants_tags", False):
        if reference_photos:
            await say("Looking at your photo: hair, eyes, glasses")
            photo = base64.b64decode(reference_photos[0].partition(",")[2])
            face = await describe(narrator_client, photo, character.presentation)
        description, negative, _source = await resolve(narrator_client, "portrait", description, character, face)
        session.log.append(f"[portrait prompt{' from a photo' if face else ''}: {description}]")
    # Best-effort VRAM headroom (NoobAI peaks near 8 GB): same as narration's image block.
    try:
        await narrator_client.unload()
    except (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
        pass
    if tts_backend is not None:
        try:
            await tts_backend.unload()
        except (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
            pass
    if negative is None:
        await say("Drawing")
        return _keep(store, session, player_id, character, await image_backend.generate_portrait(description, reference_photos=reference_photos))
    extra = {"reference_photos": reference_photos}
    for n in range(TAKES):
        if reference_photos and hasattr(image_backend, "sketch"):
            # A new sketch each time: three paintings of one sketch are the same face three times, right or wrong.
            await say(f"Drawing {n + 1} of {TAKES}: sketching your face, keeping it yours")
            try:
                extra = {"sketch": await image_backend.sketch(photo, sketch_prompt(character.role, is_tsukumogami(character), face))}
            except Exception as e:  # noqa: BLE001 - a weaker likeness beats no portrait
                session.log.append(f"[portrait note: no sketch, {type(e).__name__}: {str(e)[:120]}]")
        await say(f"Drawing {n + 1} of {TAKES}: painting")
        last = n == TAKES - 1
        keep = not last and "sketch" not in extra  # the next sketch needs the room
        _keep(store, session, player_id, character, await image_backend.generate_portrait(description, negative=negative, keep=keep, **extra))
        if not last and stop():
            await image_backend.make_room()
            break


def _keep(store: JSONFileSessionStore, session: Session, player_id: str, character: CharacterSheet, image: bytes) -> None:
    """Beside the earlier drawings: "Draw it again" threw the last one away (owner, 2026-12-29)."""
    path = f"portraits/{session.session_id}/{player_id}-{time.time_ns()}.png"
    (store.directory / path).parent.mkdir(parents=True, exist_ok=True)
    (store.directory / path).write_bytes(image)
    if character.portrait_path and character.portrait_path not in character.portraits:  # drawn before drawings were kept
        character.portraits.append(character.portrait_path)
    before, character.portrait_path = character.portrait_path, path
    character.portraits.append(path)
    while len(character.portraits) > MAX_KEPT:
        old = next(p for p in character.portraits if p not in (before, path))
        character.portraits.remove(old)
        (store.directory / old).unlink(missing_ok=True)
