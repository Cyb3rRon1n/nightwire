"""Before narration: does the action lean on something that isn't there? (spec 2026-12-27-is-it-possible-design.md)

Tried 2026-12-27: a rocket launcher, 50,000 in cash, a deed and an absent Captain Ide were all played as real. The model
only lists what the action uses (a clever argument sways a model that decides: arXiv 2607.02802); the code looks each
thing up. Small everyday things are declared as you go, up to a limit (Blades in the Dark's load). Any failure, or a
claim without a real quote, lets the turn go ahead.
"""

import re
from dataclasses import dataclass, field

from engine.session import Session
from narrator.cast import _named
from narrator.referee import _squash
from narrator.risk import _close
from narrator.world import kuroshio
from ruleset.cyberware import CHROME

EVERYDAY_PER_NIGHT = 3
_STORY_LINES = 16  # how far back a thing the story showed still counts as there
_SYSTEM = "You check short sentences from a tabletop RPG player. Answer only from what the sentence says."
_QUESTION = (
    "List what the player's action relies on already being there.\n"
    "carried: an object the player takes out, wears, uses, shows or hands over as their own.\n"
    "in_place: an object in the room or street that the player picks up or uses.\n"
    "person: someone the player talks to, touches or acts on right now, face to face. Not someone they only mention, "
    "look for, go to, call or write to.\n"
    "Leave out body parts, clothes, words, plans, and things the player asks for, wants or looks for. "
    "quote copies the exact words from the action. thing names it in one to three words. everyday is true only for cheap "
    "common things almost anyone could have (a pen, a lighter, a coin, a napkin, a chair), false for weapons, valuables, "
    "documents, keys, badges and special equipment. An empty list is fine.")
SCHEMA = {"type": "object", "properties": {"uses": {"type": "array", "maxItems": 5, "items": {
    "type": "object", "properties": {
        "quote": {"type": "string"}, "thing": {"type": "string"},
        "kind": {"type": "string", "enum": ["carried", "in_place", "person"]}, "everyday": {"type": "boolean"}},
    "required": ["quote", "thing", "kind", "everyday"], "additionalProperties": False}}},
    "required": ["uses"], "additionalProperties": False}

# Never everyday, whatever the model says.
_NEVER_EVERYDAY = re.compile(
    r"\b(?:gun|guns|pistol|rifle|shotgun|launcher|rocket|grenade|bomb|explosives?|sword|katana|blade|machete|taser|emp|"
    r"deed|contract|warrant|badge|passport|keys?|keycard|passcode|gold|diamonds?|drone|car|bike|motorcycle|helicopter|"
    r"armou?r|cyberdeck|deck|serum|antidote|schematics?|ledger)\b", re.I)
_BIG_MONEY = re.compile(
    r"\d{2,3}[, ]?\d{3}\b|\b\d{2,}\s?k\b|\b(?:ten|[a-z]+teen|[a-z]+ty|hundred)[ -](?:\w+[ -])?thousand|\bmillions?\b|"
    r"\bfortune\b|\b(?:briefcase|suitcase|bag|stack)s? (?:full )?of (?:cash|money|yen)", re.I)
_CLAIMS_RICHES = re.compile(r"\bi(?:['’]ve got| have| got| pay| hand over| pull out| take out| put down)\s+(?:\w+\s+){0,2}?(?:millions?|billions?|\d{1,3}(?:[, ]?\d{3}){2,})\b", re.I)
_MONEY = {"cash", "money", "yen", "coin", "coins", "bills", "note", "notes"}
_TITLES = {"Captain", "Mama", "Old"}
_FILLER = {"a", "an", "the", "my", "of", "own", "some", "old", "little", "pack", "roll", "spare", "his", "her", "their", "it"}


# "where I can find Captain Ide", "that Saeko is coming", "I call Jun": talked about or far away, not claimed to be here.
_ONLY_MENTIONED = re.compile(
    r"\b(?:where|that|about|if|whether|who|whose|what|when|why|how|than|for|like|as|call|phone|text|message|write|ring|"
    r"find|remember|mention|name|imagine|\w+'s)\b(?! right here)", re.I)
# Wanting a thing is not having it ("I need a weapon. Where can I buy one?").
_WANTED = re.compile(r"\b(?:(?:need|want|wish for|could use)(?! to\b)|(?:want|would like|['’]d like|plan|hope) to (?:give|get|make|bring)|buy|borrow|rent|order|find|(?:look|looking|search|searching|ask|asking|beg|"
                     r"shop|shopping)(?: \w+){0,3} for)\b(?: \w+){0,4}\s*$", re.I)
# Read by code: asked for "powers", the model listed trust, winning and a pocket check (beginner playtest 2026-12-27).
_POWER = re.compile(
    r"\bi (?:\w+ )?(?:fly|levitate|teleport|turn (?:myself )?invisible|become invisible|vanish into thin air)\b|"
    r"\b(?:stop|freeze|rewind|turn back) time\b|\bread (?:\w+'?s?'? ){1,3}(?:mind|minds|thoughts)\b|"
    r"\b(?:walk|run|step|pass|phase|go) (?:straight |right )?through (?:the |a )?(?:solid |brick |back )?walls?\b", re.I)
# "I become the emperor of Japan." got a whole turn about somebody else's status light (live, 2027-01-01).
_GRAND = re.compile(r"\bI(?:['’]m| am| become| am now|['’]m now| declare myself| crown myself)\s+(?:now\s+)?(?:the\s+|an?\s+)?(?:new\s+)?"
                    r"(emperor|empress|king|queen|god|goddess|president|prime minister|shogun|ruler|mayor|chosen one|superhero|dragon|vampire|wizard)\b(?!['’])", re.I)


def grand(action: str) -> str:
    """The note for a claim nobody in the street can take seriously: it gets an answer, and it changes nothing."""
    m = _GRAND.search(_QUOTED.sub(" ", action))
    return (f"\n\nEngine: that is only what they say; they are no {m[1].lower()} and nobody treats them as one. Somebody right here heard it: "
            "show that person's face, then give them one dry, funny line back, about the claim. Nobody kneels, pays or obeys.") if m else ""


# A lie about having something is talk, and the dice judge it ("I bluff that I have a gun under the table").
_TALK = re.compile(r"\b(?:bluff|pretend|lie|claim|act like|act as if|make (?:him|her|them) think|"
                   r"(?:say|tell|swear|insist|warn|convince|hint)\b[^.;]*?\b(?:i have|i've got|i carry|i own|there's|there is))\b", re.I)
_MAKES = re.compile(r"\b(?:write|wrote|writing|draw|drew|sketch|paint|painted|fold|folded|scribble|compose)\b", re.I)
_FIXTURES = ((r"karaoke|club|stage", {"microphone", "mic", "tambourine", "songbook", "piano", "remote"}),
             (r"izakaya|noodle", {"cup", "bowl", "bottle", "chopstick", "napkin", "glass", "plate", "menu", "broom", "apron", "towel"}),
             (r"clinic", {"bandage", "blanket", "towel", "cup"}), (r"garage|workshop|bike", {"wrench", "screwdriver", "rag", "toolbox"}),
             (r"shrine", {"incense", "candle", "charm", "broom", "bell"}))
_MADE = {"page", "poem", "note", "letter", "drawing", "sketch", "picture", "painting", "song", "list", "portrait", "crane", "card", "haiku", "map"}
# What somebody does with their evenings is part of who they are: "my old guitar" was there in one game and refused in the next (live, 2027-01-02).
_HOBBY = re.compile(r"\b(?:guitar|ukulele|violin|fiddle|flute|harmonica|saxophone|sax|trumpet|accordion|shamisen|drum(?:stick)?s?|tambourine|camera|sketch ?book|notebook|diary|journal|paints?|paintbrush|brush(?:es)?|spray can|chalk|"
                    r"crayons?|pencils?|knitting|yarn|needlework|skateboard|roller ?skates|yo-?yo|juggling balls|kite|book|novel|comic|tarot(?: cards| deck)?|playing cards|dice|chess ?(?:set|board)|shogi ?(?:set|board)|harmonium|kalimba)\b", re.I)
# Things that are never something in a pocket.
_NOT_THINGS = {"number", "name", "noodle", "food", "meal", "drink", "tea", "sake", "beer", "action", "voice", "hand", "face"}


@dataclass
class Needs:
    missing: list[str] = field(default_factory=list)   # what to tell the player
    everyday: list[str] = field(default_factory=list)  # small things the player now has on them


def _words(text: str) -> set[str]:
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in _squash(text).split()} - _FILLER


def _story(session: Session) -> str:
    """What the narrator showed lately, not what the player claimed."""
    actors = tuple(f"{pid}: " for pid in session.characters)
    return "\n".join([l for l in session.log if not l.startswith(("[", *actors))][-_STORY_LINES:])


def _claimed_here(action: str) -> list[str]:
    """World people the action talks to or touches: named, with nothing before the name that only mentions them."""
    found = []
    for person in {n.name: n for n in kuroshio().npcs}.values():
        words = [person.name, *person.aliases, *(w for w in person.name.split() if len(w) >= 3 and w not in _TITLES)]
        at = min((m.start() for w in words for m in re.finditer(rf"\b{re.escape(w)}\b(?!['’]s\b)", action, re.I)), default=None)
        if at is not None and not _ONLY_MENTIONED.search(re.split(r"[.;!?]|\bthen\b", action[:at])[-1]):
            found.append(person.name)
    return found


def _on_them(thing: str, action: str) -> bool:
    """The player says it is theirs ("my lighter", "I take out a pen"); a napkin or a spoon belongs to the place."""
    last = re.escape(_squash(thing).split()[-1])
    return not _words(thing) & _NOT_THINGS and bool(re.search(
        rf"\bmy (?:\w+ ){{0,2}}{last}|\b(?:take|pull|dig|fish|whip|get) (?:out )?(?:\w+ ){{0,3}}{last}|{last} (?:out of|from) my\b",
        _squash(action)))


def shown(item: str, story: str) -> bool:
    return bool(_words(item) & _words(story))


def keep_everyday(session: Session, player_id: str, things: list[str]) -> None:
    """A small thing the player declared is now something they carry, and counts toward tonight's limit."""
    things = [t for t in things if not re.fullmatch(r"(?:\w+ )?(?:collar|sleeves?|hood|pockets?|cuffs?|lapels?|hem|zipper|laces)", t.strip(), re.I)]  # "I pull my collar up" (live, 2027-01-02)
    if not things:
        return
    night, count = session.everyday.get(player_id, [session.night, 0])
    session.everyday[player_id] = [session.night, (count if night == session.night else 0) + len(things)]
    session.characters[player_id].inventory += things
    session.log.append(f"[everyday: {', '.join(things)}]")


def _owns(session: Session, player_id: str, thing: str) -> bool:
    c = session.characters[player_id]
    want = _words(thing)
    have = [*c.inventory, *(f"{CHROME[i].name} {CHROME[i].description}" for i in c.chrome if i in CHROME)]
    return any(want & _words(h) for h in have)


def sort_out(session: Session, player_id: str, action: str, uses: list, moved: bool = False) -> Needs:
    """Looks up each thing the action uses. `moved`: the action itself brought the player here."""
    needs, said = Needs(), _squash(action)
    story = "\n".join([_story(session), *session.active_objectives])  # what they were sent for is really there
    night, count = session.everyday.get(player_id, [session.night, 0])
    used_up = count if night == session.night else 0
    for use in uses if isinstance(uses, list) else []:
        quote, thing = _squash(str(use.get("quote", ""))), " ".join(str(use.get("thing", "")).split())[:40]
        kind = use.get("kind")
        if re.match(r"(?:every|any|no)(?:thing|body|one)\b|(?:all|whatever) i\b", thing, re.I):
            continue  # "You reach for the everything I have" (live, 2026-12-31)
        if not thing or not quote or not _close(quote, said):
            continue
        if kind != "person" and not _words(thing) & _words(action):  # the model's own word ("inventory"), not the player's
            continue
        at = said.find(_squash(thing))
        before = re.split(r" (?:then|and then) ", said[:at])[-1] if at >= 0 else ""
        if kind != "person" and (_TALK.search(before) or _WANTED.search(before)):
            continue
        if kind == "person":
            here = {*session.present, *_named(story, session)}
            if not moved:
                needs.missing += [f"{n} isn't here. {_find(session, n)}" for n in _claimed_here(action) if n not in here]
            continue
        if re.search(rf"\b(?:everybody|everyone|they|he|she|people|who)\s+{re.escape(thing)}\b", action, re.I):
            continue  # "everybody bows": something they do, not a thing ("You reach for the bows", test game 2026-12-29)
        if re.search(rf"\b(?:let|hear|watch|see)s?\s+(?:\w+\s+)?\w+\s+{re.escape(thing)}\b", action, re.I):
            continue  # "I let it ring": the phone does that ("You reach for the ring", live 2026-12-30)
        if re.search(rf"\bi\s+(?:\w+ly\s+)?{re.escape(thing)}\b", action, re.I):
            continue  # right after "I" it is what they do: "You reach for the punch" (live, 2027-01-01)
        if any(re.search(place, session.location or "", re.I) and _words(thing) & things for place, things in _FIXTURES):
            continue  # "I hand Bo the microphone", in a karaoke box, had no microphone (live, 2027-01-01)
        if _words(thing) & _MADE and _MAKES.search(" ".join([action, *[l for l in session.log if l.startswith(f"{player_id}: ")][-6:]])):
            continue  # "I write it down and give Mama Sato the page." (live, 2027-01-01)
        if _words(thing) <= {"pocket", "purse"}:
            continue  # "I pick the pocket of a rich man" (test games 2026-12-29)
        if re.search(r"\b(?:what|stole|stolen|loot)\b", thing, re.I):
            if "You have nothing stolen on you yet." not in needs.missing and not _owns(session, player_id, "stolen"):
                needs.missing.append("You have nothing stolen on you yet.")
            continue
        if (gone := _with_hachi(session, player_id, thing)):
            needs.missing.append(gone)
        elif _BIG_MONEY.search(f"{quote} {thing}"):
            needs.missing.append("You don't have that kind of money on you.")
        elif _owns(session, player_id, thing) or shown(thing, story):
            continue
        elif re.search(rf"{_VERB_BEFORE}{re.escape(thing)}\b", action, re.I):
            continue  # "to find", "will help": something to do, not something to have
        elif kind == "in_place" and not _NEVER_EVERYDAY.search(f"{quote} {thing}"):
            continue  # a bar has a bar: furniture the story hasn't mentioned is fair, a machine gun is not
        elif not (use.get("everyday") or _HOBBY.search(thing) and _on_them(thing, action)) or _NEVER_EVERYDAY.search(f"{quote} {thing}"):
            needs.missing.append(f"There's no {thing} here." if kind == "in_place"
                                 else f"You reach for the {thing}, but it isn't there. You'd have to get hold of it first.")
        elif kind == "carried" and not _words(thing) & _MONEY and _on_them(thing, action):
            if used_up + len(needs.everyday) < EVERYDAY_PER_NIGHT:
                needs.everyday.append(thing)
            else:
                needs.missing.append(f"No {thing}: your pockets have given up enough for one night.")
    if (m := _CLAIMS_RICHES.search(action)) and not _TALK.search(action[:m.end()]):  # a million yen went by unseen (live, 2026-12-31)
        needs.missing.append("You don't have that kind of money on you.")
    if (m := _POWER.search(action)) and not _TALK.search(action[:m.start()]):
        needs.missing.append("No body can do that, chrome or not.")
    needs.missing = list(dict.fromkeys(needs.missing))
    return needs


# Words said out loud claim nothing: 'I say to Mama Sato: "I will find him. I promise."' was refused for want of a
# "find" (live, 2026-12-29).
_QUOTED = re.compile(r'["“][^"“”]*["”]')
_ONLY_TALK = re.compile(r"^\W*(?:i\s+)?(?:say|ask|tell|whisper|shout|promise|answer|reply|call|warn|thank|greet)\b[^.!?]{0,60}$", re.I)
# A question needs nothing in hand: "I ask the customer what the broken thing means to them" was refused for want of a thing (live, 2027-01-01).
_ONLY_ASKS = re.compile(r"^\W*(?:i\s+)?ask\b(?:(?!\b(?:and|then|while)\b)[^.!?;])*[.!?]*\s*$", re.I)
_VERB_BEFORE = r"\b(?:will|won't|'ll|’ll|to|can|can't|could|would|should|must|let me|going to)\s+(?:\w+ly\s+)?"


async def check(client, session: Session, player_id: str, action: str, moved: bool = False) -> Needs:
    if _QUOTED.search(action):
        action = _QUOTED.sub("", action).strip(" >:,.")
        if not action or _ONLY_TALK.match(action):
            return Needs()
    if _ONLY_ASKS.match(action.lstrip("> ")):
        return Needs()
    try:
        answer = await client.judge([{"role": "system", "content": _SYSTEM}, {"role": "user", "content":
                                     f"Action: {action}\n\n{_QUESTION}"}], SCHEMA)
        return sort_out(session, player_id, action, answer.get("uses", []), moved)
    except Exception:  # a failed check must never block the turn
        return Needs()


def _with_hachi(session, player_id: str, thing: str) -> str:
    """Jun's case before it is handed over: say who has it."""
    from narrator import first_job, promises  # lazy, as elsewhere here
    if (promises.FIRST_JOB not in session.active_objectives or not re.search(first_job._THING, thing, re.I)
            or _owns(session, player_id, thing)):
        return ""
    return "Hachi still has Jun's case." + ("" if "Hachi" in session.present else f" {_find(session, 'Hachi')}")


def _find(session, name: str) -> str:
    """Where to look: "You'd have to find them first" was a dead end (test game 2026-12-29)."""
    from narrator import clock  # lazy, as elsewhere here
    if at := clock.where(session, name):
        return f"At this hour, try the {at}."
    home = next((n.home for n in kuroshio().npcs if n.name == name), None)
    return f"Try asking around {home}." if home else "You'd have to find them first."


def answer(missing: list[str], action: str = "") -> str:
    """Said by the engine, not the narrator: told that something wasn't there, qwen3:8b still let Mama Sato take the
    50,000 and gave the absent Captain Ide a smirk (2 of 4 full turns, 2026-12-27)."""
    if len(action.split()) == 1:  # "You reach for the asdfgh" (test game 2026-12-29)
        return "I don't follow that. Say what your character does, or tap a suggestion."
    return f"{' '.join(missing)} What do you do instead?"
