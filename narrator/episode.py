"""One whole night: a job, a clock everybody can see, a few written moments and an ending. The owner's yes, 2026-12-29: an open-ended
AI story "never came to a conclusion" (arXiv 2510.09874), so the engine keeps the shape and the storyteller fills it. Data in
worlds/nights.toml; picked beside the other starts on the character screen. No model calls."""

import re
import tomllib
from functools import cache
from pathlib import Path

from engine import phone
from engine.session import Session
from ruleset.attributes import modifier
from ruleset.skills import SKILLS

_PATH = Path(__file__).parent / "worlds" / "nights.toml"
MINUTES, STALLED = 20, 3
_NOT = re.compile(r"\b(?:don['’]?t|do not|won['’]?t|will not|never|refuse|ignore|nothing)\b", re.I)
_SLEEP = "I go home and sleep."


@cache
def nights() -> dict[str, dict]:
    from narrator.world import kuroshio
    people, places = {n.name for n in kuroshio().npcs}, {p.name for p in kuroshio().places}
    out = {n["id"]: n for n in tomllib.loads(_PATH.read_text(encoding="utf-8"))["night"]}
    for n in out.values():
        if any("after" not in e for e in n["endings"].values()) or any(b["at"] and not b.get("scene") for b in n["beat"]) or any(set(p["skills"]) - set(SKILLS) for b in n["beat"] for p in b.get("part", [])):
            raise ValueError(f"night {n['id']!r}: an ending without its after, or a beat without its scene")
        if n["sender"] not in people or not {"out", "out_seen", "deal", "sold", "late"} <= set(n["endings"]):
            raise ValueError(f"night {n['id']!r}: unknown sender, or an ending is missing")
        rooms = {r["name"] for r in n.get("plan", {}).get("rooms", [])}
        if rooms and not {n["plan"]["from"], *(x[k] for b in n["beat"] for x in (b, *b.get("part", [])) for k in ("room", "stands", "over") if k in x)} <= rooms:
            raise ValueError(f"night {n['id']!r}: somebody stands in a room that is not on the plan")
        for b in n["beat"]:
            taps = [(b["act"], o) for o in b.get("options", []) if b.get("act")] + [(p["act"], p["do"]) for p in b.get("part", [])]
            if any(not re.search(act, tap, re.I) for act, tap in taps):
                raise ValueError(f"night {n['id']!r}: {b['goal']!r} suggests something it does not accept")
            if b["at"] and b["at"] not in places or not all(k in b["line"].lower() for k in b.get("key", [])):
                raise ValueError(f"night {n['id']!r}: {b['goal']!r} has an unknown place or misses its key words")
    return out


@cache
def goals() -> frozenset[str]:
    return frozenset(b["goal"] for n in nights().values() for b in n["beat"])


def on(session: Session) -> bool:
    return bool(session.episode) and not session.episode["ending"]


def plays(session: Session, who: str) -> bool:
    """Somebody written for tonight."""
    words = set(re.findall(r"\w{4,}", who.lower()))
    return on(session) and any(words & set(re.findall(r"\w{4,}", b["who"].lower())) for b in _night(session)["beat"])


def _night(session: Session) -> dict:
    return nights()[session.episode["id"]]


def _beat(session: Session) -> dict:
    return _night(session)["beat"][session.episode["beat"]]


def _budget(session: Session) -> int:
    return _night(session)["turns"] * max(1, len(session.characters))


def _text(session: Session, who: str, text: str) -> None:
    for pid in session.characters:
        phone.add_contact(session, pid, who)
        phone.post(session, pid, who, who, text, phone.phone_of(session, pid)["turn"])
    session.log.append(f"[phone: {who}: {text}]")


def begin(session: Session, night: str) -> None:
    session.episode = {"id": night, "beat": 0, "done": {}, "seen": {}, "used": 0, "moved": 0, "heard": None, "fails": 0, "marks": [], "ending": None}
    session.stretch = 0
    session.active_objectives = [_beat(session)["goal"]]
    _text(session, _night(session)["sender"], _night(session)["hello"])


def welcome(session: Session, player_id: str) -> None:
    """A friend who joins a night already going hears what it is about."""
    if on(session):
        n = _night(session)
        phone.add_contact(session, player_id, n["sender"])
        phone.post(session, player_id, n["sender"], n["sender"], f"{n['hello']} The others have started.", phone.phone_of(session, player_id)["turn"])


def _crew(session: Session) -> set[str]:
    """Who is really playing: somebody who left the table holds nobody up."""
    e, n = session.episode, len(session.characters)
    return {p for p, used in e.get("seen", {}).items() if p in session.characters and e["used"] - used <= 3 * n}


def _part(session: Session, action: str) -> dict | None:
    """The open job of this moment that the action takes on."""
    e, b = session.episode, _beat(session)
    if session.location != b["at"] or e["heard"] is None:
        return None
    left = [p for p in b.get("part", []) if p["label"] not in e.get("done", {})]
    return next((p for p in left if p["do"] == action.removeprefix("> ").strip()), None) or next((p for p in left if re.search(p["act"], action, re.I)), None)


def _skill(sheet, part: dict, picked: str | None = None) -> str:
    return picked if picked in part["skills"] else max(
        part["skills"], key=lambda s: sheet.skills.get(s, 0) + modifier(sheet.attributes.get(SKILLS[s].governing_attribute.value, 10)))


def _sold(session: Session, player_id: str) -> bool:
    """Nobody sells their friends' work alone: two have to want it, or one who plays alone."""
    return len(_crew(session) | {player_id}) < 2 or len({*session.episode.get("sellers", []), player_id}) > 1


def prepare(session: Session, action: str, player_id: str = ""):
    """What is said to the player this turn: whoever waits at the place of this beat, or the thanks for giving in."""
    from narrator.mysteries import Telling  # lazy: it reads the director, which reads this
    if not on(session):
        return None
    e, b = session.episode, _beat(session)
    if b.get("choice"):
        after = _night(session)["beat"][e["beat"] + 1]
        if not _sells(b, action):
            return None if _tries(session, action) or session.location != after["at"] else _speaks(after)
        if player_id and not _sold(session, player_id):
            return None
        return Telling("", b["who"], f"Engine: {b['sold_note']} {b['who']} answers by phone with exactly this: \"{b['sold_line']}\" "
                       "Then stop: do not show the crew arriving.", b["sold_line"], tuple(b["sold_key"]))
    if session.location != b["at"] or e["heard"] is not None:
        return None
    e["heard"] = e["used"]
    return _speaks(b)


def _speaks(b: dict):
    from narrator.mysteries import Telling
    return Telling("", b["who"], f"Engine: {b['who']} is here and says exactly this to the player: \"{b['line']}\" Show the place and "
                   "the person first. Nothing is decided yet.", b["line"], tuple(b["key"]), last=True, scene=b["scene"])


def _sells(beat: dict, action: str) -> bool:
    return bool(re.search(beat["sell"], action, re.I)) and not _NOT.search(action) and not re.search(beat["deal"], action, re.I)


def _tries(session: Session, action: str, player_id: str = "") -> bool:
    """The player tries what this moment asks for."""
    e, b = session.episode, _beat(session)
    if b.get("part"):
        return _part(session, action) is not None
    if player_id and player_id in e.get("across", {}):
        return False  # they are across; one roll each
    if b.get("choice"):
        return bool(re.search(b["deal"], action, re.I)) and not _NOT.search(action)
    return bool(b.get("act")) and session.location == b["at"] and e["heard"] is not None and bool(re.search(b["act"], action, re.I))


def risky(session: Session, action: str, player_id: str = "") -> str:
    """The skill when this is a moment for the dice, else ""."""
    if not on(session) or not _tries(session, action, player_id):
        return ""
    return part["skills"][0] if (part := _part(session, action)) else _beat(session)["skill"]


def roll(session: Session, sheet, action: str, picked: str | None) -> dict:
    """What they are best at, as on the climb; easier the second time."""
    from narrator import climb
    b = _beat(session)
    if part := _part(session, action):  # a friend's success opens the way for the next one
        tapped = part["do"] == action.removeprefix("> ").strip()
        skill, me = _skill(sheet, part, None if tapped else picked), sheet.player_id  # Bo the talker had to threaten (live, 2026-12-30)
        helped = any(d["ok"] and d["by"] != me for d in session.episode["done"].values())
        return {"skill": skill, "attribute": SKILLS[skill].governing_attribute.value, "stakes": "low" if helped else "normal", "text": action}
    if b.get("skills"):
        skill = _skill(sheet, b, None if action.removeprefix("> ").strip() in b["options"] else picked)
        return {"skill": skill, "attribute": SKILLS[skill].governing_attribute.value, "stakes": "normal", "text": action}
    if picked not in climb._TALK and b["skill"] not in climb._TALK:
        picked = picked or b["skill"]
    return climb.fit(sheet, action, picked, easier=session.episode["fails"] > 0)


def _across(session: Session, player_id: str, lost: bool) -> tuple[bool, bool]:
    """Everybody rolls once and the best counts: (is that everybody, did it go wrong)."""
    did = {**session.episode.get("across", {}), player_id: not lost}
    return set(did) >= _crew(session) | {player_id}, not any(did.values())


def decided(session: Session, action: str, lost: bool, player_id: str = "") -> str:
    """For the storyteller, with the roll: what the engine is about to say."""
    if not on(session) or not _tries(session, action):
        return ""
    b = _beat(session)
    if part := _part(session, action):
        return part["lost" if lost else "win"]
    if b.get("together") and player_id:
        everybody, wrong = _across(session, player_id, lost)
        if not everybody:
            return b["one_lost" if lost else "one"].format(name=session.characters[player_id].name)
        lost = wrong
    text = "" if b.get("choice") and not lost else b["refused"] if b.get("choice") else (
        b["win"] if not lost else b["cost"] if session.episode["fails"] + 1 < b["tries"] else b["fail_forward"])
    return text


_DOOM = re.compile(r"\b(?:you (?:won['’]t|will not|can['’]?t|cannot) make it|you(?:['’]re| are) (?:out of time|too late|the one who lost)|you(?:['’]ve| have) already lost|"
                   r"(?:it|this) is (?:already )?over|the debt is paid|first train (?:comes|is|leaves|arrives|will)\b)", re.I)


def tame(session: Session, text: str) -> str:
    """Only the engine knows the time and the ending: "you won't make it", with two hours left (test night 2026-12-29)."""
    if not on(session) or text == _beat(session)["line"]:
        return text
    # "The knives are gone, and the story is yours to carry", on the roll that won them (live, 2026-12-29).
    wrong = re.compile(f"{_DOOM.pattern}|{_night(session)['never']}", re.I)
    if not wrong.search(text):
        return text
    return " ".join(s for s in re.split(r"(?<=[.!?…])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", text) if not wrong.search(s)) or text


def line(session: Session) -> str:
    """For the storyteller, every turn. What the player did that night stays true afterwards."""
    if not on(session):
        return _night(session)["endings"][session.episode["ending"]["id"]]["after"] if session.episode else ""
    n, b = _night(session), _beat(session)
    left = [p["label"].lower() for p in b.get("part", []) if p["label"] not in session.episode.get("done", {})]
    return (f"Tonight's only job: {n['job']} ({clock_text(session)}). {b['now']} " + (f"Still to do, and not done until a player does it: {', '.join(left)}. " if left else "")
            + "Nobody offers other work, and nobody else knows about this.")


def clock_text(session: Session) -> str:
    left = max(0, _budget(session) - session.episode["used"]) * MINUTES // max(1, len(session.characters))
    label = _night(session)["clock"]
    return f"{label} {left // 60} h {left % 60:02d}" if left >= 60 else f"{label} {left} minutes"


def options(session: Session, player_id: str | None = None) -> list[str]:
    """The suggestions of this moment, the way on first; among several jobs, what this player is best at first."""
    if not session.episode:
        return []
    if session.episode["ending"]:
        return [_SLEEP] if session.night == 1 else []
    b, sheet = _beat(session), session.characters.get(player_id or "")
    if b.get("part") and session.location == b["at"] and session.episode["heard"] is not None:
        left = [p for p in b["part"] if p["label"] not in session.episode["done"]]
        def fit(p):
            s = _skill(sheet, p)
            return -(sheet.skills.get(s, 0) + modifier(sheet.attributes.get(SKILLS[s].governing_attribute.value, 10)))
        return [p["do"] for p in (sorted(left, key=fit) if sheet else left)]
    if b.get("choice") or session.location == b["at"] and session.episode["heard"] is not None:
        if b.get("together"):  # each a different idea first
            if player_id in session.episode.get("across", {}):
                return [b["waiting"]]
            turn = list(session.characters).index(player_id) % len(b["options"]) if sheet else 0
            return [*b["options"][turn:], *b["options"][:turn]]
        return list(b.get("options", []))
    return [b.get("here", b["go"]) if session.location == b["at"] else b["go"]]


def _advance(session: Session) -> None:
    from narrator import promises
    e = session.episode
    promises.finish(session, _beat(session)["goal"], engine=True)
    e.update(beat=e["beat"] + 1, heard=None, fails=0, moved=e["used"], done={}, across={})
    if e["beat"] >= len(_night(session)["beat"]):
        e["beat"] -= 1
        return _end(session, "out_seen" if "seen" in e["marks"] or e["marks"].count("loud") > 1 else "out")
    b = _beat(session)
    session.active_objectives.insert(0, b["goal"])
    if b.get("choice"):
        _text(session, b["who"], b["line"])


def _end(session: Session, which: str) -> None:
    ending = _night(session)["endings"][which]
    session.episode["ending"] = {"id": which, **ending}
    session.active_objectives = [o for o in session.active_objectives if o not in goals()]
    session.stretch = 4
    session.log.append(f"[ending: {ending['title']} | {ending['text']}]")


def tick(session: Session, player_id: str, action: str, outcomes: list[str]) -> None:
    """End of the player's turn. A failure costs time and changes how it ends; it never stops the story."""
    from narrator import felt
    if not on(session) or player_id not in session.characters or player_id in session.pending_rolls:
        return
    e, b, lost = session.episode, _beat(session), "failure" in outcomes
    e["used"] += 1 + lost
    e.setdefault("seen", {})[player_id] = e["used"]
    name = session.characters[player_id].name
    if part := _part(session, action) if outcomes else None:
        e["done"][part["label"]] = {"by": player_id, "ok": not lost}
        e["moved"] = e["used"]
        felt.say(session, part["lost" if lost else "win"])
        if lost:
            e["marks"].append("loud")
        if len(e["done"]) == len(b["part"]):
            _advance(session)
    elif b.get("part"):
        pass
    elif b.get("together") and player_id in e.get("across", {}):  # they waited a turn, and nobody else came
        felt.say(session, b["win"] if any(e["across"].values()) else b["fail_forward"])
        if not any(e["across"].values()):
            e["marks"].append(b["lose"])
        _advance(session)
    elif b.get("together") and outcomes and _tries(session, action):
        everybody, wrong = _across(session, player_id, lost)
        e.setdefault("across", {})[player_id] = not lost
        e["moved"] = e["used"]
        if not everybody:
            felt.say(session, b["one_lost" if lost else "one"].format(name=name))
        else:
            felt.say(session, b["fail_forward"] if wrong else b["win"])
            if wrong:
                e["marks"].append(b["lose"])
            _advance(session)
    elif b.get("choice"):
        if _sells(b, action):
            sellers = e.setdefault("sellers", [])
            if player_id not in sellers:
                sellers.append(player_id)
            if _sold(session, player_id):
                return _end(session, "sold")
            felt.say(session, b.get("sold_vote", "{name} wants to give in. It takes one more of you.").format(name=name))
            return
        if _tries(session, action) and outcomes and not lost:
            return _end(session, "deal")
        if _tries(session, action):
            session.log.append(f"[felt: {b['refused']}]")
        elif len(_crew(session)) > 1 and session.location != _night(session)["beat"][e["beat"] + 1]["at"] and e["used"] - e["moved"] < 2 * len(_crew(session)):
            return  # friends talk it over first
        _advance(session)
        if session.location == _beat(session)["at"] and not outcomes:  # they went straight to the van, and Tomo has spoken
            _advance(session)
    elif not b.get("act"):
        if e["heard"] is not None:
            _advance(session)
    elif outcomes and _tries(session, action):
        e["fails"] += lost
        if lost and e["fails"] < b["tries"]:
            felt.say(session, b["cost"])
            e["moved"] = e["used"]
        else:
            felt.say(session, b["fail_forward"] if lost else b["win"])
            if lost:
                e["marks"].append(b["lose"])
            if b.get("gives"):
                session.characters[player_id].inventory.append(b["gives"])
            _advance(session)
    if not on(session):
        return
    if e["used"] >= _budget(session):
        return _end(session, "late")
    session.stretch = min(4, e["used"] * 5 // _budget(session))
    if e["used"] - e["moved"] >= STALLED * len(session.characters):
        e["moved"] = e["used"]
        said = e.setdefault("nudged", []).count(e["beat"])  # the same text came four times (live, 2026-12-29)
        e["nudged"].append(e["beat"])
        if said < 2:
            _text(session, _night(session)["sender"], _beat(session)["nudge"] if not said else f"{clock_text(session)}. I'll wait until then and not a minute more.")


def plan(session: Session) -> dict | None:
    """The room seen from above: who is where, and what can be done there. Zones, not squares (Fate), so nobody counts steps."""
    if not on(session) or session.location != (n := _night(session)).get("plan", {}).get("at") or session.episode["heard"] is None:
        return None
    e, b = session.episode, _beat(session)
    did = {d["by"]: p["room"] for p in b.get("part", []) if (d := e.get("done", {}).get(p["label"]))}
    where = {p: did.get(p) or (b["over"] if p in e.get("across", {}) and "over" in b else b.get("stands", n["plan"]["from"])) for p in session.characters}
    return {"rooms": n["plan"]["rooms"], "people": [{"name": session.characters[p].name, "room": r} for p, r in where.items()],
            "spots": [{"label": p["label"], "room": p["room"], "do": p["do"], "done": p["label"] in e.get("done", {})} for p in b.get("part", [])]}


def view(session: Session) -> dict | None:
    if not session.episode:
        return None
    done, open_ = session.episode.get("done", {}), _beat(session).get("part", []) if on(session) and session.episode["heard"] is not None else []
    board = [{"label": p["label"], "by": session.characters[done[p["label"]]["by"]].name if p["label"] in done and done[p["label"]]["by"] in session.characters else None} for p in open_]
    return {"title": _night(session)["title"], "parts": board, "plan": plan(session), "clock": "" if session.episode["ending"] else clock_text(session), "ending": session.episode["ending"]}
