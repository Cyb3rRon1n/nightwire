"""Phase 19b design records: one small TOML per character or location in
narrator/worlds/designs/, the full-size sheets live outside git.
See docs/superpowers/specs/2026-10-28-design-studio-19b-design.md."""

import functools
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

DESIGNS_DIR = Path(__file__).parent / "worlds" / "designs"
KINDS = ("character", "location")
STATUSES = ("draft", "candidates", "approved")
PRESENTATIONS = ("feminine", "masculine", "androgynous")
_ORDER = ("name", "kind", "source", "presentation", "height_cm", "bio", "canon", "soul", "soul_play", "soul_secret", "tags", "required", "held", "negative", "alt_tags", "props",
          "status", "seed", "palette", "notes", "main_reference", "figure", "look_logic", "habits", "routine", "expressions", "expression_tell", "expression_never", "identity", "appearance", "wardrobe")
MOODS = ("neutral", "smile", "angry", "surprised", "sad", "smirk")  # the game's six moods
_ART = ("soul", "soul_play", "soul_secret", "main_reference", "figure", "look_logic", "habits", "routine", "expressions", "expression_tell", "expression_never")  # characters only; owner-approved, for consistent art
_STATE_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    ascii_name = ascii_name.lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")


@dataclass
class WardrobeState:
    text: str  # prose outfit description
    tags: str  # prompt tags for the outfit
    props: list[str] = field(default_factory=list)
    lift: list[str] = field(default_factory=list)  # character negative words this outfit IS (a knit cardigan lifts "sweater")


@dataclass
class Design:
    name: str
    kind: str
    source: str
    tags: str
    presentation: str | None = None
    negative: str = ""
    required: list[str] = field(default_factory=list)  # canon the tags leave open, e.g. eye colour; first on close views
    held: list[str] = field(default_factory=list)  # carried items: on body views only, or they float beside a head
    alt_tags: str = ""
    props: list[str] = field(default_factory=list)
    status: str = "draft"
    seed: int = 0
    palette: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    height_cm: int = 0  # 0 = not set; characters only, drives line-ups and group scale
    bio: str = ""  # for characters without a world card
    canon: list[str] = field(default_factory=list)  # story facts (habits, history, voice); never sent to image prompts
    soul: list[str] = field(default_factory=list)  # who they are inside: what they were made or raised for, what they hide, what they want, how it shows
    soul_play: str = ""  # the soul in 1-2 plain sentences the storyteller can act on (hides, wants, how it slips out)
    soul_secret: list[str] = field(default_factory=list)  # facts the storyteller never says outright; players find them in play
    main_reference: str = ""  # the one picture the owner picked as the truth for this character's look
    figure: list[str] = field(default_factory=list)  # the owner's words for the body every outfit must still show (Figure reviewer)
    look_logic: list[str] = field(default_factory=list)  # why they look this way (what they show, hide, never wear)
    habits: list[str] = field(default_factory=list)  # posture, hands, mannerisms: what a pose should show
    routine: list[str] = field(default_factory=list)  # calm everyday night moments: where stills come from
    expressions: list[str] = field(default_factory=list)  # "moods/Label: face words" x6; unset = the shared lists
    expression_tell: str = ""  # how this character's feeling shows (reviewer brief)
    expression_never: list[str] = field(default_factory=list)  # booru tags kept out of every expression panel
    identity: list[str] = field(default_factory=list)  # marks that stay constant across every wardrobe state
    appearance: str = ""  # booru tags for the look that never changes (hair, eyes, build, skin, face, marks); used under a wardrobe state
    wardrobe: dict[str, WardrobeState] = field(default_factory=dict)

    @property
    def slug(self) -> str:
        return slugify(self.name)


def parse_expression(entry: str) -> tuple[list[str], str, str]:
    """"moods/Label: face words" -> (moods, label, face words); moods may be empty."""
    head, _, words = entry.partition(":")
    moods, _, label = head.partition("/")
    return [m.strip() for m in moods.split(",") if m.strip()], label.strip(), words.strip()


def validate(d: Design) -> None:
    if not d.name.strip():
        raise ValueError("design name is required")
    if d.kind not in KINDS:
        raise ValueError(f"unknown kind {d.kind!r}")
    if d.status not in STATUSES:
        raise ValueError(f"unknown status {d.status!r}")
    if not d.tags.strip():
        raise ValueError(f"{d.name}: tags are required")
    if d.kind == "character":
        if d.presentation is not None and d.presentation not in PRESENTATIONS:
            raise ValueError(f"{d.name}: presentation must be one of {PRESENTATIONS}")
        if d.alt_tags or d.props:
            raise ValueError(f"{d.name}: alt_tags and props are for locations only")
    elif d.presentation is not None:
        raise ValueError(f"{d.name}: presentation is for characters only")
    elif d.held or d.required or d.height_cm or d.bio or d.canon or any(getattr(d, k) for k in _ART):
        raise ValueError(f"{d.name}: held, required, height_cm, bio, canon and the art fields are for characters only")
    if d.kind != "character" and (d.identity or d.wardrobe or d.appearance):
        raise ValueError(f"{d.name}: identity, appearance and wardrobe are for characters only")
    if d.wardrobe and not any(m.strip() for m in d.identity):
        raise ValueError(f"{d.name}: a character with wardrobe states needs identity marks")
    if d.wardrobe and not d.appearance.strip():
        raise ValueError(f"{d.name}: a character with wardrobe states needs appearance tags")
    for state, w in d.wardrobe.items():
        if not _STATE_NAME.fullmatch(state):
            raise ValueError(f"{d.name}: wardrobe state name {state!r} must match [a-z][a-z0-9]*(-[a-z0-9]+)*")
        if not w.text.strip() or not w.tags.strip():
            raise ValueError(f"{d.name}: wardrobe state {state!r} needs text and tags")
    if d.expressions:
        if len(d.expressions) > 6:
            raise ValueError(f"{d.name}: expressions has at most 6 entries")
        parsed = [parse_expression(e) for e in d.expressions]
        if any(not label or not words for _, label, words in parsed):
            raise ValueError(f"{d.name}: every expression needs a label and words")
        if len({label for _, label, _ in parsed}) != len(parsed):
            raise ValueError(f"{d.name}: expression labels must be unique")
        seen = [m for moods, _, _ in parsed for m in moods]
        for mood in MOODS:
            if seen.count(mood) != 1:
                raise ValueError(f"{d.name}: expressions must cover mood {mood!r} exactly once (found {seen.count(mood)})")
        if set(seen) - set(MOODS):
            raise ValueError(f"{d.name}: unknown moods {sorted(set(seen) - set(MOODS))}")
    if d.height_cm and not 100 <= d.height_cm <= 250:
        raise ValueError(f"{d.name}: height_cm must be between 100 and 250")
    if d.status == "approved" and not d.seed:
        raise ValueError(f"{d.name}: an approved design needs a seed")


_CONTROL_ESCAPES = {"\n": "\\n", "\r": "\\r", "\t": "\\t", "\b": "\\b", "\f": "\\f"}


def _escape_control(m: re.Match) -> str:
    c = m.group(0)
    return _CONTROL_ESCAPES.get(c, f"\\u{ord(c):04x}")


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    escaped = re.sub(r"[\x00-\x1f\x7f]", _escape_control, escaped)
    return f'"{escaped}"'


def save_design(d: Design, path: Path) -> None:
    validate(d)
    lines = []
    for key in _ORDER:
        value = getattr(d, key)
        if key == "presentation" and (d.kind != "character" or value is None):
            continue
        if key in ("alt_tags", "props") and d.kind != "location":
            continue
        if key in ("held", "required") and d.kind != "character":
            continue
        if key in ("height_cm", "bio", "canon", "identity", "appearance", *_ART) and not value:
            continue
        if key == "wardrobe":
            continue
        lines.append(f"{key} = {_toml_value(value)}")
    for state, w in d.wardrobe.items():
        lines += ["", f"[wardrobe.{state}]", f"text = {_toml_value(w.text)}", f"tags = {_toml_value(w.tags)}"]
        if w.props:
            lines.append(f"props = {_toml_value(w.props)}")
        if w.lift:
            lines.append(f"lift = {_toml_value(w.lift)}")
    path.write_text("\n".join(lines) + "\n")


def negative_for(d: Design, state: str | None) -> str:
    """The character negative minus the words the outfit lifts: "sweater" guards the jacket, not the cardigan."""
    w = d.wardrobe.get(state) if state else None
    if not w or not w.lift:
        return d.negative
    lifted = {x.strip().lower() for x in w.lift}
    keep = [t for t in d.negative.split(",") if t.strip().strip("()").split(":")[0].strip().lower() not in lifted]
    return ",".join(keep).strip()


def load_design(path: Path) -> Design:
    with path.open("rb") as f:
        data = tomllib.load(f)
    unknown = set(data) - set(_ORDER)
    if unknown:
        raise ValueError(f"{path.name}: unknown fields {sorted(unknown)}")
    try:
        data["wardrobe"] = {k: WardrobeState(**v) for k, v in data.get("wardrobe", {}).items()}
    except TypeError as e:
        raise ValueError(f"{path.name}: bad wardrobe state: {e}") from e
    d = Design(**data)
    validate(d)
    return d


def load_designs(directory: Path = DESIGNS_DIR) -> dict[str, Design]:
    designs = {}
    for path in sorted(Path(directory).glob("*.toml")):
        d = load_design(path)
        designs[d.slug] = d
    return designs


@functools.cache
def kuroshio_designs() -> dict[str, Design]:
    """The designs drafted from the Kuroshio world card (original NPCs, districts, places), not later additions."""
    return {k: d for k, d in load_designs(DESIGNS_DIR).items() if not d.source.startswith(("new:", "creator:"))}
