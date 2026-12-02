"""Game practice: simulated players (tools/train/player.py) play short sessions through the real turn pipeline
(tools/soak_test.play_turn) in the run's own session store. **Never the real sessions folder**, so practice can't
become lore cards. Each turn is checked in code (errors, tool errors, state that can't be true) and tagged for
coverage; the session's last unit is the judge (contradictions), whose model stage plugs in when installed."""
import json
from pathlib import Path

from tools.train.player import PERSONAS, next_action

PLAYER = "kaito"
TURNS_PER_SESSION = 10


def pick_personas(coverage: dict, focus: str | None = None, sessions: int = 6) -> list[str]:
    """Least-played personas first; `focus` (comma list of personas) narrows it."""
    wanted = [p.strip() for p in focus.split(",")] if focus else list(PERSONAS)
    wanted = [p for p in wanted if p in PERSONAS] or list(PERSONAS)
    played = coverage.get("personas", {})
    order = sorted(wanted, key=lambda p: (played.get(p, 0), list(PERSONAS).index(p)))
    return [order[k % len(order)] for k in range(sessions)]


def game_units(personas: list[str], turns: int = TURNS_PER_SESSION) -> list[dict]:
    units = []
    for k, persona in enumerate(personas):
        units += [{"id": f"s{k}-t{n}", "session": k, "persona": persona, "turn": n, "kind": "turn"} for n in range(1, turns + 1)]
        units.append({"id": f"s{k}-judge", "session": k, "persona": persona, "kind": "judge"})
    return units


def invariant_breaks(session) -> list[str]:
    """State that can't be true whatever the story says."""
    out = []
    for c in session.characters.values():
        if not 0 <= c.health <= c.max_health:
            out.append(f"{c.name}'s health is {c.health} of {c.max_health}")
        if not 0 <= c.humanity <= 100:
            out.append(f"{c.name}'s humanity is {c.humanity}")
        if c.installments_owed < 0:
            out.append(f"{c.name} owes {c.installments_owed} installments")
    return out


def turn_problems(row: dict, new_lines: list[str]) -> list[str]:
    problems = [f"the turn crashed: {row['error']}"] if row.get("error") else []
    problems += [f"tool error: {line[:160]}" for line in new_lines if line.startswith("[tool error")]
    return problems


def last_narration(log: list[str]) -> str:
    for line in reversed(log):
        if line and not line.startswith("[") and ":" not in line[:24]:
            return line[:800]
    return ""


def tried(log: list[str]) -> list[str]:
    return [line.split(": ", 1)[1] for line in log if line.startswith(f"{PLAYER}: ")]


def tags_for(session, row: dict, persona: str, new_lines: list[str]) -> dict:
    return {"persona": persona, "area": PERSONAS[persona][0], "location": session.location,
            "present": sorted(session.present), "rolled": "roll" in row,
            "referee_notes": sum(line.startswith("[referee") for line in new_lines)}


def add_coverage(coverage: dict, tags: dict) -> dict:
    for key in ("persona", "area", "location"):
        bucket = coverage.setdefault(key + "s", {})
        bucket[str(tags[key])] = bucket.get(str(tags[key]), 0) + 1
    return coverage


def verified_contradictions(pairs: list[dict], transcript: str) -> list[dict]:
    """Keeps a judge's contradiction only when both quoted lines really are in the transcript (a judge model can
    invent quotes; research 2026-12-01)."""
    return [p for p in pairs if p.get("earlier") and p.get("later") and p["earlier"] in transcript and p["later"] in transcript]


class GamePractice:
    """do(unit) for a game run. `play_turn`, `chat` and `contradictions` are injected; `new_session` makes the
    practice player's session (the soak's Kaito set-up by default)."""

    def __init__(self, run_dir: Path, *, store, client, images, tts, chat, play_turn, new_session,
                 contradictions=None, coverage_path: Path | None = None, seed: int = 1):
        self.run_dir, self.store, self.client, self.images, self.tts = run_dir, store, client, images, tts
        self.chat, self.play_turn, self.new_session, self.contradictions = chat, play_turn, new_session, contradictions
        self.coverage_path, self.seed = coverage_path, seed

    def _session(self, k: int):
        sid = f"practice-{self.run_dir.name}-s{k}"
        return self.store.load(sid) or self.new_session(sid)

    async def do(self, unit: dict) -> dict:
        session = self._session(unit["session"])
        if unit["kind"] == "judge":
            return await self._judge(unit, session)
        if unit["kind"] == "replay":
            return await self._replay(unit, session)
        action = await next_action(self.chat, unit["persona"], last_narration(session.log), tried(session.log),
                                   self.seed * 1000 + unit["session"] * 50 + unit["turn"])
        start, row = len(session.log), {"action": action}
        await self.play_turn(session, self.client, self.store, self.images, self.tts, PLAYER, action, row)
        self.store.save(session)
        new = session.log[start:]
        tags = tags_for(session, row, unit["persona"], new)
        if self.coverage_path:
            cov = json.loads(self.coverage_path.read_text()) if self.coverage_path.exists() else {}
            self.coverage_path.write_text(json.dumps(add_coverage(cov, tags), indent=1, sort_keys=True))
        problems = turn_problems(row, new) + invariant_breaks(session)
        finding = None
        if problems:
            finding = {"kind": "game", "unit": unit, "flags": problems, "action": action,
                       "narration": last_narration(session.log)[:400], "area": tags["area"],
                       "actions": tried(session.log)}
        return {"row": row, "tags": tags, "flags": problems, "finding": finding}

    async def _replay(self, unit: dict, session) -> dict:
        """A kept game finding's moves, played again in a fresh session: any problem now means the fix regressed."""
        problems = []
        for action in unit["actions"]:
            start, row = len(session.log), {"action": action}
            await self.play_turn(session, self.client, self.store, self.images, self.tts, PLAYER, action, row)
            problems += turn_problems(row, session.log[start:])
        self.store.save(session)
        problems += invariant_breaks(session)
        finding = None
        if problems:
            finding = {"kind": "game", "unit": unit, "flags": ["regression: " + p for p in problems], "action": unit["actions"][-1],
                       "narration": last_narration(session.log)[:400], "area": PERSONAS[unit["persona"]][0],
                       "actions": unit["actions"]}
        return {"flags": problems, "finding": finding}

    async def _judge(self, unit: dict, session) -> dict:
        if not self.contradictions:
            return {"flags": [], "finding": None, "judge": "not installed"}
        transcript = "\n".join(session.log)
        pairs = verified_contradictions(await self.contradictions(transcript), transcript)
        if not pairs:
            return {"flags": [], "finding": None}
        flags = [f"\"{p['earlier'][:120]}\" vs \"{p['later'][:120]}\"" for p in pairs]
        return {"flags": flags, "finding": {"kind": "contradiction", "unit": unit, "flags": flags,
                                            "area": PERSONAS[unit["persona"]][0], "actions": tried(session.log)}}
