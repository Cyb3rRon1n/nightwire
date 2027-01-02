"""What the story shows, as directions for a film artist. The owner, playing 2026-12-30: "the texts within gameplay are not being
used to help the image generation". They only chose one of eleven poses; the tea, the lantern and the cat were thrown away, and
the player was nine words about a portrait nobody looked at. Now the storyteller says who does what with which things, and the
picture model gets the place, the player's portrait and the other person's portrait as pictures (narrator/comfyui_backend.py).

Story text is no good as a picture prompt by itself (Roemmele et al., EMNLP 2025, arXiv 2509.22940), so it is asked for in parts."""

import re
from dataclasses import dataclass, field

from narrator.wardrobe import _BLOCKED

_T = {"type": "string", "maxLength": 110}
_SCHEMA = {"type": "object", "properties": {"other_does": _T, "objects": {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 3}, "light": _T},
           "required": ["other_does", "objects", "light"], "additionalProperties": False}
# With a cup in the example the cup went to the wrong hands (2026-12-30): the example must be nothing the story has.
_ASK = ("You tell a film artist what to draw: one still picture of this scene, its last clear action. In the story \"you\" is the player and "
        "he or she is the other person. other_does: what the other person's body and hands do in the story (\"folds a paper map\"), or empty. "
        "Only what a camera sees: no feelings, no speech, no names. objects: up to three things the story shows near them. "
        "light: the light the story names, or \"not said\".")
# The player's own words end up here: what must never be drawn is left out, whoever wrote it.
_NEVER = re.compile(r"\b(?:nak\w*|nud\w*|undress\w*|strip\w*|topless|underwear|lingerie|bra|panties|breasts?|nipples?|groin|crotch|thighs?|sex\w*|erotic\w*|seduc\w*|moan\w*|strad\w*|"
                    r"kiss\w*|lick\w*|bed|child\w*|kids?|boys?|girls?|teen\w*|baby|corpse|gore|guts|blood\w*|sever\w*|behead\w*|suicide|tattoo\w*)\b", re.I)


@dataclass(frozen=True)
class Shot:
    player: str
    other: str = ""
    objects: tuple[str, ...] = field(default=())
    light: str = ""


def _clean(text: object, names: tuple[str, ...]) -> str:
    t = re.split(r"[.;\"“”\n]", str(text or ""))[0]
    t = re.sub(r"[^A-Za-zÀ-ž0-9,' -]", " ", t.replace("’", "'"))
    for n in names:
        t = re.sub(rf"\b{re.escape(n)}(?:'s)?\b", " ", t)
    t = " ".join(t.split()).strip(" ,")
    return "" if _NEVER.search(t) or re.fullmatch(r"(?:not said|none|nothing|empty|n a)?", t, re.I) else t[:1].lower() + t[1:]


def fit(text: str) -> bool:
    """A player's own words for their clothes may be drawn."""
    return not _NEVER.search(text) and not _BLOCKED.search(text.lower()) and not _BLOCKED.search(text.lower().replace("-", " "))


def plain(tag: str) -> str:
    """"(long pencil skirt:1.2)" as words."""
    return re.sub(r"[()]|:[\d.]+", "", tag)


def _names(*people: str) -> tuple[str, ...]:
    """Whole names however short: for Bo the list was empty, and "the other person" stood between all the words (live, 2027-01-01)."""
    return tuple(dict.fromkeys(w for n in people if n for w in (n, *(w for w in n.split() if len(w) > 2))))


def _told(thing: str, story: str) -> bool:
    """The story has it. Asked for three things it makes some up: a small mirror on Mama Sato's counter."""
    words = [w.rstrip("s") for w in re.findall(r"[a-zà-ž]{3,}", thing.lower())]
    return bool(words) and words[-1] in story.lower()


def _seen(does: str, story: str) -> str:
    """What the other person does, if any word of it is the story's: Goro folded "a paper map", the example in the question (live, 2026-12-31)."""
    if re.search(r"\b(?:mirrors?|reflections?|wings?|feathers?)\b", does, re.I):
        return ""  # a mirror made three of Mei Lan (live, 2026-12-31); a paper crane's wings grew on Bo (2027-01-01)
    words = [w[:5] for w in re.findall(r"[a-zà-ž]{3,}", does.lower()) if w not in _SMALL and w not in ("out", "one", "two", "you", "into", "toward", "towards")]
    return does if any(re.search(rf"\b{re.escape(w)}", story.lower()) for w in words) else ""


def _written(other: str, story: str) -> str:
    """The story's own words for it: "Goro Bessho sits hunched over a workbench, his hands..." """
    names = "|".join(re.escape(n) for n in _names(other))
    does = [m for m in re.findall(rf"\b(?:{names})\s+([a-z]+s\b[^.,;:!?—\n]*)", story) if not re.match(r"(?:is|was|has|says|asks|knows|seems|looks up)\b", m)]
    return _clean(does[-1], (other, *other.split()))[:110] if does else ""


_TALKS = re.compile(r"^(?:you )?(?:say|ask|tell|answer|reply|thank|warn|promise|question|greet|talk|speak|explain|persuade|convince|press|confront)\b", re.I)
_GOES = re.compile(r"^(?:go|head|walk|travel|move|return|leave|come|look around|wait|listen|look)\b(?!.*\b(?:with|beside|along|over|behind)\b)", re.I)


def _acts(action: str, company: bool) -> str:
    """The player's own words, which already say it: asked to retell them, the small storyteller wrote "stands facing the other
    person" for "I crouch down and feed the stray cat" (2026-12-30)."""
    still = "stands facing the other person" if company else "looks at the place around them"
    text = re.sub(r"^(?:I|you)\s+", "", action.lstrip("> ").strip(), flags=re.I)
    if _TALKS.match(text) or action.lstrip("> ")[:1] in "\"“":
        return "talks, one hand open" if company else still
    text = _clean(text, ())
    return still if not text or _GOES.match(text) else text


def _unnamed(text: str, other: str | None) -> str:
    return re.sub(rf"\b(?:{'|'.join(re.escape(n) for n in _names(other))})\b", "the other person", text) if other else text


# "eel" at dinner was a whole raw fish on the counter (live, 2027-01-01).
_WORDS_ON_IT = re.compile(r"\s+(?:reading|saying|that (?:says|reads)|with the words?|label+ed|marked)\b", re.I)  # "a flickering neon sign reading 'Berths 1" was drawn, misspelt (live, 2027-01-01)
_DISH = re.compile(r"^(?:an? |the |some )?(?:grilled |hot |fresh )?(eel|squid|fish)$", re.I)
_PET = re.compile(r"\b(cat|kitten|dog|puppy|crow)\b(?!['’-]|\s+(?:statue|mask|ears?|sign|logo|charm|figure|food|walk))", re.I)


def dish(thing: str) -> str:
    if re.search(r"\bchopsticks?\b", thing, re.I):
        return "a steaming bowl of food"  # two beams across an empty alley (live, 2027-01-02)
    return _DISH.sub(r"grilled \1 on rice in a bowl", thing.strip())


async def describe(client, player: str, other: str | None, action: str, story: str) -> Shot:
    names = _names(player, other or "")
    said = f"The player is {player}. " + (f"The other person is {other}." if other else "Nobody else is in the picture.")
    answer = await client.judge([{"role": "system", "content": _ASK},
                                 {"role": "user", "content": f"{said}\n{player} did: {action}\nStory:\n{story[-1400:]}"}], _SCHEMA)
    objects = [dish(_clean(_WORDS_ON_IT.split(o)[0], ())) for o in answer.get("objects") or [] if isinstance(o, str)]
    light = _clean(answer.get("light"), ())
    if pet := _PET.search(f"{action} {story}"):  # she asked who else fed the cat, and the picture had a curtain (live, 2026-12-31)
        objects = [f"a small {pet[1].lower()}", *(o for o in objects if not _PET.search(o))]
    objects = list(dict.fromkeys(objects))
    return Shot(_unnamed(_acts(action, bool(other)), other), (_seen(_clean(answer.get("other_does"), names), story) or _written(other, story) or "stands facing the other person") if other else "",
                tuple(o for o in objects if o and (_told(o, f"{action} {story}") or o == "a steaming bowl of food")), light if light and any(_told(w, story) for w in light.split()) else "")


def _kind(tags: list[str]) -> str:
    return next((t for t in tags if t in ("1girl", "1boy", "1other")), "1other")


_LOOKS = 11  # the picture shows the rest
_UNSEEN = {"1girl", "1boy", "1other", "solo", "adult", "mature male", "mature female", "slender"}


def _who(tags: list[str]) -> str:
    return {"1girl": "woman", "1boy": "man"}.get(_kind(tags), "person")


def looks(tags: list[str]) -> str:
    """"man with black hair, short hair, stubble": the picture alone wasn't enough, a stubbled man came out clean-shaven with longer hair."""
    who = _who(tags)
    seen = [plain(t) for t in tags if t not in _UNSEEN and not re.search(r"\b(?:led|glow\w*|neon)\b", t)]  # light tubes grew round Mama Sato
    return f"{who} with {', '.join({'tan': 'tan skin', 'stubble': 'a short stubble beard'}.get(t, t) for t in seen[:_LOOKS])}" if seen else who


_GIVES = re.compile(r"\b(?:give|pass|offer|slide|push|hold out)(?:e?s|ing)?\b|\bhand(?:s|ing)?(?= (?:the|an?|him|her|them|over|out|you|\w+ [A-Z]?\w* ?(?:the|an?))\b)", re.I)
_SMALL = {"the", "and", "with", "his", "her", "their", "them", "other", "person", "over", "from", "nod", "hand", "hands", "fingers", "stand", "stands", "facing", "takes", "take"}


def _shared(giver: str, taker: str) -> str:
    """The one thing that goes from hand to hand. Told "hand over a cup" and "takes the cup" it drew two cups (live, 2026-12-30)."""
    if not (_GIVES.search(giver) or _GIVES.search(taker)):
        return ""
    theirs = set(re.findall(r"[a-z]{3,}", taker.lower())) - _SMALL
    return next((w for w in re.findall(r"[a-z]{3,}", giver.lower()) if w in theirs and not _GIVES.fullmatch(w)), "")


def prompt(shot: Shot, light: str, place_words: str, player: list[str], other: list[str] | str = "", other_seen: bool = True) -> str:
    """Image 1 is the place, image 2 the player, image 3 the other person when there is a picture of them. A stranger is words."""
    # "A still from a cyberpunk film" repainted the izakaya as a neon street: it has to be image 1 with people added (2026-12-30).
    text = [f"Edit image 1 and keep it: the same place, walls, objects, colours, darkness and light stay exactly where they are ({place_words}). Add people to it."]
    where = "on the guests' side of the counter" if "counter" in place_words else "on solid ground in the foreground"
    same = "exactly the same face, face shape, hairstyle and skin colour as there"
    near = "Close view from the waist up, in three-quarter view, the face turned halfway to us and easy to recognise."
    # What they do comes first: after two long lists of clothes the umbrella and the railing were not drawn (2026-12-30).
    if not other:
        text.append(f"One person is {where}. The {_who(player)} does this: {shot.player}. {near} Nobody else is there.")
        text.append(f"They are the {looks(player)} from image 2, {same}.")
    elif shot.other == US:
        them = _who(other) if isinstance(other, list) else "other person"
        text.append(f"The result is a snapshot two friends took of themselves at arm's length. Exactly two people are {where}, side by side and close, shoulders touching, heads leaning together: the {_who(player)} on the left with an easy smile, "
                    f"the {them} on the right with a small, shy smile. Close view from the chest up, a little from above, both faces turned to us and easy to recognise, clothes closed. No phone, no camera and no outstretched hand in the picture. Nobody else is there.")
        text.append(f"On the left is the {looks(player)} from image 2, {same}, wearing the clothes of image 2.")
        text.append(f"On the right is the {looks(other)} from image 3, {same}, wearing the clothes of image 3." if other_seen and isinstance(other, list) else f"On the right is {other}.")
    else:
        them = _who(other) if isinstance(other, list) else "other person"
        text.append(f"Two people are {where}. The {_who(player)} on the left does this: {shot.player}. The {them} on the right does this: {shot.other}. "
                    f"{near} Their eyes are on what they do or on each other. Nobody else is there.")
        if thing := _shared(shot.player, shot.other):
            text.append(f"There is exactly one {thing} in the picture: both their hands are on that same {thing}, between them. Nobody holds a second {thing}.")
        text.append(f"On the left is the {looks(player)} from image 2, {same}, wearing the clothes of image 2.")  # they wore each other's jackets (live, 2026-12-31)
        text.append(f"On the right is the {looks(other)} from image 3, {same}, wearing the clothes of image 3." if other_seen and isinstance(other, list) else f"On the right is {other}.")
    if shot.objects:
        text.append(f"Clearly visible: {', '.join(shot.objects)}.")
    if shot.light or light:
        text.append(f"Light: {', '.join(x for x in (shot.light, light) if x)}.")
    text.append(("" if shot.other == US else "Nobody looks at the camera. ") + "The light of the place falls on them. Drawn as in image 1 and 2: anime film still, soft cel shading, thin lines. No new signs or lamps, no text, no tattoos.")
    return " ".join(text)


_HANDLES = re.compile(r"\b(?:picks? up|hold|holds|open|opens|take|takes|grab|grabs|lift|lifts|read|reads|drink|drinks|sip|sips|eat|eats|pour|pours|give|gives|hand|hands|pass|"
                      r"passes|show|shows|touch|touches|push|pushes|pull|pulls|turn|turns|unfold|unfolds|count|counts|write|writes|repair|repairs|fix|fixes|slide|slides|feed|feeds)\b", re.I)
# Close, with something near the lens: what the eyes of somebody in the scene see, not a stage seen from the stalls.
# Somebody sad, and the player beside them: Daisuke, crying on a bench, was drawn standing and cross in the street (live, 2027-01-02).
SAD = "sits beside us on a low bench, turned half away, shoulders low, head bowed, hands folded in the lap"
US = "leans in beside the other for a photo of the two of them"  # the picture is that photo
_BREATH = re.compile(r"^(?:slowly |softly )?(?:exhales?|inhales?|breathes?|sighs?)\b[^,]*", re.I)  # a blue cloud came out of his mouth (live, 2027-01-02)
_LENS = "This is what the viewer sees with their own eyes: no part of the viewer is in the picture but what is named here, no shoulder, no back of a head. A frame from an anime feature film, deep soft shadows, soft light from one side."


_SCENERY = re.compile(r"\b(?:floors?|walls?|ceiling|street|road|ground|sky|sea|water|air|room|counter|city|buildings?|rain|smoke|fog|mist|shadows?|lights?|glow|smell|people|crowd|"
                      r"crew|(?:wo)?m[ae]n|torii|gates?|statues?|mirrors?|cables?|wires?|curtains?|noren|reflections?|photos?|photographs?|portraits?|posters?|paintings?|cranes?|containers?|signs?|screens?|doors?|windows?|cigarettes?|rings?|scars?|wrists?|tears?|necklaces?|coats?|jackets?|hair|eyes?|ears?|lens|lenses|arms?|hands?|fingers?)$", re.I)  # planks of "wooden floor" lay across Mama Sato's counter (live, 2026-12-31)


def handles(shot: Shot) -> bool:
    """The player's hands do something with a thing, so their own eyes see them. "talks, one hand open" is only talk."""
    return not shot.player.startswith("talks,") and bool(_HANDLES.search(shot.player))


def own_hands(tags: list[str]) -> str:
    """The player's hands as their portrait has them; gloves when nobody knows their skin."""
    text = [plain(t) for t in tags]
    if "robot joints" in text:
        return "two jointed android hands"
    skin = next((t for t in text if t.endswith(" skin") or t == "tan"), "")
    coat = next((t for t in text if re.search(r"\b(?:coat|jacket|hoodie|blazer|parka)\b", t)), "dark jacket")
    return f"two hands{' with ' + ('tan skin' if skin == 'tan' else skin) if skin else ' in dark gloves'}, sleeves of a {coat}"


# Whoever has high heels on their list was drawn head to foot, small and far off; whoever hasn't, close (seven people, 2026-12-31).
_BELOW = re.compile(r"\b(?:heels?|shoes|boots|sneakers|sandals|geta|trousers|pants|jeans|shorts|skirt|stockings|tights|socks|leggings|legs?|slit|full body|cowboy shot|tall)\b", re.I)


def above(tags: list[str]) -> list[str]:
    """What a close shot shows of them."""
    return [t for t in tags if not _BELOW.search(t)]


def pov(shot: Shot, light: str, place_words: str, other: list[str] | str = "", other_seen: bool = True, own: str = "two hands in dark gloves") -> str:
    """The scene through the player's own eyes (owner 2026-12-31). Image 1 is the place as the camera sees it (film.plate), image 2 the other person."""
    other = above(other) if isinstance(other, list) else other
    text = [f"Edit image 1 and keep it: the same place, colours, darkness and light stay exactly where they are, the buildings and things behind stay those of image 1, and what is soft stays soft ({place_words}). {_LENS}"]
    hands, mine = handles(shot), f"the viewer's own {own}"
    things = [o for o in shot.objects if not _SCENERY.search(o) and not _BELOW.search(o)]
    if other:
        them = _who(other) if isinstance(other, list) else "person"
        counter = "behind the wooden counter, across from us" if "counter" in place_words else "right in front of us, an arm's length away"
        who = f"the {looks(other)} from image 2, exactly the same face, age, hairstyle, skin colour and clothes as there" if other_seen and isinstance(other, list) else f"{other}"
        # "Stands" drew Ayame head to foot in a spotlight, small and far off (live, 2026-12-31).
        does = re.sub(r"^stands facing the other person$", "listens to us, leaning in a little", _BREATH.sub("looks down quietly", shot.other))
        does = re.sub(r"^stands(?: still)?(?:, | )?", "", does) or "listens to us"
        does = re.sub(r"^(?:steps|walks|moves|comes|strides)\b[^,]*", "leans in toward us", does)  # "steps closer" too: Tetsu, head to foot (live, 2027-01-01)
        if shot.other == SAD:
            text.append(f"Add exactly one person, only once, sitting right beside us: {who}, an adult. The {them} {SAD}. Seen from the side, close, from the knees up, wet eyes on the ground, face soft and tired, clothes closed and whole. "
                        f"The rest of the picture is the empty place: nobody else, no second {them}.")
        else:
            text.append(f"Add exactly one person, only once, {counter}: {who}. The {them} does this: {does}. Close shot from the chest up with some room above the head, a little to one side, clothes closed to the waist, face lit by the light of the place, "
                        f"eyes on us. The rest of the picture is the empty place: nobody else, no second {them}.")
        if hands:
            text.append(f"At the bottom edge, close to us and slightly out of focus: {mine}, reaching into the picture; we do this: {shot.player}.")
        elif things and _PET.search(things[0]):
            text.append(f"At the bottom edge, close to us and sharp: {things[0]}, looking up.")
        elif things:
            text.append(f"At the bottom edge, close to us and out of focus: {things[0]}.")
    elif hands:
        text.append(f"In the foreground, close and sharp: {mine}, coming in from the bottom edge; we do this: {shot.player}. Nobody else is there.")
    elif things:
        text.append(f"In the foreground, close and sharp: {things[0]}. {'Further back: ' + ', '.join(things[1:]) + '. ' if things[1:] else ''}Nobody is in the picture.")
    else:
        text.append("In the near foreground the dark edge of a doorway, out of focus, as we step in. Nobody is in the picture.")
    if shot.light or light:
        text.append(f"Light: {', '.join(x for x in (shot.light, light) if x)}.")
    text.append("Everything stands in the same light and the same air. Soft cel shading, thin lines, as in image 1. No new signs or lamps, no text, no tattoos, no black bars.")
    return " ".join(text)


def pov_finish(other: list[str], shot: Shot, style: str, place_words: str) -> list[str]:
    seen = [_kind(other), "solo", *(t for t in above(other) if t not in ("1girl", "1boy", "1other", "solo")), "from side, sitting, bench, head down, looking down, sad, teary eyes" if shot.other == SAD else "pov, close-up, upper body, looking at viewer"] if other else \
        ["pov, pov hands, holding" if handles(shot) else "no humans, scenery"]
    return [*seen, *shot.objects, "depth of field, blurry background, film still, volumetric lighting", style, place_words]


def finish(person: list[str], other: list[str], shot: Shot, style: str, place_words: str) -> list[str]:
    """Tags for the house-style pass over it (light: the picture already is what it should be)."""
    who = [_kind(person)] + ([_kind(other)] if other else [])
    count = {"1girl": "2girls", "1boy": "2boys"}.get(who[0], "2others") if len(who) == 2 and who[0] == who[1] else ", ".join(who)
    both = [t for t in dict.fromkeys(person + other) if t not in ("1girl", "1boy", "1other", "solo")]
    if other and shot.other == US:
        return [count, *both, "upper body, close-up, side by side, heads together, smile, looking at viewer, selfie", style, place_words]
    return [count, *(["facing another"] if other else ["solo"]), *both, "upper body, three-quarter view, looking at another" if other else "upper body, three-quarter view, looking away", *shot.objects, style, place_words]
