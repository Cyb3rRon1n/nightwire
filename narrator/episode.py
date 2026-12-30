"""One whole night: a job, a clock everybody can see, a few written moments and an ending. The owner's yes, 2026-12-29: an open-ended
AI story "never came to a conclusion" (arXiv 2510.09874), so the engine keeps the shape and the storyteller fills it. Data in
worlds/nights.toml; picked beside the other starts on the character screen. No model calls."""

import re
import tomllib
from functools import cache
from pathlib import Path

from engine import phone
from engine.session import Session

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
        if any("after" not in e for e in n["endings"].values()) or any(b["at"] and not b.get("scene") for b in n["beat"]):
            raise ValueError(f"night {n['id']!r}: an ending without its after, or a beat without its scene")
        if n["sender"] not in people or not {"out", "out_seen", "deal", "sold", "late"} <= set(n["endings"]):
            raise ValueError(f"night {n['id']!r}: unknown sender, or an ending is missing")
        for b in n["beat"]:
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
    session.episode = {"id": night, "beat": 0, "used": 0, "moved": 0, "heard": None, "fails": 0, "marks": [], "ending": None}
    session.stretch = 0
    session.active_objectives = [_beat(session)["goal"]]
    _text(session, _night(session)["sender"], _night(session)["hello"])


def prepare(session: Session, action: str):
    """What is said to the player this turn: whoever waits at the place of this beat, or Saeko's thanks."""
    from narrator.mysteries import Telling  # lazy: it reads the director, which reads this
    if not on(session):
        return None
    e, b = session.episode, _beat(session)
    if b.get("choice"):
        after = _night(session)["beat"][e["beat"] + 1]
        if not _sells(b, action):
            return None if _tries(session, action) or session.location != after["at"] else _speaks(after)
        return Telling("", b["who"], f"Engine: the player gives Mr. Ueda up. {b['who']} answers by phone with exactly this: \"{b['sold_line']}\" "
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


def _tries(session: Session, action: str) -> bool:
    """The player tries what this moment asks for."""
    e, b = session.episode, _beat(session)
    if b.get("choice"):
        return bool(re.search(b["deal"], action, re.I)) and not _NOT.search(action)
    return bool(b.get("act")) and session.location == b["at"] and e["heard"] is not None and bool(re.search(b["act"], action, re.I))


def risky(session: Session, action: str) -> str:
    """The skill when this is a moment for the dice, else ""."""
    return _beat(session)["skill"] if on(session) and _tries(session, action) else ""


def roll(session: Session, sheet, action: str, picked: str | None) -> dict:
    """What they are best at, as on the climb; easier the second time."""
    from narrator import climb
    b = _beat(session)
    if picked not in climb._TALK and b["skill"] not in climb._TALK:
        picked = picked or b["skill"]
    return climb.fit(sheet, action, picked, easier=session.episode["fails"] > 0)


def decided(session: Session, action: str, lost: bool) -> str:
    """For the storyteller, with the roll: what the engine is about to say."""
    if not on(session) or not _tries(session, action):
        return ""
    b = _beat(session)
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
    return (f"Tonight's only job: get Mr. Ueda, who can't pay his debt, out of Kuroshio before the first train ({clock_text(session)}). "
            f"{_beat(session)['now']} Nobody offers other work, and nobody else knows about this.")


def clock_text(session: Session) -> str:
    left = max(0, _budget(session) - session.episode["used"]) * MINUTES // max(1, len(session.characters))
    return f"First train in {left // 60} h {left % 60:02d}" if left >= 60 else f"First train in {left} minutes"


def options(session: Session) -> list[str]:
    """The suggestions of this moment, the way on first."""
    if not session.episode:
        return []
    if session.episode["ending"]:
        return [_SLEEP] if session.night == 1 else []
    b = _beat(session)
    if b.get("choice") or session.location == b["at"] and session.episode["heard"] is not None:
        return list(b.get("options", []))
    return [b["go"]]


def _advance(session: Session) -> None:
    from narrator import promises
    e = session.episode
    promises.finish(session, _beat(session)["goal"], engine=True)
    e.update(beat=e["beat"] + 1, heard=None, fails=0, moved=e["used"])
    if e["beat"] >= len(_night(session)["beat"]):
        e["beat"] -= 1
        return _end(session, "out_seen" if "seen" in e["marks"] else "out")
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
    if b.get("choice"):
        if _sells(b, action):
            return _end(session, "sold")
        if _tries(session, action) and outcomes and not lost:
            return _end(session, "deal")
        if _tries(session, action):
            session.log.append(f"[felt: {b['refused']}]")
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


def view(session: Session) -> dict | None:
    if not session.episode:
        return None
    return {"title": _night(session)["title"], "clock": "" if session.episode["ending"] else clock_text(session), "ending": session.episode["ending"]}
