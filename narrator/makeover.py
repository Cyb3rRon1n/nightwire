"""A new look during play: hair, beard, clothes. The owner, 2027-01-01: "there will likely be players who care more about making
their character unique". Free, never a stat, and never a dice roll; being stuck with the first look was the complaint about Cyberpunk
2077 (pcgamer.com/cyberpunk-2077-update-adds-transmog-and-cat-pictures). Somebody who knows them notices once, no more: some players of
Red Dead Redemption 2 wanted to turn remarks on their clothes off (steamcommunity.com/app/1174180/discussions/0/4030221003337430868)."""

import re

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
_USEFUL = re.compile(r"\b(?:armou?r\w*|bullet\w*|ballistic|uniforms?|stealth|thermo\w*|camo\w*|hazmat|invisib\w*|night.?vision)\b", re.I)
_NOT = re.compile(r"\b(?:don't|don’t|do not|never|without|if|whether|used to)\b", re.I)
_REST = re.compile(r",?\s+(?:at (?:a|an|the|my)|from (?:a|an|the)|by (?:a|an|the)|in (?:the|my|a (?:salon|shop|hair|small|barber)|[A-ZŌ])|because|so (?:that|i|nobody|no one)|before|after|while|and (?:i|then|put|change|wear|throw|slip|buy|go|walk|leave|head|look|ask|say|pay)|for (?:the|a|my|tonight))\b.*$", re.I)
TRIES = 6


def _clean(text: str) -> str:
    text = _REST.sub("", " ".join(re.sub(r"[^\w ,'’-]", " ", text).split()))
    return re.sub(r"\bmyself\b", "themselves", re.sub(r"\bmy\b", "their", text, flags=re.I)).strip(" ,")[:110]


def asked(action: str) -> dict[str, str]:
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
    if (m := _BUYS.search(said) or _WEAR.search(said)) and not _USEFUL.search(m["what"]):
        out["wear"] = _clean(m["what"])
    return {k: v for k, v in out.items() if v and shot.fit(v)}


def _what(new: dict) -> str:
    return " and ".join(x for x in ("their hair: " + new["hair"] if new.get("hair") else "", "their clothes: " + new["wear"] if new.get("wear") else "") if x)


def hear(session: Session, player_id: str, action: str) -> str:
    """The note for the storyteller when the player changes how they look, or ""."""
    c = session.characters.get(player_id)
    if c is None or session.in_combat or not (new := asked(action)):
        return ""
    c.style = {**c.style, **new, "new": new, "draw": bool(c.portrait_path), "tries": 0}
    return (f"Engine: {c.name} changes how they look now, and it is done by the end of this turn. {_what(new)}. Show it happening in two or three sentences, with one honest "
            "detail from the mirror or a dark window. It costs nothing, nothing goes wrong, and nobody makes fun of it.")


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
    return " ".join(f"{c.name} has changed their look: {_what(c.style)}." for c in session.characters.values() if c.style.get("hair") or c.style.get("wear"))


def waiting(session: Session, player_id: str) -> bool:
    c = session.characters.get(player_id)
    return bool(c and c.style.get("draw") and c.portrait_path)


def edit_prompt(style: dict, whole: bool = False) -> str:
    """Keeps the face to the line: tried on three faces, dark skin and braids too (2027-01-01)."""
    change = "; ".join(x for x in (f"their hair, already finished: {style['hair']}" if style.get("hair") else "", f"they now wear {style['wear']}" if style.get("wear") else "") if x)
    return (f"Edit image 1. Change only this about the person: {change}. Everything else stays exactly as it is: the same face, face shape, eyes, skin colour, age, pose, background, light "
            f"and drawing style. {'The whole figure, head to boots, standing the same way' if whole else 'Head and shoulders, looking the same way'}. Soft cel shading, thin lines. No text, no tattoos.")
