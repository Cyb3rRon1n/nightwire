"""What each player wants from the game: to see the city, solve cases, serve in a unit or live by crime. Test games
2026-12-29: a player who said "I just want to wander" got a voice in the earpiece, Jun's job on top of the list and two guards.
Data in worlds/aims.toml; no model calls. Nothing chosen = the game as it always was."""

import re
import tomllib
from functools import cache
from pathlib import Path

from engine import phone
from engine.session import Session
from narrator import climb, crimescene, episode, found, loot, makeover, missing, own, promises
from narrator.world import kuroshio

_PATH = Path(__file__).parent / "worlds" / "aims.toml"
_NO_THE = {"Kuroshio Docks", "Security command", "Mama Sato's izakaya"}
_ORDERS = re.compile(r"\b(?:(?<!i )(?<!and )(?<!we )orders?(?! (?:a|an|the|some|two|three|another|food|tea|noodles|ramen)\b)|report(?:ing)? (?:for duty|in|back)|assignments?|next (?:job|mission|task)|something worth|who (?:else )?needs (?:help|somebody|someone|me|a hand))\b", re.I)


@cache
def aims() -> dict[str, dict]:
    world = kuroshio()
    people, places = {n.name for n in world.npcs}, {p.name for p in (*world.places, *world.districts)} | {"Mama Sato's izakaya"}
    out = {}
    for a in tomllib.loads(_PATH.read_text(encoding="utf-8"))["aim"]:
        if a["sender"] not in people:
            raise ValueError(f"aim {a['id']!r}: unknown sender")
        for t in a.get("task", []):
            if t["at"] not in places or not all(k in t["line"].lower() for k in t["key"]):
                raise ValueError(f"aim {a['id']!r}: task {t['goal']!r} has an unknown place or misses its key words")
        out[a["id"]] = {**a, "says": [re.compile(s, re.I) for s in a["says"]]}
    return out


@cache
def goals() -> frozenset[str]:
    return frozenset((*own.GOALS, *climb.goals(), *(g["goal"] for a in aims().values() for g in (a, *a.get("task", [])))))


def background(goal: str) -> bool:
    """Seeing the city never pushes ahead of what the player is doing now."""
    return any(a.get("calm") and a["goal"] == goal for a in aims().values())


_UNEASY = re.compile(r"\bnot supposed to be (?:up |down )?here\b|\btrespass|\b(?:is|are|['’]s|been) (?:following|watching) you\b|\byou don['’]t belong\b", re.I)


def at_ease(session: Session, text: str) -> str:
    """Nobody sends a sightseer away: guards and auditors did it four times in two test games (2026-12-29)."""
    text = episode.tame(session, text)
    if not calm(session):
        return text
    return " ".join(s for s in re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", text) if not _UNEASY.search(s)) or text  # a stale line beats an empty turn


def of(session: Session, player_id: str) -> dict | None:
    c = session.characters.get(player_id)
    return aims().get(c.aim) if c else None


def calm(session: Session) -> bool:
    """Everybody at the table is here to look around."""
    return bool(session.characters) and all((of(session, p) or {}).get("calm") for p in session.characters)


def took_up(goal: str, action: str) -> bool:
    """The player asked about it or said they would do it."""
    # Its things, not its names: sitting down at Mama Sato's counter is no yes to "Ask Mama Sato about the eel".
    words = set(re.findall(r"\b[a-z]\w{3,}", goal)) - {"find", "look", "talk", "meet", "with", "about", "from", "that", "this", "help", "learn", "where", "what", "your"}
    return any(w.rstrip("s") in action.lower() for w in words)


def hello(session: Session, player_id: str) -> None:
    """The first text and goal of this kind of evening."""
    a, c = of(session, player_id), session.characters[player_id]
    if a["id"] == "climb" and player_id not in session.climbs:
        climb.begin(session, player_id)
    text = a["hello"].format(first=c.name.split()[0])
    phone.add_contact(session, player_id, a["sender"])
    phone.post(session, player_id, a["sender"], a["sender"], text, phone.phone_of(session, player_id)["turn"])
    session.log.append(f"[phone: {a['sender']}: {text}]")
    if a["goal"] not in session.active_objectives:
        session.active_objectives = [*session.active_objectives, a["goal"]][-promises.MAX_OBJECTIVES:]


def hear(session: Session, player_id: str, action: str) -> None:
    """Said in the story: "I am a detective." It changes what comes their way from now on."""
    c = session.characters.get(player_id)
    new = next((k for k, a in aims().items() if any(p.search(action) for p in a["says"])), None)
    if c is None or new is None or new == c.aim or episode.on(session):  # one job that night
        return
    old, c.aim = aims().get(c.aim), new
    if old and not any(o.aim == old["id"] for o in session.characters.values()):  # "I quit the army", and its orders went on (test game 2026-12-29)
        left = {g["goal"] for g in (old, *old.get("task", []))}
        session.active_objectives = [o for o in session.active_objectives if o not in left]
    if promises.FIRST_JOB in session.active_objectives and len(session.characters) == 1:
        session.active_objectives = [o for o in session.active_objectives if o != promises.FIRST_JOB]
        promises.note(session, promises.FIRST_JOB, "turned down")
    hello(session, player_id)


def line(session: Session) -> str:
    """For the storyteller."""
    wants = " ".join(f"What this player wants: {c.name} {a['steer']}" for p, c in session.characters.items() if (a := of(session, p)))
    return " ".join(x for x in ("" if episode.on(session) else wants, climb.line(session), own.line(session), makeover.line(session), missing.line(session), found.line(session), crimescene.line(session), episode.line(session)) if x)


def next_task(session: Session, who: str) -> dict | None:
    """The work this person hands out now, to whoever asks: the first one not done yet."""
    tasks = [t for a in aims().values() if a["sender"] == who for t in a.get("task", [])]
    return next((t for t in tasks if t["goal"] not in session.tasks_done), None)


def wants_orders(action: str) -> bool:
    return bool(_ORDERS.search(action))


def risky(session: Session, action: str) -> bool:
    """A theft somebody ordered is never free."""
    return any(t.get("sneaky") and t["goal"] in session.active_objectives and session.location == t["at"] and _does(t, action)
               for a in aims().values() for t in a.get("task", []))


def _wants(session: Session, player_id: str) -> set[str]:
    a = of(session, player_id)
    return ({g["goal"] for g in (a, *a.get("task", []))} if a else set()) | (
        set(climb.goals()) if player_id in session.climbs else set()) | (
        set(own.GOALS) if player_id in session.venues or a and a["id"] == "own" else set())


def not_mine(session: Session, player_id: str | None) -> set[str]:
    """Goals only a friend at the table is after: Ben, who runs a stall, was sent up Ada's ladder (test game 2026-12-29)."""
    return set().union(*(_wants(session, p) for p in session.characters if p != player_id)) - _wants(session, player_id) if player_id else set()


def back_to(session: Session, player_id: str, tapped: str) -> str | None:
    """Friends share one scene: Ben opened his stall while "I carry the crates in" waited on Ada's screen, and she carried
    them there. A goal tapped after the group moved on happens where it belongs."""
    place = climb.place_of(session, player_id, tapped) or own.place_of(session, player_id, tapped)
    return place if place != session.location else None


def suggest(session: Session, goal: str, player_id: str | None = None) -> str | None:
    """The plain next step toward one of these goals, for the Goal suggestion."""
    from narrator.movement import home_district
    if missing.GOAL.match(goal):
        return missing.suggest(session, player_id, goal)
    if goal in own.GOALS:
        return own.suggest(session, goal, player_id)
    if goal in climb.goals():
        return climb.suggest(session, goal)
    here = home_district(session.location)
    for a in aims().values():
        if goal == a["goal"]:
            if a.get("calm"):
                left = [d.name for d in kuroshio().districts if d.name not in session.seen and d.name != here]
                return f"I go to {left[0]} and look around." if left else None
            home = next(n.home for n in kuroshio().npcs if n.name == a["sender"])
            return a["ask"] if here == home else f"I go to {'the jazz bar' if a['id'] == 'crime' else home}."
        for t in a.get("task", []):
            if goal == t["goal"]:
                return t["do"] if session.location == t["at"] else f"I go to {'' if t['at'] in _NO_THE else 'the '}{t['at']}."
    return None


def _does(task: dict, action: str) -> bool:
    """A theft names what is taken: slipping some other note into a jacket counted as the page (test game 2026-12-29)."""
    return bool(re.search(task["act"], action, re.I)) and (not task.get("sneaky") or bool(re.search(task["loot"], action, re.I)))


def again(session: Session, who: str) -> None:
    """Work done: back to whoever gave it, while they have more. A soldier with no next step went off to fight a crane."""
    from narrator import mysteries  # lazy: it reads this
    for a in aims().values():
        if a["sender"] != who or a.get("calm") or a["goal"] in own.GOALS or a["goal"] in climb.goals() or a["goal"] in session.active_objectives or not any(c.aim == a["id"] for c in session.characters.values()):
            continue
        if next_task(session, who) if a.get("task") else mysteries.has_offer(session, who):
            session.active_objectives.append(a["goal"])


def asked(session: Session, who: str) -> None:
    """The first goal is done once they have asked."""
    for a in aims().values():
        if a["sender"] == who and a["goal"] in session.active_objectives and not a.get("calm") and a["goal"] not in own.GOALS and a["goal"] not in climb.goals():
            promises.finish(session, a["goal"], engine=True)


def tick(session: Session, player_id: str, action: str, outcomes: list[str]) -> None:
    """End of the player's turn: orders carried out, districts seen."""
    from narrator import felt  # lazy: felt reads the first job, which reads this
    from narrator.movement import home_district
    c = session.characters.get(player_id)
    if c is None or player_id in session.pending_rolls:
        return
    own.tick(session, player_id, outcomes)
    missing.tick(session, player_id)
    loot.give_back(session, player_id, action)
    climb.tick(session, player_id, action, outcomes)
    district = home_district(session.location)
    if district and district not in session.seen:
        session.seen.append(district)
        goal = aims()["explore"]["goal"]
        if goal in session.active_objectives:
            n, every = len(session.seen), len(kuroshio().districts)
            felt.say(session, f"New to you: {district}. {n} of {every} districts seen.")
            if n >= every:
                promises.finish(session, goal, engine=True)
                felt.trust(session, player_id, phone.add_contact(session, player_id, "Kaede Mori"), 1, "you have seen the whole city now")
    from narrator import mysteries  # lazy: it reads this
    if wants_orders(action) or mysteries._WANTS_WORK.search(action):
        return  # "I ask if she needs somebody to wash dishes" is not washing them (live, 2026-12-31)
    for a in aims().values():
        for t in a.get("task", []):
            if t["goal"] not in session.active_objectives or session.location != t["at"] or not _does(t, action):
                continue
            if "failure" in outcomes or t.get("sneaky") and not outcomes:
                continue
            promises.finish(session, t["goal"], engine=True)
            session.active_objectives = [o for o in session.active_objectives if not promises.copies(o, t["goal"])]
            session.tasks_done.append(t["goal"])
            felt.trust(session, player_id, phone.add_contact(session, player_id, a["sender"]), 1, "the work was done well")
            felt.say(session, f"To {a['sender']}, {felt.you(session, player_id)} {'are' if felt.you(session, player_id) == 'you' else 'is'} now {t['rank']}.")
            c.unspent_skill_points += 1  # felt.py says so. Left to the storyteller, points came in bursts or not once in 157 turns
            again(session, a["sender"])
