"""Somebody of their own the player is looking for: "I look for my little brother. His name is Sora." Until 2026-12-31 the
storyteller made up where he was ("Hachi's got him") and no road led there. Now two people in two places really saw them, and at
the end they are found, safe, with a reason of their own. No model calls; one search at a time for each player."""

import random
import re

from engine.session import Session
from narrator.own import _said

_KIN = (r"brother|sister|mother|father|mum|mom|dad|son|daughter|friend|wife|husband|uncle|aunt|cousin|grandmother|grandfather|grandma|grandpa|teacher|partner|boyfriend|girlfriend|"
        r"dog|cat|niece|nephew")
_LOOKS_FOR = re.compile(rf"\b(?:look(?:ing)?|search(?:ing)?|ask(?:ing)? around)\s+(?:everywhere\s+)?for\s+my\s+(?P<how>(?:[\w-]+\s+){{0,2}}?)(?P<kin>{_KIN})\b(?!['’])|"
                        rf"\b(?:find|track down)\s+my\s+(?P<how2>(?:[\w-]+\s+){{0,2}}?)(?P<kin2>{_KIN})\b(?!['’])|\bmy\s+(?P<how3>(?:[\w-]+\s+){{0,2}}?)(?P<kin3>{_KIN})\s+(?:is|has been|went|has gone)\s+missing\b", re.I)
_NAMED = re.compile(r"\b(?:name(?:['’]s| is)|named|called)\s+([A-ZĀĒĪŌŪ][\w'’-]+)")
_AFTER = re.compile(r"^,?\s+([A-ZĀĒĪŌŪ][\w'’-]+)")
_ASKS = re.compile(r"\b(?:ask|look|search|find|seen|saw|describe|show|call|shout|where|check|follow|wait)\w*\b", re.I)
_YOUNG = re.compile(r"\b(?:son|daughter|niece|nephew|little|kid|baby|younger|small|child)\b", re.I)
_GROWN = re.compile(r"\b(?:eighteen|nineteen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty(?:-\w+)?|1[89]|[2-9]\d)\b", re.I)
_ALONG = re.compile(r"\b(?:come (?:home|along|with (?:me|us)|back)|go home together|take (?:him|her|them|it) home|(?:carry|bring|take)\s+\w+\s+(?:back )?(?:home|with me)|(?:with|together with) (?:him|her|them|[A-Z]\w+))\b")
_SOUND = re.compile(r"(?:\W*(?:m+r+\w*|m+[iaeo]+w+|p+r+\w*|n+ya+\w*|woo+f|wuff|arf|yip|hiss+)\W*)+", re.I)
GOAL = re.compile(r"^Find .+\. (?:Ask around|Try .+)\.$")

# place -> what was left there. Ordinary places a person could pass through on a bad night.
_PET_TRACE = "a saucer somebody put out for {name}, licked clean"
_TRACES = {
    "Low-city shrine": "a paper charm with {name}'s name on it, tied up tonight, the ink still wet",
    "Courier depot": "{name}'s name in the night clerk's book: one evening's work, paid, left alone",
    "Bike shop": "a bench where {name} sat out the rain for an hour; the mechanic gave them tea",
    "Harbor danchi": "a neighbour on the open walkway who lent {name} an umbrella and wants it back",
    "Stacked block": "a landlady who let {name} sleep in the laundry room last night, no questions",
    "Off-ramp garage": "a rider who gave {name} a lift and says they hardly spoke, only looked out at the city",
    "Capsule tower": "a capsule rented for one night under {name}'s own name, and a folded blanket",
}
_WHY = (  # as they say it
    "I owed somebody a small sum. I was ashamed, so I took night work, to pay it back before anyone at home found out.",
    "I needed a few nights of being nobody's anything. I meant to call, and then it had been too long to call.",
    "I lost my job and I could not say it out loud. So I went out every evening as if I still had it.",
)
_SEX = {**dict.fromkeys(("brother", "father", "dad", "son", "husband", "uncle", "grandfather", "grandpa", "boyfriend", "nephew"), "man"),
        **dict.fromkeys(("sister", "mother", "mum", "mom", "daughter", "wife", "aunt", "grandmother", "grandma", "girlfriend", "niece"), "woman")}
_WHY_PET = "they followed somebody with warm food and got spoiled by strangers"


def _trace(m: dict, place: str) -> str:
    return (_PET_TRACE if m["kin"] in ("cat", "dog") else _TRACES[place]).format(name=m["name"] or f"the {m['kin']}")


def _it(place: str) -> str:
    return f"the {place}"


def open_for(session: Session, player_id: str) -> dict | None:
    m = session.missing.get(player_id)
    return m if m and m["step"] < 3 else None


def goal(m: dict) -> str:
    who = m["name"] or f"your {m['kin']}"
    return f"Find {who}. {'Ask around' if not m['step'] else 'Try ' + _it(m['trail'][m['step'] - 1])}."


def hear(session: Session, player_id: str, action: str) -> bool:
    """The player says who is gone. Their words about them are kept."""
    from narrator import episode  # lazy: it reads this package
    said = _said(action)
    if m := open_for(session, player_id):
        if re.search(r"\b(?:describe|wears?|wearing|tall|short|hair|years old|looks like)\b", said, re.I) and len(m["looks"]) < 160:
            more = re.sub(r"^.*?describe (?:him|her|them|it)\b[:,]?", "", said.lstrip("> "), flags=re.I)
            m["looks"] = " ".join([*m["looks"].split(), *more.split()])[:200]
        return False
    if (m := session.missing.get(player_id)) and _ALONG.search(said) and (not m["name"] or re.search(rf"\b(?:{re.escape(m['name'])}|him|her|them|it|me)\b", said)):
        m["along"] = True  # Haruko said yes and was not in the izakaya (live, 2026-12-31)
    hit = _LOOKS_FOR.search(said)
    if not hit or episode.on(session) or session.in_combat:
        return False
    kin = (hit["kin"] or hit["kin2"] or hit["kin3"]).lower()
    name = _NAMED.search(said) or _AFTER.search(said[hit.end():])
    how = " ".join((hit["how"] or hit["how2"] or hit["how3"] or "").split())
    places = [p for p in _TRACES if p != session.location]
    session.missing[player_id] = m = {
        "name": name[1] if name else "", "kin": kin, "looks": " ".join(said[hit.end():].strip(" .,").split())[:160], "step": 0,
        "trail": random.sample(places, 2), "why": _WHY_PET if kin in ("cat", "dog") else random.choice(_WHY),
        "young": bool(_YOUNG.search(f"{how} {kin} {said}")) and not _GROWN.search(said), "at": 0}
    session.active_objectives.insert(0, goal(m))
    return True


def step(session: Session, player_id: str, action: str, place: str | None) -> str:
    """What is true this turn when they ask or look: the note for the storyteller, or ""."""
    m = open_for(session, player_id)
    if not m or session.in_combat:
        return ""
    who, me = m["name"] or f"the {m['kin']}", session.characters[player_id].name
    said = _said(action)
    about = bool(_ASKS.search(said)) and (bool(m["name"]) and m["name"].lower() in said.lower() or m["kin"] in said.lower() or bool(re.search(r"\b(?:him|her|them|it)\b", said, re.I)))
    if m["step"] == 0:
        if not about:
            return ""
        m["next"] = 1
        return (f"Engine: {me} is looking for {who}. Somebody here saw {who} and says so out loud, plainly and kindly: alone, not hurt, walking toward {_it(m['trail'][0])}. "
                f"They name {_it(m['trail'][0])}. Nobody took {who}, and nobody wants anything for it.")
    here = m["trail"][m["step"] - 1]
    if place != here:
        return ""
    if m["step"] == 1:
        m["next"] = 2
        return (f"Engine: {who} was here. {me} finds {_trace(m, here)}. Somebody here says out loud where {who} was going next: {_it(m['trail'][1])}. "
                f"{who} is not here any more.")
    m["next"] = 3
    speaks = "comes running" if m["kin"] in ("cat", "dog") else f"speaks first, in their own voice, and says why: {m['why']}"
    return (f"Engine: {who} is here, alive and well. {me} sees them before they see {me}. {who} {speaks}. Nobody interrupts. What happens now is up to {me}: do not decide what "
            f"{me} feels, says or does.")


def tick(session: Session, player_id: str) -> None:
    """End of the turn: what was told is known now, also when the storyteller mumbled it."""
    from narrator import felt, promises  # lazy: they read this
    m = open_for(session, player_id)
    if not m or not m.pop("next", 0):
        return
    old = goal(m)
    m["step"] += 1
    who = m["name"] or f"your {m['kin']}"
    session.active_objectives = [o for o in session.active_objectives if o != old]
    if m["step"] < 3:
        session.active_objectives.insert(0, goal(m))
        if m["step"] == 1:
            felt.say(session, f"{who[0].upper()}{who[1:]} was seen on the way to {_it(m['trail'][0])}.")
        else:  # the storyteller forgot the trace one time in three
            found = _trace(m, m["trail"][0])
            felt.say(session, f"At {_it(m['trail'][0])}: {found}. Next stop: {_it(m['trail'][1])}.")
        return
    from narrator.cast import _player_turns
    m["at"] = _player_turns(session)
    promises.note(session, f"Find {who}", "done")
    if m["name"] and not m["young"] and m["kin"] not in ("cat", "dog") and m["name"] not in session.people:  # somebody now: they stay, answer and remember
        from narrator.movement import home_district
        session.people[m["name"]] = {"who": f"{session.characters[player_id].name}'s {m['kin']}, {_SEX.get(m['kin'], 'person')}", "what": f"was found: {m['why']}"[:160],
                                     "district": home_district(session.location), "place": session.location, "turn": m["at"], "weight": 2, "returned": None}
        session.present.append(m["name"])
    felt.say(session, f"You found {who}." if len(session.characters) == 1 else f"{session.characters[player_id].name} found {who}.")


def suggest(session: Session, player_id: str | None, wanted: str) -> str | None:
    for p, m in session.missing.items():
        if m["step"] < 3 and goal(m) == wanted and player_id in (None, p):
            who = m["name"] or f"my {m['kin']}"
            if not m["step"]:
                return f"I ask if anybody has seen {who}."
            there = m["trail"][m["step"] - 1]
            return f"I look for {who} here." if session.location == there else f"I go to {_it(there)}."
    return None


def line(session: Session) -> str:
    """For the storyteller and whoever answers: what is known, so nobody invents where they are."""
    out = []
    for p, m in session.missing.items():
        if p not in session.characters:
            continue
        me, who = session.characters[p].name, m["name"] or f"their {m['kin']}"
        she = {"woman": ", she", "man": ", he"}.get(_SEX.get(m["kin"], ""), "")
        about = f"{me}'s {m['kin']}{she}" + (f" ({m['looks']})" if m["looks"] else "")
        if m["step"] >= 3:
            pet = m["kin"] in ("cat", "dog")
            if m.get("home"):
                out.append(f"{who}, {about}, is home now, safe, in {me}'s room.")
                continue
            if m.get("along"):
                out.append(f"{who} is with {me} and goes where {me} goes.")
            if pet:
                out.append(f"{who} is a real {m['kin']}: sounds, no words.")
            out.append(f"{who}, {about}, has been found, safe." + (f" {who} {m['why'][5:]}." if pet else f" Asked why, {who} says: {m['why']} Asked to come home, {who} says yes and comes along."))
        else:
            known = f"The only thing anybody knows: {who} was seen going to {_it(m['trail'][m['step'] - 1])}." if m["step"] else f"Whoever has not seen {who} says so plainly."
            out.append(f"{me} is looking for {who}, {about}. Nobody is holding {who} and no one else here knows where they are. {known}")
    return " ".join(out)


def along(session: Session) -> list[str]:
    """Who walks with the players now, as somebody who can speak."""
    return [m["name"] for m in session.missing.values() if m["step"] == 3 and m.get("along") and not m.get("home") and m["name"] in session.people]


def came_home(session: Session, player_id: str) -> None:
    from narrator import felt  # lazy: it reads this
    m = session.missing.get(player_id)
    if m and m["step"] == 3 and m.get("along") and not m.get("home"):
        m["home"] = True
        felt.say(session, f"{m['name'] or 'Your ' + m['kin']} is home.")


def words_from_a_pet(session: Session, speaker: str, text: str) -> bool:
    """"Kuro: Mia! Mia! Wait!" said the cat (live, 2026-12-31)."""
    pets = {m["name"].lower() for m in session.missing.values() if m["kin"] in ("cat", "dog")} | {"cat", "dog"}
    return speaker.lower() in pets and not _SOUND.fullmatch(text)


def pet_away(session: Session) -> bool:
    """Still looking for it: it is not in the picture either."""
    return any(m["kin"] in ("cat", "dog") and m["step"] < 3 for m in session.missing.values())


def about(session: Session, lead: str) -> bool:
    """The engine keeps this goal. "See Sora at the shrine" stood beside it when he was already found (live, 2026-12-31)."""
    return any(m["name"] and re.search(rf"\b{re.escape(m['name'])}\b", lead) for m in session.missing.values())


def no_picture(session: Session) -> bool:
    """Somebody young is in the scene: no pictures of children."""
    from narrator.cast import _player_turns
    return any(m["young"] and (m["step"] == 3 and _player_turns(session) - m["at"] < 6 or m.get("next") == 3) for m in session.missing.values())
