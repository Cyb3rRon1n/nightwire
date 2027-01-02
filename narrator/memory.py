"""NPC memory that keeps what matters: facts ranked by recency + importance + relevance (Generative Agents, UIST '23,
with rules in place of model calls), only the people in the scene shown, late in the prompt (Lost in the Middle).
See docs/superpowers/specs/2026-11-22-npc-memory-design.md."""

import re

from engine.session import Session
from narrator.cast import _player_turns

MAX_NPCS, MAX_FACTS = 50, 12
SHOWN_NPCS, SHOWN_FACTS = 3, 3
DECAY = 0.9
ENGINE, NOTABLE, PLAIN = 3, 2, 1
_NOTABLE = {"owe", "owes", "owed", "promise", "promised", "lied", "lie", "saved", "betrayed", "paid", "killed",
            "helped", "family"}


_LETTERS = r"[a-z0-9āēīōū]+"
_STOP = {"them", "they", "their", "that", "this", "with", "what", "from", "have", "about", "into", "your", "when"}
# Words that don't tell two people apart: honorifics and descriptions ("Old Man Hara", "Mama Sato").
_TITLES = {"mama", "papa", "old", "the", "uncle", "auntie", "doc", "captain", "man", "woman", "boss", "big", "little",
           "young", "san", "chan", "kun", "sama"}


def _words(text: str) -> set[str]:
    return set(re.findall(_LETTERS, text.lower()))


def _names(name: str) -> set[str]:
    return {w for w in _words(name) if len(w) >= 3 and w not in _TITLES}


def canonical(session: Session, name: str) -> str:
    """One key per person: an existing NPC, a world NPC or a phone contact whose name this is, or the only one it is
    a word of ("Sato" -> "Mama Sato"; "Mama" -> "Mama Sato" only if no other Mama is known). Else the name as given."""
    from narrator.world import kuroshio  # lazy: world loads TOML
    pool = {*session.npc_memory, *(n.name for n in kuroshio().npcs),
            *(c["name"] for p in session.phone.values() for c in p.get("contacts", {}).values())}
    low = " ".join(_words(name))
    exact = [c for c in pool if " ".join(_words(c)) == low]
    if exact:
        return exact[0]
    words = _names(name) or _words(name)
    if not words:
        return name
    hits = [c for c in pool if words <= _words(c)]
    return hits[0] if len(hits) == 1 else name


def fact(item: str | dict) -> dict:
    """A stored fact; old saves kept plain strings."""
    return item if isinstance(item, dict) else {"text": item, "turn": 0, "last_used": 0, "weight": PLAIN}


def knows(session: Session, name: str) -> list[str]:
    """What this person remembers about the players, heaviest and newest last; [] for somebody they have not met."""
    players = {w for c in session.characters.values() for w in _names(c.name)}
    facts = [fact(f) for f in session.npc_memory.get(canonical(session, name), [])]
    return [f["text"] for f in sorted(facts, key=lambda f: (f["weight"], f["turn"])) if _words(f["text"]) & players]


_MY_NAME_FOR = re.compile(r"\bmy (?:\w+ )?(\w+)(?:['’]s name| (?:was|is) (?:called|named)\b(?!\s+[A-Z]))")


def told_name(session: Session, action: str) -> tuple[str, str] | None:
    """(who, name) when the player asks somebody here for a name they told them: "I ask Hachi what my grandmother was called." Once it
    was "Fumi. You said that already.", once "some names don't fade" (live, 2027-01-02)."""
    m = _MY_NAME_FOR.search(action)
    if not m or not re.search(r"\b(?:ask|remember|what)\b", action, re.I):
        return None
    for who in sorted(session.present, key=lambda n: n.split()[0] not in action):
        for f in reversed(session.npc_memory.get(canonical(session, who), [])):
            text = fact(f)["text"]
            if "told them: " in text and (n := re.search(rf"\bmy (?:\w+ )?{re.escape(m[1])} (?:was|is) (?:called |named )?([A-Z][\w'’-]+)", text)):
                return who, n[1]
    return None


# Mama Sato, whom Ruth had promised to find the nephew: "What's your name?", "What brings you to Ikebe?" (live, 2026-12-29).
_STRANGER = re.compile(r"\b(?:what(?:'s| is) your name|who are you|(?:do|have) (?:i know you|we met)|what brings you to (?:ikebe|kuroshio|the city|town))\b[^.!?]*\?", re.I)


def not_a_stranger(session: Session, name: str, text: str) -> str:
    """The line without questions only a stranger would get."""
    if not _STRANGER.search(text.replace("\u2019", "'")) or not knows(session, name):
        return text
    parts = [s for s in re.split(r"(?<=[.!?…])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+", text) if not _STRANGER.search(s.replace("\u2019", "'"))]
    return " ".join(parts)


def _score(f: dict, now: int, action_words: set[str]) -> float:
    relevant = any(len(w) >= 4 and w not in _STOP for w in _words(f["text"]) & action_words)
    return DECAY ** max(0, now - f["last_used"]) + f["weight"] / ENGINE + relevant


def remember(session: Session, name: str, text: str, weight: int | None = None) -> list[dict]:
    """Adds a fact (moving the NPC to the newest end); when full, the lowest-scored fact goes, not the oldest."""
    if weight is None:
        players = {w for c in session.characters.values() for w in _words(c.name)}
        weight = NOTABLE if _words(text) & (_NOTABLE | players) else PLAIN
    now, name = _player_turns(session), canonical(session, name)
    facts = [fact(f) for f in session.npc_memory.pop(name, [])]
    # The new fact replaces one it says in full ("offered a job" / "offered the party a job").
    facts = [f for f in facts if not _words(f["text"]) <= _words(text)]
    # The same thing in slightly other words: once is enough ("offered to help find ..." four times, live 2026-12-28).
    if weight != ENGINE:
        same = next((f for f in facts if f["weight"] != ENGINE and _alike(f["text"], text)), None)
        if same:
            facts.remove(same)
            text = max(same["text"], text, key=len)
    facts.append({"text": text, "turn": now, "last_used": now, "weight": weight})
    while len(facts) > MAX_FACTS:
        facts.remove(min(facts, key=lambda f: (_score(f, now, set()), f["turn"])))
    session.npc_memory[name] = facts
    while len(session.npc_memory) > MAX_NPCS:
        del session.npc_memory[next(iter(session.npc_memory))]
    return facts


def gives_away(session: Session, name: str, text: str) -> bool:
    """The note mostly repeats this person's secret from their card, and the last two turns never said it."""
    from narrator.world import kuroshio  # lazy: world loads TOML
    card = next((n.card for n in kuroshio().npcs if n.name == canonical(session, name)), "")
    secret = re.search(r"Secret[^:]*: (.*?)(?= Voice:|$)", card)
    if not secret:
        return False
    content = lambda s: {w for w in _words(s) if len(w) >= 4 and w not in _STOP}  # noqa: E731
    shared = content(text) & content(secret[1]) - _names(name)
    said = content(" ".join(l for l in session.log[-24:] if not l.startswith("[")))
    return len(shared) >= 3 and len(shared - said) * 2 >= len(shared)


def _alike(a: str, b: str) -> bool:
    """Four fifths of the shorter note's words are in the longer; numbers must agree."""
    x, y = sorted((_words(a), _words(b)), key=len)
    digits = lambda s: {w for w in s if w.isdigit()}  # noqa: E731
    return len(x) >= 5 and len(x & y) >= 0.8 * len(x) and digits(x) == digits(y) and ("not" in x) == ("not" in y)


_FAMILY = r"(nephew|niece|brother|sister|mother|father|son|daughter|husband|wife)"


def own_family(session: Session, name: str, text: str) -> str:
    """"Ruth's nephew" in Mama Sato's notes was Mama Sato's (live, 2026-12-28): her card has the nephew, the player none."""
    from narrator.world import kuroshio  # lazy: world loads TOML
    card = next((n.card.lower() for n in kuroshio().npcs if n.name == canonical(session, name)), "")
    for c in session.characters.values():
        text = re.sub(rf"\b{re.escape(c.name)}['’]s {_FAMILY}\b",
                      lambda m: f"their own {m[1]}" if m[1].lower() in card else m[0], text, flags=re.I)
    return text


def their_own(session: Session, name: str, text: str) -> str:
    """Mama Sato: "You promised to find your nephew." The nephew is hers (live, 2026-12-29). Only family their card
    speaks of openly, so no secret gets out."""
    from narrator.world import kuroshio  # lazy: world loads TOML
    card = next((n.card.lower() for n in kuroshio().npcs if n.name == canonical(session, name)), "")
    card = re.sub(r"secret:[^.]*\.", "", card)
    return re.sub(rf"\b(y)our {_FAMILY}\b", lambda m: f"{'M' if m[1] == 'Y' else 'm'}y {m[2]}"
                  if re.search(rf"\b(?:her|his|their) {m[2].lower()}\b", card) else m[0], text, flags=re.I)


def not_the_players(session: Session, text: str) -> str:
    """"A faded photo of your nephew" on Ruth's desk: the nephew is Mama Sato's (live, 2026-12-29). For the story and the
    suggested moves. A relative the player spoke of as theirs stays theirs."""
    from narrator.world import kuroshio  # lazy: world loads TOML
    players = tuple(f"{i}: " for i in session.characters)

    def whose(m: re.Match) -> str:
        kin = m[1].lower()
        if any(l.startswith(players) and re.search(rf"\bmy {kin}\b", l, re.I) for l in session.log):
            return m[0]
        owners = [n.name for n in kuroshio().npcs if n.name in session.npc_memory
                  and re.search(rf"\b(?:her|his|their) {kin}\b", re.sub(r"secret:[^.]*\.", "", n.card.lower()))]
        return f"{owners[0]}'s {m[1]}" if len(owners) == 1 else m[0]

    return re.sub(rf"\b(?:your|my) {_FAMILY}\b", whose, text, flags=re.I)


def _mentioned(name: str, text: str, others: list[str]) -> bool:
    """The full name, or a word of it no other known person shares ("Sato", never "Mama"), as whole words."""
    low = f" {' '.join(re.findall(_LETTERS, text.lower()))} "
    full = " ".join(re.findall(_LETTERS, name.lower()))
    if not full:
        return False
    shared = {w for o in others if o != name for w in _names(o)}
    return f" {full} " in low or any(f" {w} " in low for w in _names(name) - shared)


def recall_block(session: Session, action: str) -> str:
    """'What X remembers: ...' for up to 3 people in the scene or named in the action; showing a fact refreshes it."""
    now, words = _player_turns(session), _words(action)
    keys = list(session.npc_memory)
    here = [n for n in keys
            if any(_mentioned(n, p, keys) for p in session.present) or _mentioned(n, action, keys)]
    lines = []
    for name in here[-SHOWN_NPCS:]:
        facts = session.npc_memory[name] = [fact(f) for f in session.npc_memory[name]]
        top = sorted(facts, key=lambda f: _score(f, now, words), reverse=True)[:SHOWN_FACTS]
        for f in top:
            f["last_used"] = now
        lines.append(f"What {name} remembers: {'; '.join(f['text'] for f in top)}.")
    return "\n".join(lines)
