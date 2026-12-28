"""What the running game is doing, for the Studio's Game tab (GET /api/status). Read-only and in memory: nothing here is
saved, and nothing here may break a turn."""

import statistics
import time
from collections import deque
from pathlib import Path

from engine.session import Session
from narrator import clock
from narrator.face import PhotoError
from narrator.ties import Tie

# Log line -> (level, plain words). alarm = something failed; handled = the game caught it and went on. Counted over 288
# healthy soak turns (2026-12-27): no alarm lines at all, handled ones most turns, so an alarm means something.
PROBLEMS = {
    "[image error": ("alarm", "A picture failed"),
    "[audio error": ("alarm", "A voice line failed"),
    "[summary error": ("alarm", "The story summary failed; the last one is kept"),
    "[referee error": ("alarm", "The after-turn check failed, so changes this turn may be missing"),
    "[chips error": ("alarm", "Suggested moves failed"),
    "[empty reply": ("alarm", "The game master's reply came back empty"),
    "[tool error": ("handled", "The game master tried something the rules don't allow; ignored"),
    "[not possible": ("handled", "Something that wasn't there was stopped"),
    "[redo": ("handled", "An impossible action was told again as failing"),
    "[repeat redo": ("handled", "A reply repeated earlier lines and was redone"),
    "[voice filtered": ("handled", "The game master spoke for a player; the line was dropped"),
    "[roll skipped": ("handled", "An extra dice roll was skipped"),
    "[sample line cut": ("handled", "A copied sample line was cut"),
    "[chips dropped": ("handled", "A suggested move didn't fit and was dropped"),
}
RECENT_TURNS = 3   # an alarm asks for a look until this many turns have gone by since
USUAL_FROM = 5     # turns before "slower than usual" means anything
SLOW_TIMES, SLOW_SECONDS, STUCK_SECONDS = 2.5, 60, 300
KEEP = 5           # games kept, newest first

told: dict[str, list[Tie]] = {}  # session id -> the ties in its latest narrator prompt (server/narration.py)


def is_refusal(error: Exception) -> bool:
    """The game telling a player no ("roll first"), as opposed to something breaking: a plain ValueError raised by the
    server's own rules. Model, picture and voice failures are ValueErrors too, but come from narrator/."""
    if isinstance(error, PhotoError):  # "no clear face" is a refusal; a photo reader that broke has a cause
        return error.__cause__ is None
    tb = error.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return type(error) is ValueError and tb is not None and Path(tb.tb_frame.f_code.co_filename).parent == Path(__file__).parent


class _Game:
    def __init__(self) -> None:
        self.turns = 0
        self.running: tuple[str, float] | None = None
        self.last: dict | None = None
        self.seconds: deque[float] = deque(maxlen=30)
        self.problems: deque[dict] = deque(maxlen=20)
        self.at = 0.0

    def usual(self) -> float | None:
        return statistics.median(self.seconds) if len(self.seconds) >= USUAL_FROM else None


class Monitor:
    def __init__(self, now=time.time) -> None:
        self._now = now
        self._games: dict[str, _Game] = {}

    def start(self, session: Session, kind: str) -> int:
        """Call before a turn; pass the result to end()."""
        game = self._games.setdefault(session.session_id, _Game())
        game.running, game.at = (kind, self._now()), self._now()
        for old in sorted(self._games, key=lambda s: self._games[s].at)[:-KEEP]:
            del self._games[old]
            told.pop(old, None)
        return len(session.log)

    def end(self, session: Session, mark: int, error: Exception | None = None) -> None:
        game = self._games.get(session.session_id)
        if game is None or game.running is None:
            return
        (kind, began), game.running, game.at = game.running, None, self._now()
        if error is not None and is_refusal(error):
            return
        private = kind == "text"  # phone texts stay between the player and the contact
        game.turns += kind in ("action", "roll", "text", "join")
        if error is not None:
            self._problem(game, "alarm", "A turn failed", "" if private else f"{type(error).__name__}: {error}")
        self._scan(game, session.log[mark:], private)
        if kind in ("action", "roll"):
            seconds, usual = self._now() - began, game.usual()
            slow = usual is not None and seconds > SLOW_SECONDS and seconds > SLOW_TIMES * usual
            game.last = {"seconds": round(seconds), "usual_seconds": usual and round(usual), "slow": slow}
            game.seconds.append(seconds)

    def _scan(self, game: _Game, lines: list[str], private: bool) -> None:
        for line in lines:
            for start, (level, text) in PROBLEMS.items():
                if line.startswith(start):
                    self._problem(game, level, text, "" if private else line.strip("[]"))
            if line.startswith("[referee: ") and line.endswith("ignored]"):
                self._problem(game, "handled", "A claim that wasn't in the scene was ignored", "" if private else line.strip("[]"))

    def _problem(self, game: _Game, level: str, text: str, detail: str) -> None:
        game.problems.append({"level": level, "text": text, "detail": detail[:160], "at": round(self._now()), "turn": game.turns})

    def view(self, sessions: dict[str, Session], players: int) -> dict:
        games = [self._game(sessions[sid], g) for sid, g in sorted(self._games.items(), key=lambda x: -x[1].at) if sid in sessions]
        look = any(g["needs_look"] for g in games)
        return {"status": "look" if look else "good", "players": players, "games": games}

    def _game(self, session: Session, game: _Game) -> dict:
        running = game.running and {"kind": game.running[0], "seconds": round(self._now() - game.running[1])}
        stuck = bool(running) and running["seconds"] > max(STUCK_SECONDS, SLOW_TIMES * (game.usual() or 0))
        alarm = any(p["level"] == "alarm" and p["turn"] > game.turns - RECENT_TURNS for p in game.problems)
        return {
            "id": session.session_id, "needs_look": stuck or alarm, "stuck": stuck,
            "place": session.location, "night": session.night, "time": clock.stretch(session), "here": list(session.present),
            "running": running, "last_turn": game.last,
            "ties": [{"from": t.source, "to": t.target, "kind": t.kind, "secret": t.secret, "what": t.what}
                     for t in told.get(session.session_id, [])],
            "problems": [{k: v for k, v in p.items() if k != "turn"} for p in reversed(game.problems)],
        }
