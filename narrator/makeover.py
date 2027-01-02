"""A new look during play: hair, beard, clothes. The owner, 2027-01-01: "there will likely be players who care more about making
their character unique". Free, never a stat, and never a dice roll; being stuck with the first look was the complaint about Cyberpunk
2077 (pcgamer.com/cyberpunk-2077-update-adds-transmog-and-cat-pictures). Somebody who knows them notices once, no more: some players of
Red Dead Redemption 2 wanted to turn remarks on their clothes off (steamcommunity.com/app/1174180/discussions/0/4030221003337430868)."""

import re
import zlib

from engine import phone
from engine.session import Session
from narrator import shot

_GROOM = r"(?:get|have|cut|dye|colou?r|bleach|shave|trim|braid|style|grow|curl|straighten|tie|wear|put|let|buzz)"
_HAIR = re.compile(rf"\b{_GROOM}\s+(?:off\s+)?my\s+(?:own\s+)?(?:\w+\s+)?(?:hair|head|beard|mou?stache|fringe|bangs|sides)\b[^.!?;]*", re.I)
_CUT = re.compile(r"\b(?:get|have|ask for|want)\s+(?:an?|my)\s+(?P<kind>(?:[\w-]+\s+){0,3}?(?:haircut|hairstyle|hairdo|mohawk|buzz ?cut|undercut|bob|ponytail|perm|shave))\b[^.!?;]*", re.I)
# Only what a portrait shows; armour and uniforms still have to be found like anything else of use.
_GARMENT = (r"(?:coat|jacket|raincoat|trench|suit|tuxedo|dress|gown|kimono|yukata|haori|hoodie|shirt|t-shirt|tee|blouse|sweater|jumper|turtleneck|vest|waistcoat|blazer|cloak|cape|robe|"
            r"overalls|jumpsuit|scarf|hat|cap|beanie|beret|glasses|sunglasses|shades|earrings?|necklace|choker|tie|collar|poncho|cardigan)s?")
_WEAR = re.compile(rf"(?:\bI|\band|\bthen|\bto|,)\s+(?:\w+ly\s+)?(?:put on|change into|wear|dress (?:up )?in|get dressed in|slip into|throw on|switch to|try on|swap [^.!?;]{{2,40}}? for)\s+"
                   rf"(?P<what>(?:(?!\b(?:and|then)\s+(?:go|walk|leave|head|ask|say|look)\b)[^.!?;]){{0,80}}?\b{_GARMENT}\b(?:\s+(?:with|over|and)\s+(?:(?!\b(?:go|walk|leave|head|ask|say|look)\b)[\w' -]){{1,50}})?)", re.I)
_BUYS = re.compile(rf"\b(?:buy|find|pick(?: out)?|choose|take)\s+(?P<what>(?:an?|some|the|my)\s+[^.!?;]{{0,60}}?\b{_GARMENT}\b[^.!?;]{{0,20}}?),?\s+and\s+(?:put|wear|try|change into|throw)\s+(?:it|them)\b", re.I)
# In a clothes shop, buying is wearing: nobody types "and put it on" in front of the mirror. SHOP is a place card in kuroshio.toml.
SHOP = "Second Sleeve"
_BUY = re.compile(rf"\b(?:buy|take|get|pick(?: out)?|choose)\s+(?P<what>(?:an?|some|the|that|this)\s+(?:(?!\bat\b)[^.!?;]){{0,60}}?\b{_GARMENT}\b(?:\s+with\s+[\w' -]{{2,40}})?)", re.I)
_WHERE = re.compile(rf"\b(?:where|who|anyone|anybody|somewhere|shop|store)\b[^.!?]*\b(?:buys?|sells?|gets?|finds?|makes?|shop|store)\b[^.!?]*\b(?:clothes|clothing|outfit|dressed|{_GARMENT})\b", re.I)
_USEFUL = re.compile(r"\b(?:armou?r\w*|bullet\w*|ballistic|uniforms?|stealth|thermo\w*|camo\w*|hazmat|invisib\w*|night.?vision)\b", re.I)
_NOT = re.compile(r"\b(?:don't|don’t|do not|never|without|if|whether|used to)\b", re.I)
_REST = re.compile(r",?\s+(?:at (?:a|an|the|my)|from (?:a|an|the)|by (?:a|an|the)|in (?:the|my|a (?:salon|shop|hair|small|barber)|[A-ZŌ])|because|so (?:that|i|nobody|no one)|before|after|while|and (?:i|then|put|change|wear|throw|slip|buy|go|walk|leave|head|look|ask|say|pay)|for (?:the|a|my|tonight))\b.*$", re.I)
TRIES = 6


def _clean(text: str) -> str:
    text = _REST.sub("", " ".join(re.sub(r"[^\w ,'’-]", " ", text).split()))
    return re.sub(r"\bmyself\b", "themselves", re.sub(r"\bmy\b", "their", text, flags=re.I)).strip(" ,")[:110]


def asked(action: str, shop: bool = False) -> dict[str, str]:
    """{"hair": "cut their hair short and dye it red", "wear": "a white silk suit"}, or {} when this isn't about their look."""
    said = re.sub(r'["“][^"”]*["”]', " ", action.lstrip("> "))
    if _NOT.search(said):
        return {}
    out = {}
    if m := _HAIR.search(said):
        out["hair"] = _clean(m[0])
        if re.fullmatch(r"(?:get|have|cut|trim|style) their hair(?: (?:cut|done|styled|trimmed))?", out["hair"], re.I):
            out["hair"] = "cut their hair shorter, into a fresh clean cut"
    elif m := _CUT.search(said):
        out["hair"] = "cut their hair shorter, into a fresh clean cut" if re.fullmatch(r"(?:new )?hair(?:cut|style|do)", m["kind"], re.I) else f"give them a {_clean(m['kind'])}"
    if (m := _BUYS.search(said) or _WEAR.search(said) or shop and _BUY.search(said)) and not _USEFUL.search(m["what"]):
        out["wear"] = _clean(m["what"])
    if re.match(r"(?:a few|a couple|some|several|different|lots|one of|another|other)\b.*s\b", out.get("wear", ""), re.I):
        del out["wear"]  # "I try on a few coats": still looking
    return {k: v for k, v in out.items() if v and shot.fit(v)}


def _what(new: dict) -> str:
    return " and ".join(x for x in ("their hair: " + new["hair"] if new.get("hair") else "", "their clothes: " + new["wear"] if new.get("wear") else "") if x)


def put_on(c, path: str) -> None:
    """Another of their own drawings, with its hair, clothes and whole figure."""
    if c.figure and c.figure.get("of") == c.portrait_path:
        c.looks.setdefault(c.portrait_path, {"of": c.portrait_path, "hair": "", "wear": ""})["figure"] = c.figure
    look = c.looks.get(path, {})
    c.portrait_path, c.figure = path, look.get("figure", {})
    c.style = {k: v for k, v in {**c.style, "hair": look.get("hair"), "wear": look.get("wear")}.items() if v or k in ("draw", "tries")}


def face_of(c) -> str:
    """The drawing every look starts from: a change on top of a change wears the face away."""
    of = c.looks.get(c.portrait_path, {}).get("of")
    return of if of in c.portraits else c.portrait_path


def had(c, hair: str, wear: str) -> str | None:
    """A drawing they already have with exactly this look."""
    face = face_of(c)
    if not hair and not wear:
        return face
    return next((p for p, look in c.looks.items() if p in c.portraits and (look["of"], look["hair"], look["wear"]) == (face, hair, wear)), None)


def pick(session: Session, player_id: str, message: dict) -> None:
    """Hair or clothes from the character page. None leaves one as it is, "" goes back to how they were first drawn."""
    c = session.characters.get(player_id)
    if c is None or not c.portrait_path:
        raise ValueError("Give them a face first, then you can change their hair and clothes.")
    if session.in_combat:
        raise ValueError("Not in the middle of a fight. Try again when it is over.")
    new = {}
    for part in ("hair", "wear"):
        if (said := message.get(part)) is not None:
            new[part] = " ".join(re.sub(r"[^\w ,'’-]", " ", str(said)).split())[:110]
            if new[part] and not shot.fit(new[part]):
                raise ValueError("That can't be drawn. Describe something they would wear out on the street.")
    if _USEFUL.search(new.get("wear", "")):
        raise ValueError("Armour and uniforms have to be found in the story. Anything else is free.")
    if not new:
        raise ValueError("Pick hair or clothes first.")
    if message.get("from") in c.portraits:  # a later drawing may have arrived since they tapped
        put_on(c, message["from"])
    was = {k: c.style.get(k, "") for k in ("hair", "wear")}
    want = {**was, **new}
    if path := had(c, want["hair"], want["wear"]):
        put_on(c, path)
        c.style["draw"] = not c.figure and bool(c.looks.get(face_of(c), {}).get("figure"))
    else:
        c.style = {**c.style, **want, "draw": True}
    c.style["page"] = True
    if any(line.startswith(f"{player_id}: ") for line in session.log) and (changed := {k: v for k, v in want.items() if v and v != was[k]}):
        c.style.update(new=changed, tries=0)


NOBODY_ELSE = "nobody else sells them"
SIGN = f"There is one place in the city for that: {SHOP}, a tailor's shop in Hanabira-chō that never closes."  # when nobody said it


def where(session: Session, action: str) -> str:
    """"Where does a person buy a really good jacket?" and Mama Sato sent them to Hachi, a courier (live, 2027-01-02)."""
    if session.location == SHOP or not _WHERE.search(action):
        return ""
    return f"\n\nEngine: clothes are bought at {SHOP}, a tailor's shop in Hanabira-chō that is open all night. Whoever is asked names it, and {NOBODY_ELSE}."


# On the rails tonight. The tailor names two, and the same two are one tap away.
_RAILS = ("the long black wool coat", "the short red leather jacket", "the cream linen suit", "the dark blue silk shirt", "the green bomber jacket", "the grey coat with a high collar",
          "the brown suede jacket", "the white shirt with a black tie")
_SOLEMN = ("the plain black suit", "the long black wool coat")
_ADVICE = re.compile(r"\b(?:suits? me|fits? me|recommend|suggest|what (?:should|would|do) (?:i|you)|nothing to wear|something to wear|need (?:an?|some|new|something)|looking for|help me (?:pick|choose|find)|dress me|"
                     r"funeral|wedding|interview|a date)\b", re.I)
TAILOR, COUNTER = "tailor", "The tailor looks them over and helps"


def on_the_rails(session: Session, player_id: str, now: str = "") -> tuple[str, str]:
    """`now`: the move being made, not in the log yet. She praised the green bomber and the buttons sold a suede jacket (live, 2027-01-02)."""
    said = [line for line in session.log if line.startswith(f"{player_id}: ")] + ([now] if now else [])
    worn = session.characters[player_id].style.get("wear", "")
    if any(re.search(r"\bfuneral\b", line, re.I) for line in said[-3:]) and worn not in _SOLEMN:
        return _SOLEMN
    rails = [g for g in _RAILS if g != worn]
    return rails[2 * len(said) % len(rails)], rails[(2 * len(said) + 1) % len(rails)]


def _named(session: Session, player_id: str) -> list[str]:
    """What was just spoken of in the shop, the last one first. Told to offer a black coat or a red jacket, she still said "the green
    bomber", from two moves ago (live, 2027-01-02): the buttons follow her words."""
    told: list[str] = []
    for line in reversed(session.log):
        if line.startswith(f"{player_id}: "):
            break
        if not line.startswith("["):
            told.insert(0, line.lower())
    text, worn = " ".join(told), session.characters[player_id].style.get("wear", "")
    at = {}
    for g in dict.fromkeys((*_RAILS, *_SOLEMN)):
        words = [w for w in g.split() if w not in ("the", "a", "with", "long", "short", "high", "plain")]
        spots = [m.start() for m in re.finditer(rf"\b{words[0]} (?:\w+ )?(?:{'|'.join(words[1:])})\b", text)]
        if spots and g != worn:
            at[g] = spots[-1]
    return sorted(at, key=at.get, reverse=True)


_TO_HER = re.compile(r"\b(?:tailor|ask|tell|say|thank|talk)\b", re.I)
_MENDING = ("a courier's jacket, torn at the elbow", "a wedding kimono, let out for a second bride", "a dock worker's coat that lost both pockets", "a stage dress with half its beads gone")


def advice(session: Session, player_id: str, action: str) -> str:
    """"I have a funeral tomorrow and nothing to wear", and she sent him away for "a name to wear" (live, 2027-01-02)."""
    if session.location != SHOP or player_id not in session.characters:
        return ""
    if not _ADVICE.search(action):  # "what do you mend tonight?" got "You'll need more than a coat to survive this." (live, 2027-01-02)
        return (f"\n\nEngine: if the tailor is spoken to, she answers exactly that, in plain everyday words, no warnings and no riddles. On her table tonight: {_MENDING[zlib.crc32(session.session_id.encode()) % len(_MENDING)]}."
                if _TO_HER.search(action) else "")
    one, two = on_the_rails(session, player_id, action)
    return (f"\n\nEngine: {COUNTER}: out loud, in one or two plain sentences, she offers {one} or {two} and says honestly which is better on them and why. "
            "She sells to anybody: no riddles, no conditions, nobody is turned away.")


def options(session: Session, player_id: str) -> list[str]:
    """Clothes to buy with one tap."""
    if session.location != SHOP or session.in_combat or player_id not in session.characters:
        return []
    return [f"I buy {g}." for g in list(dict.fromkeys((*_named(session, player_id), *on_the_rails(session, player_id))))[:2]]


def hear(session: Session, player_id: str, action: str, place: str | None = None) -> str:
    """The note for the storyteller when the player changes how they look, or ""."""
    c = session.characters.get(player_id)
    if c is None or session.in_combat or not (new := asked(action, place == SHOP)):
        return ""
    c.style.pop("page", None)
    c.style = {**c.style, **new, "new": new, "draw": bool(c.portrait_path), "tries": 0}
    return (f"Engine: {c.name} changes how they look now, and it is done by the end of this turn. {_what(new)}. Show it happening in two or three sentences, with one honest "
            "detail from the mirror or a dark window. It costs nothing, nothing goes wrong, and nobody makes fun of it."
            + (" The tailor says one blunt, honest thing about how it suits them; it was somebody else's once." if place == SHOP and new.get("wear") else ""))


def noticed(session: Session, player_id: str) -> str:
    """Later, once: somebody who knows them sees it for the first time."""
    c = session.characters.get(player_id)
    new = c.style.get("new") if c else None
    if not new or session.in_combat:
        return ""
    known = phone.phone_of(session, player_id)["contacts"]
    who = next((n for n in session.present if n in known), None)
    c.style["tries"] += 1
    if who is None:
        if c.style["tries"] >= TRIES:
            c.style.pop("new")
        return ""
    c.style.pop("new")
    return (f"\n\nEngine: {who} sees {c.name}'s new look for the first time ({_what(new)}). Before anything else {who} says one short thing about it, in their own voice, "
            "kind or dry but never cruel. Then the scene goes on; nobody brings it up again.")


def line(session: Session) -> str:
    """For the storyteller, every turn: nobody has the old hair any more."""
    return " ".join(f"How {c.name} looks now: {_what(c.style)}." for c in session.characters.values() if c.style.get("hair") or c.style.get("wear"))


def waiting(session: Session, player_id: str) -> bool:
    c = session.characters.get(player_id)
    return bool(c and c.style.get("draw") and c.portrait_path)


def edit_prompt(style: dict, whole: bool = False) -> str:
    """Keeps the face to the line: tried on three faces, dark skin and braids too (2027-01-01)."""
    change = "; ".join(x for x in (f"their hair, already finished: {style['hair']}" if style.get("hair") else "", f"they now wear {style['wear']}" if style.get("wear") else "") if x)
    return (f"Edit image 1. Change only this about the person: {change}. Everything else stays exactly as it is: the same face, face shape, eyes, skin colour, age, pose, background, light "
            f"and drawing style. {'The whole figure, head to boots, standing the same way' if whole else 'Head and shoulders, looking the same way'}. Soft cel shading, thin lines. No text, no tattoos.")
