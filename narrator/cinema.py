"""Big moments get a widescreen shot with a title (owner 2026-12-28: "significant events ... cinematic shots ... with
characters, including players'"). The picture is the one from moments.py and together.py; this decides when, who and in
what light. The page shows it wide, with a slow camera move."""

import re
from dataclasses import dataclass

from engine.session import Session
from narrator import mysteries
from narrator.cast import _player_turns
from narrator.designs import load_designs, slugify

GAP = 2  # player turns after any picture; only a first meeting waits longer
MEETING_GAP = 4


@dataclass(frozen=True)
class Scene:
    title: str
    line: str
    light: str
    colour: tuple[int, int, int]
    who: str = ""  # stands beside the player even if the story only has them arriving
    pose: str = "looking out"


@dataclass(frozen=True)
class Mark:
    """The game just before a turn."""
    journal: tuple
    told: frozenset
    fighting: bool
    repo: str | None
    log: int


def mark(session: Session, player_id: str) -> Mark:
    c = session.characters.get(player_id)
    return Mark(tuple((j["text"], j["kind"], j["turn"]) for j in session.journal), _told(session), session.in_combat,
                c.pending_repo if c else None, len(session.log))


def _told(session: Session) -> frozenset:
    return frozenset((event, who) for event, people in session.clues.items() for who in people)


def _short(text: str, most: int = 70) -> str:
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + "…"


def _met(session: Session, before: Mark) -> str | None:
    """Somebody with an approved look who speaks for the first time in this game."""
    designs = load_designs()
    for name in session.present:
        d = designs.get(slugify(name))
        if d and d.presentation and d.status == "approved":
            says = [i for i, l in enumerate(session.log) if l.startswith(f"{name}: ")]
            if says and says[0] >= before.log:
                return name
    return None


# Small steps, not big moments: "Ask Wataru Ono about the brother" held the next turn up for 60 s (live, 2026-12-29).
_ERRAND = re.compile(r"(?:[Aa]sk|[Gg]o|[Ss]ee|[Tt]alk|[Ss]peak|[Mm]eet|[Vv]isit|[Ll]ook|[Cc]heck|[Rr]eturn|[Ss]it|[Ee]at|[Dd]rink|[Ww]ait|[Rr]est|[Oo]rder)\b|[Ff]ind(?: [A-Z]\w+)+$")


def scene(session: Session, player_id: str, before: Mark) -> Scene | None:
    """The biggest thing that happened this turn, or None."""
    c = session.characters.get(player_id)
    if c is None or not c.portrait_path or player_id in session.pending_rolls or session.in_combat:
        return None
    since = _player_turns(session) - session.moments[-1]["turn"] if session.moments else 99
    if since < GAP:
        return None
    if f"[beaten: {player_id}]" in session.log[before.log:]:
        return Scene("Beaten down", "Somebody left you at Old Hara's door", "cold light, heavy rain", (90, 130, 190), pose="hurt")
    if risen := next((l[len("[risen: "):-1] for l in session.log[before.log:] if l.startswith("[risen: ")), None):
        return Scene(risen[:1].upper() + risen[1:], "One step up", "warm light breaking through, low angle", (255, 170, 90))
    if c.pending_repo and c.pending_repo != before.repo:
        return Scene("They have come to collect", "Saeko Kirigaya's crew is here", "red warning light, tense, long shadows", (255, 50, 40), "Saeko Kirigaya")
    for event, who in sorted(_told(session) - before.told):
        if mysteries.solved(session, event) and (who == mysteries.SEEN or any(s["who"] == who and s.get("solves") for s in mysteries.truths()[event]["says"])):
            return Scene("The truth comes out", _short(re.split(r"(?<=[.])\s", mysteries.truths()[event]["truth"])[0], 130), "single beam of light, dramatic shadows", (190, 215, 225), "" if who == mysteries.SEEN else who)
    new = [j for j in session.journal if (j["text"], j["kind"], j["turn"]) not in before.journal]
    for kind, title, light, colour in (("broken", "A promise broken", "cold light, heavy rain, lonely", (90, 130, 190)), ("kept", "A promise kept", "soft warm light", (255, 170, 90)),
                               ("done", "It is done", "warm light breaking through, calm after the storm", (255, 170, 90))):
        if j := next((j for j in new if j["kind"] == kind and not (kind == "done" and _ERRAND.match(j["text"]))), None):
            return Scene(title, _short(j["text"]), light, colour, j["text"].partition(":")[0] if kind != "done" else "")
    if before.fighting:
        return Scene("Beaten down", "", "cold light, heavy rain", (90, 130, 190), pose="hurt") if c.health <= 0 else \
            Scene("Still standing", "", "smoke, embers, orange light", (255, 110, 40))
    if since >= MEETING_GAP and (name := _met(session, before)):
        return Scene(name, "First meeting", "single light behind them, mist", (190, 215, 225), name)
    return None


def lit(place_words: str, scene: Scene | None) -> str:
    return re.sub(r"\s+", " ", f"{scene.light}, {place_words}") if scene else place_words
