"""Takes a picture of the player in the story (narrator/moments.py) and puts it in the log and the gallery."""

import re
import time
from dataclasses import replace
from types import SimpleNamespace

import httpx

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator import cinema, film, found, kindness, missing, moments, own, pets, shot, stall, together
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
               scene: cinema.Scene | None = None, then: Session | None = None, eyes: bool = False) -> None:
    """eyes: through the player's own eyes, as every picture the game takes by itself (owner 2026-12-31: their own character
    only in the big moments and when they ask for it). then: the game as it was at that moment, for a big moment drawn later because the story went first."""
    character = session.characters[player_id]  # today's, so the portrait is read once
    live, session = session, then or session
    pid = f"{player_id}: "
    at = next((i for i in range(len(session.log) - 1, -1, -1) if session.log[i].startswith(pid)), 0)
    action = session.log[at][len(pid):] if session.log[at:at + 1] and session.log[at].startswith(pid) else ""
    story = "\n".join(l for l in session.log[at + 1:] if not l.startswith("["))
    eyes = eyes and scene is None
    us = eyes and moments.of_us(action)
    if us and character.portrait_path:
        eyes = False  # they asked to be in it (owner 2026-12-31); without a face yet, it is the other one through the lens
    if hasattr(image_backend, "compose"):
        try:
            png, other, told = await _as_told(session, store, narrator_client, image_backend, tts_backend, character, player_id, action, story, scene, eyes, us)
            return _keep(live, session, store, player_id, png, other, scene, told, eyes)
        except _ERRORS as e:  # the older way still makes a picture
            live.log.append(f"[picture note: not from the story, {type(e).__name__}: {str(e)[:120]}]")
    if not character.portrait_path:
        return  # only their own eyes could be drawn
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
    await _unload((narrator_client, tts_backend))
    if other:
        png, alone = await image_backend.generate_together(prompt, moments.negative(words), start, person, other)
        if png is alone or not await together.both_there(narrator_client, png):
            live.log.append(f"[picture note: {other.name} was not in the picture, the player alone kept]")
            png, other = alone, None
    else:
        png = await image_backend.generate_moment(prompt, moments.negative(words), start)
    _keep(live, session, store, player_id, png, other.name if other else "", scene, f"{pose}: {prompt}")


async def _as_told(session: Session, store: JSONFileSessionStore, narrator_client, image_backend, tts_backend, character, player_id: str, action: str,
                   story: str, scene: cinema.Scene | None, eyes: bool = False, us: bool = False) -> tuple[bytes, str, str]:
    """(picture, who is with the player, what was asked for), from what the story says and everybody's own portrait (narrator/shot.py)."""
    words, art = moments.place(session.location)
    if art is None:
        raise ValueError("no picture of this place")
    portrait = (store.directory / character.portrait_path).read_bytes() if character.portrait_path else b""
    person = await moments.look(narrator_client, character, portrait) if portrait else []
    if portrait and character.figure.get("of") == character.portrait_path:  # they finished their character: these are their clothes
        portrait = moments.sheet(portrait, (store.directory / character.figure["front"]).read_bytes())
        person = [t for t in person if not together._COAT.search(t) and "shirt" not in t] + [character.figure["outfit"]]
    other, seen, stranger, tags = together.beside(session, action, story, scene.who if scene else together.in_the_photo(session, action) if us else ""), None, "", []
    if other is not None and other.slug:
        seen = (CHARACTER_ART / other.slug / "neutral.jpg").read_bytes()
        tags = [{"feminine": "1girl", "masculine": "1boy"}.get(other.presentation, "1other"), *(together.face_to_face if eyes else together.on_the_street)(other)]
    elif other is not None:
        # "man in frayed", the words cut off before the coat (live, 2027-01-02)
        stranger, tags = re.sub(r"\s+(?:in|with)(?: an?| the)?\s+(?:\w{3,}ed|torn)$", "", other.who), ["1other"]
    elif friend := together.friend(session, player_id):
        other, seen = friend, (store.directory / friend.portrait_path).read_bytes()
        tags = await moments.look(narrator_client, friend, seen)
    if eyes and (wish := pets.wishes(action)):
        await _unload((narrator_client, tts_backend))
        asked = pets.sky(wish, words)
        return await image_backend.compose([art], asked, ", ".join([QUALITY, f"no humans, scenery, {wish}, night sky, glowing, {words}", moments.STYLE]), moments.pov_negative(words), film.WIDE), "", asked
    subject = moments.photo(action) if eyes else None
    mine = session.venues.get(player_id)
    if (other is None or re.search(r"\b(?:customer|guest|regular|client)s?\b", subject or "", re.I)) and mine and own.of(session) is mine and (here := next((n for n in reversed(mine["guests"]) if n in session.present), None)):
        other = together.beside(session, action, story, here)  # "I take a photo of my customer": Captain Ide at the counter, not named in the story
        if other is not None and other.slug:
            stranger, seen = "", (CHARACTER_ART / other.slug / "neutral.jpg").read_bytes()
            tags = [{"feminine": "1girl", "masculine": "1boy"}.get(other.presentation, "1other"), *together.face_to_face(other)]
    if thing := moments.of_a_thing(session, subject):  # a photo of the eel is of the eel, not of Mama Sato behind it
        other, seen, stranger, tags = None, None, "", []
    venue = own.of(session)
    if k := stall.kit(venue):  # the big moments too: the first bowl ever served was handed over in the empty alley (live, 2027-01-01)
        owner_id = next(p for p, v in session.venues.items() if v is venue)
        first = eyes and subject is None and all(m["place"] != session.location for m in session.moments)
        plate = await _stall_plate(session, store, image_backend, owner_id, stall.OWNER if eyes and player_id == owner_id and not first else stall.GUEST, art, k, (narrator_client, tts_backend))
        if first:
            return plate, "", "the new place itself"  # the first picture of it is the place
        art, words = plate, stall.words(venue, k)
        if player_id != owner_id and (owner := session.characters.get(owner_id)) and owner.portrait_path and not thing:
            other, stranger, seen = owner, "", (store.directory / owner.portrait_path).read_bytes()  # the guest sees who cooks
            tags = await moments.look(narrator_client, owner, seen)
        if other is not None or not eyes:
            return await _at_stall(session, venue, k, plate, (narrator_client, tts_backend), image_backend, player_id == owner_id, person, portrait, other, stranger or tags, seen, eyes, bool(re.search(r"\b(?:eat|slurp|drink|sip|bite|tast)", action, re.I)))
    if not venue and eyes and (k := stall.kit(spot := found.counter(session))):  # they ate noodles in an empty alley (live, 2027-01-02)
        first = subject is None and all(m["place"] != session.location for m in session.moments)
        art, words = await _stall_plate(session, store, image_backend, "found", stall.GUEST, art, k, (narrator_client, tts_backend), spot), stall.words(spot, k)
        venue = spot
        if first and not pets.beside(session, player_id, f"{action} {story}"):
            return art, "", "the new place itself"
    told = await shot.describe(narrator_client, character.name, other.name if other else None, action, story)
    if eyes and subject is None and seen is None and (unhappy := kindness.begun(session, player_id, action)):
        if other is None:
            sex = re.search(r"\b(woman|lady|man)\b", f"{unhappy} {story}", re.I)
            stranger, tags = {"lady": "woman"}.get(sex[1].lower(), sex[1].lower()) if sex else "person", ["1other"]
            other = SimpleNamespace(name="", who=stranger, slug="")
        if re.search(r"\bold(?:er)? (?:man|woman|lady)\b|\belderly\b", unhappy, re.I):  # he was drawn at twenty-five (live, 2027-01-02)
            stranger = f"{'old woman' if re.search(r'woman|lady', unhappy, re.I) else 'old man'} of seventy with grey hair and a lined face"
        told = replace(told, other=shot.SAD, objects=(), player="looks")
    if subject is not None:  # through the lens: no hands, no phone
        told = replace(told, player="looks", objects=(shot.dish(subject), *told.objects[1:2]) if thing else told.objects)
    if eyes and subject is None and other is None and (pet := pets.beside(session, player_id, f"{action} {story}")):
        told = replace(told, objects=(pet, *(o for o in told.objects[:1] if not shot._PET.search(o))), player="looks")
    if us and other is not None:
        told = replace(told, other="smiles a little, leaning in" if eyes else shot.US, player="looks", objects=())
    if missing.pet_away(session):
        told = replace(told, objects=tuple(o for o in told.objects if not shot._PET.search(o)))
    if eyes:
        asked = shot.pov(told, "", words, stranger or tags, seen is not None, shot.own_hands(person))
    else:
        asked = shot.prompt(told, scene.light if scene else "", words, person, stranger or tags, seen is not None)
    await _unload((narrator_client, tts_backend))
    if eyes:
        near = other is not None or shot.handles(told)
        plate = art if venue and stall.kit(venue) else film.plate(art, len(session.moments), near)
        for _ in range(2):
            png = await image_backend.compose([plate, *([seen] if seen else [])], asked,
                                              ", ".join([QUALITY, *shot.pov_finish(tags, told, moments.STYLE, words)]), moments.pov_negative(words), film.WIDE)
            count = await together.people(narrator_client, png, together.HEADS) if other is not None else 0
            if count is None or count <= 1:
                return png, other.name if other is not None and count != 0 else "", asked
            await narrator_client.unload()  # one Shinji on each side of the alley (test, 2026-12-31): once more
        raise ValueError(f"{count} people where one should be")
    want = 2 if other else 1
    for _ in range(2):
        png = await image_backend.compose([art, portrait, *([seen] if seen else [])], asked,
                                          ", ".join([QUALITY, *shot.finish(person, tags, told, moments.STYLE, words)]),
                                          moments.negative(words).replace("multiple people, 2girls, 2boys, ", "") if other else moments.negative(words))
        count = await together.people(narrator_client, png, together.HEADS)
        if count is None or count <= want:
            break
        await narrator_client.unload()  # Mia at the counter and Mia behind it, in one picture (live, 2027-01-01): once more
    else:
        raise ValueError(f"{count} people where {want} should be")
    there = other is not None and await together.both_there(narrator_client, png)
    return png, other.name if there else "", asked


async def _unload(backends: tuple) -> None:
    for backend in backends:  # room on the card, as for every picture
        try:
            await backend.unload()
        except _ERRORS:
            pass


async def _stall_plate(session: Session, store: JSONFileSessionStore, image_backend, owner_id: str, side: str, art: bytes, k: stall.Kit, backends: tuple, spot: dict | None = None) -> bytes:
    """A player's own place from one side of its counter, drawn once and kept."""
    venue = spot or session.venues[owner_id]
    made = re.sub(r"[^a-z0-9]+", "-", f"{owner_id} {venue['kind']} {venue['district']} {side}".lower())
    path = store.directory / "images" / session.session_id / f"stall-{made}.png"
    if path.is_file():
        return path.read_bytes()
    await _unload(backends)
    words = stall.words(venue, k)
    png = await image_backend.compose([art], stall.empty(venue, k, side), ", ".join([QUALITY, "no humans, scenery", words, moments.STYLE]), moments.pov_negative(words), film.WIDE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return png


async def _at_stall(session: Session, venue: dict, k: stall.Kit, plate: bytes, backends: tuple, image_backend, mine: bool, person: list[str], portrait: bytes, other, them: list[str] | str,
                    seen: bytes | None, eyes: bool, eats: bool) -> tuple[bytes, str, str]:
    """Whoever owns it works behind the counter, whoever doesn't sits in front of it."""
    pictures, turn = [plate], len(session.moments)
    me = they = None
    if not eyes:
        pictures.append(portrait)
        me = (person, len(pictures))
    if other is not None:
        if seen:
            pictures.append(seen)
        they = (them, len(pictures) if seen else None)
    owner, guest = (me, they) if mine else (they, me)
    asked = stall.scene(venue, k, turn, owner, guest, eyes, eats)
    tags = [t for who in (me, they) if who and isinstance(who[0], list) for t in shot.above(who[0])]
    words = stall.words(venue, k)
    negative = moments.pov_negative(words)
    want = (me is not None) + (they is not None)
    if want == 2:
        negative = negative.replace("multiple people, 2girls, 2boys, ", "")
    finish = ", ".join([QUALITY, *dict.fromkeys(tags), *(["solo"] if want == 1 else ["looking at another"]), "upper body, looking down, depth of field, film still, volumetric lighting", moments.STYLE, words])
    for _ in range(2):
        await _unload(backends)
        png = await image_backend.compose(pictures, asked, finish, negative, film.WIDE)
        count = await together.people(backends[0], png, together.HEADS)
        if count is None or count <= want:
            break  # a second Bo on the next stool (test, 2027-01-01): once more
    else:
        raise ValueError(f"{count} people where {want} should be")
    return png, other.name if other is not None and (count is None or count == want) else "", asked


def _keep(live: Session, session: Session, store: JSONFileSessionStore, player_id: str, png: bytes, other: str, scene: cinema.Scene | None, asked: str,
          eyes: bool = False) -> None:
    path = f"images/{session.session_id}/moment-{int(time.time())}.jpg"
    out = store.directory / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(moments.small(film.finish(png)))
    live.moments.append({"path": path, "player": player_id, "place": session.location or "Kuroshio", "night": session.night,
                            "turn": _player_turns(session), "with": other, **({"eyes": True} if eyes else {}),
                            **({"title": scene.title, "line": scene.line} if scene else {})})
    live.log.append(f"[moment prompt: {asked}]")
    live.log.append(f"[moment: {path}]")
