import base64
import re
import time

import httpx
from pathlib import Path

from engine.character import CharacterSheet, is_tsukumogami
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import felt, makeover, moments, shot
from narrator.cast import _player_turns
from narrator.client import NarratorClient
from narrator.face import UNHIDDEN, base, describe, sketch_prompt, sketch_wear, stranger_prompt, strangers
from narrator.image_backend import ImageBackend
from narrator.image_prompt import QUALITY, resolve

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
    except Exception:
        session.sketching.pop(player_id, None)
        if show:
            await show()  # or the page says "1 of 3" for ever (live, 2026-12-30)
        raise
    finally:
        session.sketching.pop(player_id, None)


FIRST_STRENGTH = 0.82  # over a blurred base: less stays blurred, more loses its colours (tests 2026-12-30)


async def _draw(session, store, narrator_client, image_backend, player_id, character, reference_photos, tts_backend, say, stop) -> None:
    description = _build_portrait_prompt(character)
    negative = face = None
    if getattr(image_backend, "wants_tags", False):
        if reference_photos:
            await say("Looking at your photo: hair, eyes, glasses")
            photo = base64.b64decode(reference_photos[0].partition(",")[2])
            face = await describe(narrator_client, photo, character.presentation)
        faces = [face] * TAKES if face else strangers(character.presentation, TAKES)
        description, negative, _source = await resolve(narrator_client, "portrait", description, character, faces[0])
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
        elif hasattr(image_backend, "sketch"):
            await say(f"Drawing {n + 1} of {TAKES}: imagining a face")
            description, negative, _source = await resolve(narrator_client, "portrait", "", character, faces[n])
            drawn = await image_backend.generate_portrait(description, negative=negative + UNHIDDEN, sketch=base(faces[n]), strength=FIRST_STRENGTH)
            extra = {"sketch": drawn}
            await say(f"Drawing {n + 1} of {TAKES}: adding detail")
            try:
                extra = {"sketch": await image_backend.sketch(drawn, stranger_prompt(faces[n], character.role, is_tsukumogami(character)))}
            except Exception as e:  # noqa: BLE001 - a plainer portrait beats none
                session.log.append(f"[portrait note: no detail, {type(e).__name__}: {str(e)[:120]}]")
        await say(f"Drawing {n + 1} of {TAKES}: painting")
        last = n == TAKES - 1
        keep = not last and "sketch" not in extra  # the next sketch needs the room
        image = await image_backend.generate_portrait(description, negative=negative, keep=keep, **extra)
        # Only the first one becomes them. The next took over from it while Lune was already in the story: another person (live, 2027-01-02).
        _keep(store, session, player_id, character, image, face=character.portrait_path or "" if n else "")
        if not last and stop():
            await image_backend.make_room()
            break


def _keep(store: JSONFileSessionStore, session: Session, player_id: str, character: CharacterSheet, image: bytes, face: str = "") -> str:
    """Beside the earlier drawings: "Draw it again" threw the last one away (owner, 2026-12-29)."""
    path = f"portraits/{session.session_id}/{player_id}-{time.time_ns()}.png"
    (store.directory / path).parent.mkdir(parents=True, exist_ok=True)
    (store.directory / path).write_bytes(image)
    if character.portrait_path and character.portrait_path not in character.portraits:  # drawn before drawings were kept
        character.portraits.append(character.portrait_path)
    before = character.portrait_path
    character.portraits.append(path)
    if not face:  # a new face, as drawn
        makeover.put_on(character, path)
        character.style.pop("new", None)
    while len(character.portraits) > MAX_KEPT:
        old = next(p for p in character.portraits if p not in (before, path, face))
        character.portraits.remove(old)
        character.looks.pop(old, None)
        (store.directory / old).unlink(missing_ok=True)
    return path


_OUTFIT_MAX = 120
VIEWS = (("side", "right side view"), ("back", "back view"))  # the edit model's own words for a turned camera


async def handle_figure(session: Session, store: JSONFileSessionStore, narrator_client, image_backend, player_id: str, message: dict,
                        tts_backend=None, show=None, stop=lambda: False) -> None:
    """The whole character: front, side and back, in clothes the player describes (owner 2026-12-30: "spend more time fleshing
    their character ... push for the essential templates to be made"). Pictures in the story then dress them like this."""
    character = session.characters.get(player_id)
    if character is None or not character.portrait_path:
        raise ValueError("Make your portrait first, so the drawing has your face.")
    if not hasattr(image_backend, "edit"):
        raise ValueError("This game can't draw a full figure.")
    outfit = " ".join(re.sub(r"[^\w ,'-]", " ", str(message.get("outfit") or "")).split())[:_OUTFIT_MAX]
    if outfit and not shot.fit(outfit):
        raise ValueError("Those clothes can't be drawn. Describe something they would wear out on the street.")
    outfit = outfit or character.style.get("wear") or f"{sketch_wear(character.role)}, dark trousers and boots"

    async def say(text: str) -> None:
        session.sketching[player_id] = text
        if show:
            await show()

    try:
        await say("Your whole character, 1 of 3: from the front")
        portrait = (store.directory / character.portrait_path).read_bytes()
        person = await moments.look(narrator_client, character, portrait)
        for backend in (narrator_client, tts_backend):
            try:
                await backend.unload()
            except (AttributeError, ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
                pass
        drawn = await image_backend.edit([portrait], figure_prompt(outfit), FIGURE_SIZE)
        front = await image_backend.finish_figure(drawn, figure_tags(person, outfit))
        figure = {"of": character.portrait_path, "outfit": outfit, "front": _save(store, session, player_id, "front", front)}
        character.figure = dict(figure)
        for n, (name, view) in enumerate(VIEWS, 2):
            if stop():
                break  # somebody is waiting for the story
            await say(f"Your whole character, {n} of 3: from the {name}")
            turned = await image_backend.edit([front], f"<sks> {view} eye-level shot. Same character, same clothes, hair and colours, plain dark teal background.", None, 0.9)
            figure[name] = _save(store, session, player_id, name, turned)
            character.figure = dict(figure)
    except Exception:
        session.sketching.pop(player_id, None)
        if show:
            await show()  # or the page says "1 of 3" for ever (live, 2026-12-30)
        raise
    finally:
        session.sketching.pop(player_id, None)


async def handle_restyle(session: Session, store: JSONFileSessionStore, narrator_client, image_backend, tts_backend, player_id: str, show=None) -> None:
    """The portrait again with the new hair or clothes and the same face (narrator/makeover.py). The old one stays with their looks.
    Stopped half way, it goes on from the last finished drawing."""
    c = session.characters[player_id]
    hair, wear = c.style.get("hair", ""), c.style.get("wear", "")
    for backend in (narrator_client, tts_backend):
        try:
            await backend.unload()
        except (AttributeError, ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
            pass
    face = makeover.face_of(c)
    first = c.figure if c.figure.get("of") == face else c.looks.get(face, {}).get("figure") or {}
    path = makeover.had(c, hair, wear)
    fresh = path is None
    if fresh:
        drawn = await image_backend.edit([(store.directory / face).read_bytes()], makeover.edit_prompt(c.style))
        path = _keep(store, session, player_id, c, drawn, face)
        c.looks[path] = {"of": face, "hair": hair, "wear": wear}
    makeover.put_on(c, path)
    if fresh and not c.style.get("page"):
        picture = f"images/{session.session_id}/moment-{int(time.time())}.jpg"
        (store.directory / picture).parent.mkdir(parents=True, exist_ok=True)
        (store.directory / picture).write_bytes(moments.small(drawn))
        session.moments.append({"path": picture, "player": player_id, "place": session.location or "Kuroshio", "night": session.night, "turn": _player_turns(session), "with": ""})
        session.log.append(f"[moment: {picture}]")
        felt.say(session, f"{'Your' if len(session.characters) == 1 else c.name + chr(39) + 's'} new look. Want the old one back? Tap Hair or Clothes on the character page.")
    if first and not c.figure:  # they finished their character: the whole figure changes with it
        if show:
            await show()
        front = await image_backend.edit([(store.directory / first["front"]).read_bytes()], makeover.edit_prompt(c.style, whole=True))
        c.figure = {"of": path, "outfit": wear or first["outfit"], "front": _save(store, session, player_id, "front", front)}
    c.style["draw"] = False


FIGURE_SIZE = (832, 1216)


def figure_prompt(outfit: str) -> str:
    return ("Full body character design of the person in image 1, standing straight, arms at their sides, front view, the whole figure from the top of "
            "the head to the boots, natural adult proportions, on a plain dark teal background. Exactly the same face, hair, skin colour and drawing style as in "
            f"image 1. They wear: {outfit}. Soft cel shading, thin lines, dim light. No text anywhere, no tattoos.")


def figure_tags(person: list[str], outfit: str) -> str:
    return ", ".join([QUALITY, *[t for t in person if not t.startswith("(") or "skin" in t or "tan" in t or "hair" in t], "full body, standing, front view, looking ahead", outfit,
                      "anime screenshot, anime coloring, soft cel shading, (thin lineart:1.2), soft edges, dim lighting, muted colors, simple background, teal background"])


def _save(store: JSONFileSessionStore, session: Session, player_id: str, name: str, png: bytes) -> str:
    path = f"portraits/{session.session_id}/{player_id}-{name}-{time.time_ns()}.png"
    (store.directory / path).parent.mkdir(parents=True, exist_ok=True)
    (store.directory / path).write_bytes(png)
    return path
