"""The animal a player brings along ("i have a robot dog called biscuit and he can talk"), and the dragon they ask for (live, 2027-01-02).
Read from the player's own lines, so nothing extra is saved."""

import re

_KIND = r"(?:dog|cat|bird|parrot|crow|rat|mouse|rabbit|fox|ferret|lizard|snake|turtle|hamster|puppy|kitten|robot|drone)"
_HAS = re.compile(rf"\b(?:have|got|bring|brought|carry|with|this is|meet)\s+(?:a|an|my)\s+((?:[\w-]+\s+){{0,2}}?{_KIND})\s*,?\s+(?:called|named|whose name is)\s+([A-Za-z][\w'’-]+)", re.I)
_TALKS = re.compile(r"\b(?:can|knows how to) (?:talk|speak)\b|\btalking\b|\bwho talks\b", re.I)
_WISH = re.compile(r"\b(?:find|see|look for|search for|meet|catch|ride|visit|is there)\b[^.!?]*\b(dragon|unicorn|mermaid|fairy|dinosaur|wizard)s?\b", re.I)


def of(session, player_id: str | None = None) -> dict[str, tuple[str, bool]]:
    """Name -> (what it is, whether it talks)."""
    found = {}
    for line in session.log:
        who, _, said = line.partition(": > ")
        if said and who in session.characters and player_id in (None, who) and (m := _HAS.search(said)):
            found[m[2][0].upper() + m[2][1:]] = (m[1].lower(), bool(_TALKS.search(said)))
    return found


def is_one(session, name: str) -> bool:
    return name.strip().lower() in {n.lower() for n in of(session)}


def wishes(action: str) -> str | None:
    return m[1].lower() if (m := _WISH.search(action)) else None


def note(session, player_id: str, action: str) -> str:
    who, out = session.characters[player_id].name, ""
    for name, (kind, talks) in {**of(session, player_id), **_just_now(action)}.items():
        says = (f'{name} can talk: {name} says one short, funny or kind line of their own, with "{name}" as the speaker.' if talks
                else f"{name} makes only animal sounds and never speaks.")
        out += f"\n\nEngine: {name} is {who}'s {kind}, goes wherever {who} goes, and is never taken, hurt or broken. {says}"
    if thing := wishes(action):
        out += (f"\n\nEngine: {who} wants a {thing}, and the city has one, close by and right now: on a giant sign, as a paper lantern, a kite, a parade costume or a show of lights "
                f"above the roofs. Choose one and show it, big and wonderful; whoever is here enjoys it too. They have found their {thing}: no search, no danger, no job.")
    return out


def without(action: str) -> str:
    """Their words without the pet: "You reach for the robot dog, but it isn't there." (live, 2027-01-02)."""
    return _HAS.sub("am here", action)


def beside(session, player_id: str, text: str) -> str:
    """"a small friendly robot dog", when the story has it in view."""
    return next((f"a small friendly {kind}" for name, (kind, _) in of(session, player_id).items() if re.search(rf"\b{re.escape(name)}\b", text, re.I)), "")


def sky(thing: str, place_words: str) -> str:
    """What to draw when they asked for a dragon."""
    return (f"Edit image 1 and keep it: the same street, buildings, darkness and colours stay exactly where they are ({place_words}). High above the roofs, huge and wonderful, a {thing} made of "
            f"glowing paper and light flies across the night sky, its warm light falling softly on the wet roofs and the street. The whole {thing} is in the picture. Nobody is in the picture. "
            "Anime film still, soft cel shading, thin lines, as in image 1. No text.")


def _just_now(action: str) -> dict[str, tuple[str, bool]]:
    m = _HAS.search(action)
    return {m[2][0].upper() + m[2][1:]: (m[1].lower(), bool(_TALKS.search(action)))} if m else {}
