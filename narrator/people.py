"""Emerging characters: an unnamed walk-on the player deals with directly gets a name from the district's list, joins
the cast, remembers what happened, and can come back (Starforged's connections, Mythic's weighted Characters List,
Shadow of Mordor's Nemesis). See docs/superpowers/specs/2026-11-22-emerging-characters-design.md."""

import random
import re
import tomllib
import zlib
from functools import cache
from pathlib import Path

from engine.session import Session
from narrator import memory, promises
from narrator.cast import _player_turns
from narrator.world import _normalize, _where, kuroshio

MAX_PEOPLE, MAX_WEIGHT, RETURN_GAP = 12, 3, 20
_WHO_MAX, _WHAT_MAX = 40, 80
# Words that describe half the city: never enough on their own to say two walk-ons are one person.
_GENERIC = {"with", "that", "this", "from", "into", "their", "them", "person", "people", "someone", "guy", "woman",
            "young", "old", "man", "street", "stranger", "hand", "hands", "face", "coat", "jacket", "kid", "girl", "boy",
            "worker", "vendor", "driver", "local", "tall", "short", "thin", "burned", "scarred", "drunk", "angry"}


# What an invented person has on their mind. With nothing in their heads they spoke in fog: "You owe the debt of the dead" (beginner game,
# 2026-12-30). Small, true things, that a player can ask about or help with and that promise no secret.
_MINDS = ("their shift starts in an hour and they have not slept", "the rent went up again and they are two weeks behind", "their brother is late home from the late shift",
          "their left hand's chrome is slow in the cold and the clinic is dear", "they lost a good umbrella and suspect the noodle stall", "they are saving for a train ticket out and keep spending it",
          "their boss pays in meal tickets this month", "the lift in their building has been broken since autumn", "they won a little at pachinko and want to tell somebody",
          "their neighbour's fan rattles all night", "they cook better than this place and know it", "a repo crew stood on their stairs yesterday, for somebody else",
          "they fix radios and are waiting for one part", "their daughter passed an exam and nobody at work asked", "they missed the last train and are killing time", "their knee says there is more rain coming")


def mind(session: Session, name: str) -> str:
    """One each, the same whenever they are met."""
    for m in session.missing.values():  # asked why he never called, Sora spoke of a broken lift (live, 2026-12-31)
        if m["name"] == name:
            return m["why"]
    if own := session.people.get(name, {}).get("trouble"):  # narrator/kindness.py: his mother forgot his name, and then it was the lift (live, 2027-01-02)
        return own
    return _MINDS[zlib.crc32(f"{session.session_id} {name}".encode()) % len(_MINDS)]


def own_name(session: Session, speaker: str, text: str, action: str) -> str:
    """Asked his name, Daisuke said "Tetsu.", the man beside him (live, 2026-12-31)."""
    if speaker not in session.people or not re.search(r"\bnames?\b|\bwho (?:are you|he is|she is|they are)\b", action, re.I):
        return text
    m = re.match(r"((?:I['’]m |I am |(?:My )?name['’]s |My name is |They call me |Call me )?)([A-ZŌŪ][\w'’-]+)(?=[.,!]|$)", text)
    others = {n.split()[0] for n in (*session.people, *(n.name for n in kuroshio().npcs))} - {speaker.split()[0]}
    return f"{m[1]}{speaker.split()[0]}{text[m.end():]}" if m and m[2] in others else text


@cache
def names() -> dict[str, list[str]]:
    return tomllib.loads((Path(__file__).parent / "worlds" / "names.toml").read_text(encoding="utf-8"))


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9āēīōū]+", text.lower()) if len(w) >= 4 and w not in _GENERIC}


def split(answer: str) -> tuple[str, str] | None:
    """ "dockworker with a burned hand: Rin helped him lift a crate" -> (who, what)."""
    who, sep, what = answer.partition(":")
    who, what = promises._cap(" ".join(who.split()), _WHO_MAX), promises._cap(" ".join(what.split()), _WHAT_MAX)
    return (who, what) if sep and who and what else None


_NOT_ONE_PERSON = {"voice", "voices", "shadow", "shadows", "silhouette", "footsteps", "crowd", "crew", "gang"}


def one_person(who: str) -> bool:
    """Soak 2026-11-22: "A voice calls out from the shadows" and "security enforcers" became people. A voice or a
    shadow isn't someone you dealt with, and a group isn't one person."""
    if re.fullmatch(r"\W*(?:your |the |their )?(?:mother|mom|mum|mama|father|dad|papa)\W*", who, re.I):
        return False  # the player's own, already in the phone: Mom became a walk-on called Fumi (live, 2027-01-02)
    head = re.findall(r"[a-z0-9āēīōū]+", re.split(r"\b(?:with|who|from|in|at|on|by)\b", who.lower())[0])
    return not (set(head) & _NOT_ONE_PERSON or (head and re.search(r"[^s]s$", head[-1])))


def grounded(session: Session, who: str, scene: str) -> bool:
    """The walk-on's head word ("dockworker" in "dockworker with a burned hand") is in the scene, and "who" isn't
    someone who already has a name (review 2026-11-22: "Old Hara" would become a second persona)."""
    said = set(re.findall(r"[a-z0-9āēīōū]+", scene.lower()))
    head = re.split(r"\b(?:with|who|from|in|at|on|by)\b", who.lower())[0]
    if not one_person(who):
        return False
    words = set(re.findall(r"[a-z0-9āēīōū]+", head)) - _GENERIC - {"a", "an", "the"}
    if not words:  # "man with sake breath" (soak 2026-11-22): a plain head, so its own details must be in the scene
        words = {w for w in re.findall(r"[a-z0-9āēīōū]+", who.lower()) if len(w) >= 4} - _GENERIC
    if not words:  # a bare "man" (soak 2026-11-24): nothing but the plain head is left, so the scene must say it
        words = set(re.findall(r"[a-z0-9āēīōū]+", head)) - {"a", "an", "the"}
    return bool(words & said) and not has_a_name(session, who)


_SOMEONE = {"him", "her", "them", "he", "she", "they", "guy", "man", "woman", "kid", "someone", "somebody", "stranger",
            "person"}


def dealt_with(who: str, action: str) -> bool:
    """The player's action is aimed at a person: it names "who" or refers to someone (soak 2026-11-22: the referee
    promoted a "noren curtain" on "I step off the Ring Line at Ikebe Low and look around.")."""
    did = set(re.findall(r"[a-z0-9āēīōū]+", action.lower()))
    named = {w for w in re.findall(r"[a-z0-9āēīōū]+", who.lower()) if len(w) >= 4} - _GENERIC
    return bool(did & (_SOMEONE | named))


def has_a_name(session: Session, who: str) -> bool:
    """ "who" names someone already known (a world NPC, a contact, someone on the roster, a player)."""
    known = {w for n in _taken(session) for w in re.findall(r"[a-z0-9āēīōū]+", n.lower()) if len(w) >= 3}
    said = set(re.findall(r"[a-z0-9āēīōū]+", who.lower()))
    cut = {w.lower() for w in re.findall(r"\b[A-Z][a-zāēīōū]{4,}\b", who)}  # "Watar, the shrine keeper" became a second man (live, 2026-12-30)
    return bool(said & known) or any(k.startswith(w) and len(k) - len(w) <= 2 for w in cut for k in known)


def _district(session: Session) -> str | None:
    d = _where(kuroshio(), session.location)[1]
    return d.name if d else None


def _taken(session: Session) -> set[str]:
    contacts = {c["name"] for p in session.phone.values() for c in p.get("contacts", {}).values()}
    players = {c.name for c in session.characters.values()}
    return {*session.people, *session.npc_memory, *(n.name for n in kuroshio().npcs), *contacts, *players}


# Names that say man or woman to a reader; the rest fit anyone. A "man in a hoodie" became Tomoe (playtest 2026-12-27).
_MENS = {"Goro", "Daisuke", "Tetsu", "Yasu", "Bunta", "Shin", "Jin", "Takumi", "Seiji", "Gen", "Shiro"}
_WOMENS = {"Tomoe", "Fumi", "Okiku", "Rika", "Momo", "Ayane", "Sumi", "Tama", "Oyuki", "Ume"}


def _wrong_names(who: str) -> set[str]:
    words = set(re.findall(r"[a-z]+", who.lower()))
    man, woman = words & {"man", "boy", "guy", "his", "salaryman"}, words & {"woman", "girl", "lady", "her", "hostess"}
    return _WOMENS if man and not woman else _MENS if woman and not man else set()


def _fresh_name(session: Session, district: str | None, who: str = "") -> str | None:
    taken = {w for n in _taken(session) for w in _normalize(n).split()}  # first names too: "Goro" is Goro Bessho
    pools = [names().get(district or "", []), *names().values()]
    wrong = _wrong_names(who)
    return next((n for pool in pools for n in pool if _normalize(n) not in taken and n not in wrong), None)


def find(session: Session, who: str) -> str | None:
    """Someone on the roster from this district whose description shares a real word with this one."""
    here, words = _district(session), _words(who)
    # "man", and a turn later "man" again: no real word to go by, so the same man got a second name (live, 2026-12-31).
    now = _player_turns(session)
    if same := [n for n, p in session.people.items() if p["who"].lower() == who.lower() and p["district"] == here and now - p["turn"] <= 3]:
        return max(same, key=lambda n: session.people[n]["turn"])
    scores = {n: len(words & _words(p["who"])) for n, p in session.people.items() if p["district"] == here}
    best = max(scores, key=scores.get, default=None)
    return best if best and scores[best] >= 1 and list(scores.values()).count(scores[best]) == 1 else None


def the_one_here(session: Session, action: str) -> str | None:
    """ "Help him up": a pronoun means the one walk-on already in the scene (soak 2026-11-24: the referee described
    Daisuke as "man with sharp eyes" the turn after "man with a blade", and he became a second person)."""
    if not re.search(r"\b(?:him|her|them)\b", action.lower()):
        return None
    here = [n for n in session.present if n in session.people]
    if len(here) == 1:
        return here[0]
    if any(n not in session.people for n in session.present):
        return None
    # One man at the docks became Tetsu, then Yasu, then Bunta, in three fights running (live, 2026-12-31): the one just dealt with.
    from narrator.speakers import gender  # lazy: it reads this
    other = "male" if re.search(r"\bher\b", action.lower()) else "female" if re.search(r"\bhim\b", action.lower()) else ""
    now = _player_turns(session)
    lately = [n for n, p in session.people.items() if now - p["turn"] <= 2 and p.get("place") == session.location and gender(session, n) != other]
    return max(lately, key=lambda n: session.people[n]["turn"], default=None)


_NOBODY = {"you", "system", "narrator", "engine", "player", "someone", "nobody"}  # Ruth's sheet listed "Fumi, system"
_ANIMAL = re.compile(r"\b(?:cat|dog|rat|crow|fox|bird|kitten|puppy)$", re.I)  # the cat on the stairs became "Daisuke" (live, 2026-12-29)


def meet(session: Session, who: str, what: str) -> str | None:
    """A walk-on the player dealt with: raise an existing person's weight, or name a new one. Returns the name."""
    if _normalize(who) in _NOBODY or _ANIMAL.search(who.strip()):
        return None
    if re.search(r"\b(?:figure|silhouette|shape)\b", who, re.I) and any(n not in session.people for n in session.present):
        return None  # the "lone figure" on the pier was Hachi; named Okiku, she answered for her (live, 2027-01-02)
    from narrator import episode, pets  # lazy: it reads this
    if pets.is_one(session, who):
        return None  # Biscuit the robot dog became "Yasu" overnight (live, 2027-01-02)
    if episode.plays(session, who):  # "the pawnbroker" of a written night became Rika halfway (live, 2026-12-29)
        return None
    now = _player_turns(session)
    name = find(session, who)
    if name:
        p = session.people[name]
        p.update(weight=min(MAX_WEIGHT, p["weight"] + 1), turn=now, what=what)
    else:
        district = _district(session)
        from narrator.speakers import gender  # lazy: it reads this
        lately = " ".join([l for l in session.log if not l.startswith("[")][-5:])
        sex = {"female": " woman", "male": " man"}.get(gender(session, who, lately) or "", "")
        name = _fresh_name(session, district, who + sex)
        if name is None:
            return None
        session.people[name] = {"who": who, "what": what, "district": district, "place": session.location,
                                "turn": now, "weight": 1, "returned": None}
        session.log.append(f"[person: {name} = {who}]")
        while len(session.people) > MAX_PEOPLE:
            gone = min((n for n in session.people if n != name),
                       key=lambda n: (session.people[n]["weight"], session.people[n]["turn"]))
            promises.note(session, f"{gone}, the {session.people.pop(gone)['who']}", "lost touch")
            session.present = [n for n in session.present if n != gone]
    memory.remember(session, name, what, memory.NOTABLE)
    if name not in session.present:
        session.present.append(name)
    return name


def label(session: Session, name: str) -> str:
    """ "Goro (dockworker with a burned hand)" for a person, else the name."""
    p = session.people.get(name)
    return f"{name} ({p['who']})" if p else name


def comeback(session: Session) -> str | None:
    """Who returns: this district's people first, then anyone, weighted by how much they matter; not twice in 20."""
    now = _player_turns(session)
    # Not someone standing right here, and not someone just met (review 2026-11-22).
    ready = [n for n, p in session.people.items() if n not in session.present and now - p["turn"] >= RETURN_GAP
             and (p["returned"] is None or now - p["returned"] >= RETURN_GAP)]
    here = [n for n in ready if session.people[n]["district"] == _district(session)]
    pool = here or ready
    if not pool:
        return None
    return random.choices(pool, weights=[session.people[n]["weight"] for n in pool])[0]
