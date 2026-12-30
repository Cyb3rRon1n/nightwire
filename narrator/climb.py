"""Start with nothing: a climb the city reacts to. Standing is a rung and how firmly it is held (Blades in the Dark's tier and
hold), shown by how people treat the player and where they sleep, with no money. Data in worlds/ladder.toml; no model calls.
See docs/superpowers/specs/2026-12-29-possibilities-desk.md."""

import re
import tomllib
from functools import cache
from pathlib import Path

from engine import phone
from engine.session import Session
from ruleset.attributes import modifier
from ruleset.skills import SKILLS

_PATH = Path(__file__).parent / "worlds" / "ladder.toml"
FRIEND = "Mama Sato"


@cache
def ladder() -> tuple[dict, ...]:
    from narrator.movement import known_place
    rungs = tuple(tomllib.loads(_PATH.read_text(encoding="utf-8"))["rung"])
    for i, r in enumerate(rungs):
        t = r.get("test")
        if known_place(r["home"]) != r["home"] or (t is None) != (i == len(rungs) - 1) or i and not r.get("news"):
            raise ValueError(f"rung {r['rank']!r}: unknown home, or its test or news is missing")
        if t and (known_place(t["at"]) != t["at"] or not all(k in t["line"].lower() for k in t["key"]) or "skill" in t and not (t.get("slip") and t.get("vouched"))):
            raise ValueError(f"rung {r['rank']!r}: its test has an unknown place, misses key words or says nothing about losing")
    return rungs


@cache
def goals() -> frozenset[str]:
    return frozenset(r["test"]["goal"] for r in ladder() if r.get("test"))


def begin(session: Session, player_id: str) -> None:
    session.climbs[player_id] = {"rung": 0, "shaky": False, "heard": False, "fails": 0}


def _of(session: Session, player_id: str) -> tuple[dict, dict, dict | None] | None:
    """Their climb, the rung they stand on and its test. Set aside while they want something else from the game."""
    c = session.climbs.get(player_id)
    if c is None or player_id not in session.characters:
        return None
    rung = ladder()[c["rung"]]
    return c, rung, rung.get("test")


def _here(session: Session, player_id: str) -> tuple[dict, dict] | None:
    now = _of(session, player_id)
    if now is None or now[2] is None or session.location != now[2]["at"] or now[2]["goal"] not in session.active_objectives:
        return None
    return now[0], now[2]


def prepare(session: Session, player_id: str):
    """Whoever waits at the place of the test speaks, once."""
    from narrator.mysteries import Telling  # lazy: it reads the director
    at = _here(session, player_id)
    if at is None or at[0]["heard"]:
        return None
    at[0]["heard"], t = True, at[1]
    return Telling("", t["who"], f"Engine: {t['who']} is here and says exactly this to {session.characters[player_id].name}: \"{t['line']}\" Show the "
                   "place and how people there look at them first. Nothing is decided yet.", t["line"], tuple(t["key"]), last=True)


def tries(session: Session, player_id: str, action: str) -> bool:
    at = _here(session, player_id)
    return at is not None and at[0]["heard"] and bool(re.search(at[1]["act"], action, re.I))


def risky(session: Session, player_id: str, action: str) -> str:
    """The skill when this is the moment that decides, else ""."""
    return _here(session, player_id)[1].get("skill", "") if tries(session, player_id, action) else ""


_TALK = ("persuasion", "intimidation", "streetwise", "performance")


def roll(session: Session, player_id: str, action: str, picked: str | None) -> dict:
    """The deciding roll, held like a suggestion's own. Their way of doing it, or whatever they talk best with: a fighter with
    no Presence met 10% twice in a row (test game 2026-12-29). A second try is easier, because they are known now."""
    return fit(session.characters[player_id], action, picked, easier=session.climbs[player_id]["fails"] > 0)


def fit(sheet, action: str, picked: str | None, easier: bool = False) -> dict:
    skill = picked if picked in SKILLS and picked not in _TALK else max(
        _TALK, key=lambda s: sheet.skills.get(s, 0) + modifier(sheet.attributes.get(SKILLS[s].governing_attribute.value, 10)))
    return {"skill": skill, "attribute": SKILLS[skill].governing_attribute.value, "stakes": "low" if easier else "normal", "text": action}


def line(session: Session) -> str:
    """For the storyteller, every turn."""
    out = []
    for p in session.climbs:
        if now := _of(session, p):
            shaky = " Lately people whisper that it won't last." if now[0]["shaky"] else ""
            out.append(f"Standing: {session.characters[p].name} {now[1]['street']}{shaky} Show it in one small thing, never explain it.")
    return " ".join(out)


def place_of(session: Session, player_id: str, tapped: str) -> str | None:
    now = _of(session, player_id)
    return now[2]["at"] if now and now[2] and now[0]["heard"] and tapped == now[2]["do"] and now[2]["goal"] in session.active_objectives else None


def suggest(session: Session, goal: str) -> str | None:
    for p in session.climbs:
        now = _of(session, p)
        if now and now[2] and now[2]["goal"] == goal:
            return now[2]["do"] if session.location == now[2]["at"] else now[2]["go"]
    return None


def home(session: Session, player_id: str) -> tuple[str, str] | None:
    """Where they sleep now, and on what."""
    now = _of(session, player_id)
    return (now[1]["home"], now[1]["bed"]) if now else None


def _result(c: dict, t: dict, lost: bool) -> str:
    return t["won"] if not lost else t["slip"] if c["fails"] < 1 else t["vouched"]


LEADS_TO = ("Engine: this is how it goes, and the player reads it right after your words: \"{}\" Write only the moment that leads up to it, "
            "in two or three sentences. Don't repeat it, don't contradict it, and nothing else is decided.")


def decided(session: Session, player_id: str, action: str, lost: bool) -> str:
    """For the storyteller, with the roll: Saeko refused in its words and tore the page in the engine's (test games 2026-12-29)."""
    if not risky(session, player_id, action):
        return ""
    c, _, t = _of(session, player_id)
    return _result(c, t, lost)


def tick(session: Session, player_id: str, action: str, outcomes: list[str]) -> None:
    """End of the player's turn. A lost try shakes their standing; a second one still gets there, with somebody's help."""
    from narrator import felt, promises  # lazy: both read the first job, which reads aims
    if not tries(session, player_id, action) or player_id in session.pending_rolls:
        return
    c, _, t = _of(session, player_id)
    if t.get("skill") and not outcomes:
        return
    lost = bool(t.get("skill")) and "failure" in outcomes
    words = lambda x: re.findall(r"[a-z]+", x.lower())  # noqa: E731 - whatever quotes it used
    if not any(" ".join(words(_result(c, t, lost))) in " ".join(words(l)) for l in session.log[-12:] if not l.startswith("[")):  # unless the storyteller just used those words
        felt.say(session, _result(c, t, lost))
    c["fails"] += lost
    if lost and c["fails"] < 2:
        c["shaky"] = True
        return
    c.update(rung=c["rung"] + 1, shaky=lost, heard=False, fails=0)
    promises.finish(session, t["goal"], engine=True)
    # Nor what the story made of it: "Stand up for the people at the Harbor danchi" stayed open after they had (test game 2026-12-29).
    session.active_objectives = [o for o in session.active_objectives if promises.held(o) or t["at"] not in o]
    if any((now := _of(session, p)) and now[2] is t for p in session.climbs if p != player_id):
        session.active_objectives.append(t["goal"])  # a friend still has it before them
    rung, who = ladder()[c["rung"]], felt.you(session, player_id)
    session.log.append(f"[risen: {rung['rank']}]")
    felt.say(session, f"{'You are' if who == 'you' else who + ' is'} now {rung['rank']}. Tonight's bed: {rung['bed']}.")
    phone.add_contact(session, player_id, FRIEND)
    phone.post(session, player_id, FRIEND, FRIEND, rung["news"], phone.phone_of(session, player_id)["turn"])
    session.log.append(f"[phone: {FRIEND}: {rung['news']}]")
    if rung.get("test"):
        session.active_objectives.append(rung["test"]["goal"])


def view(session: Session) -> list[dict]:
    return [{"name": session.characters[p].name, "rank": now[1]["rank"], "rung": now[0]["rung"] + 1, "of": len(ladder()), "shaky": now[0]["shaky"], "bed": now[1]["bed"]}
            for p in session.climbs if (now := _of(session, p))]
