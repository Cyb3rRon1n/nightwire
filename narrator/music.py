"""Which of the owner's kept tracks plays: tense while there is danger, otherwise the district's own (worlds/music)."""

import tomllib
from functools import cache
from pathlib import Path

from engine.session import Session
from narrator import moments
from narrator.movement import home_district

MUSIC_DIR = Path(__file__).parent / "worlds" / "music"
_TENSE = ("tense-s11", "tense-s12", "tense-s13")
_BRIGHT = {"Hanabira-chō": "menu-s13", "The Loop": "menu-s11"}  # the neon districts get the upbeat ones
_QUIET = {"Ikebe Low": "calm-district-s11", "Kuroshio Docks": "calm-district-s12", "Yomi Line": "calm-district-s12"}


@cache
def loops() -> dict[str, dict]:
    return tomllib.loads((MUSIC_DIR / "loops.toml").read_text(encoding="utf-8"))


def track(session: Session) -> dict:
    if session.in_combat or any(c.pending_repo for c in session.characters.values()):
        name = _TENSE[session.night % len(_TENSE)]  # steady for the whole fight
    else:
        district = home_district(session.location) if session.location else None
        name = _BRIGHT.get(district) or _QUIET.get(district, "calm-district-s11")
    return {"src": f"music/{name}.m4a", **loops()[name], "rests": not name.startswith("tense")}


def ambience(session: Session) -> str:
    """What the place sounds like, from the words its approved picture is described with. The page makes the sound."""
    words = moments.place(session.location)[0]
    if any(w in words for w in ("sea", "harbor")):
        return "sea"
    if "subway" in words:
        return "tunnel"
    return "indoors" if words.startswith("indoors") else "rain"
