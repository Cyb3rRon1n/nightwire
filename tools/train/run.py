"""A Train run: small units until a deadline. Each finished unit is logged and dropped from the manifest at once, so
a pause, a stop or a crash loses at most the unit in flight, and a resume picks up the rest. A unit that raises is
logged with its error and dropped (one bad unit costs one unit); three in a row end the run as "error", since that is
the box (ComfyUI or Ollama down), not the unit."""
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path


MAX_ERRORS_IN_A_ROW = 3


@dataclass
class Run:
    dir: Path
    mode: str
    units: list[dict] = field(default_factory=list)
    left: float = 0.0  # seconds of the owner's chosen length still to run (kept for a resume after a restart)

    @classmethod
    def new(cls, dir: Path, mode: str, units: list[dict]) -> "Run":
        dir.mkdir(parents=True, exist_ok=True)
        run = cls(dir, mode, list(units))
        run.save()
        return run

    @classmethod
    def load(cls, dir: Path) -> "Run":
        m = json.loads((dir / "manifest.json").read_text())
        return cls(dir, m["mode"], m["units"], m.get("left", 0.0))

    def save(self) -> None:
        tmp = self.dir / "manifest.json.tmp"  # write then rename: a crash never leaves half a manifest
        tmp.write_text(json.dumps({"mode": self.mode, "units": self.units, "left": self.left}, indent=1))
        tmp.replace(self.dir / "manifest.json")

    def log(self, unit: dict, result: dict) -> None:
        with (self.dir / "log.jsonl").open("a") as f:
            f.write(json.dumps({"id": unit["id"], "at": time.time(), **result}) + "\n")


async def run_until(run: Run, deadline: float, do_unit: Callable[[dict], Awaitable[dict]],
                    control: Callable[[], Awaitable[str | None]] | None = None, clock: Callable[[], float] = time.time) -> str:
    """Runs units until done, the deadline, a pause/stop/yield from `control`, or repeated errors. Returns what ended it."""
    errors = 0
    while run.units:
        if clock() >= deadline:
            return "deadline"
        if control and (asked := await control()) in ("pause", "stop", "yield"):
            return asked
        unit = run.units[0]
        try:
            result = await do_unit(unit)
            errors = 0
        except Exception as e:  # noqa: BLE001 - log it, drop the unit, carry on
            result = {"error": f"{type(e).__name__}: {e}", "flags": []}
            errors += 1
        run.log(unit, result)
        run.units.pop(0)
        run.save()
        if errors >= MAX_ERRORS_IN_A_ROW:
            return "error"
    return "done"
