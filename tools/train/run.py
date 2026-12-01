"""A Train run: small units until a deadline. Each finished unit is logged and dropped from the manifest at once, so
a pause, a stop or a crash loses at most the unit in flight, and a resume picks up the rest."""
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Run:
    dir: Path
    mode: str
    units: list[dict] = field(default_factory=list)

    @classmethod
    def new(cls, dir: Path, mode: str, units: list[dict]) -> "Run":
        dir.mkdir(parents=True, exist_ok=True)
        run = cls(dir, mode, list(units))
        run.save()
        return run

    @classmethod
    def load(cls, dir: Path) -> "Run":
        m = json.loads((dir / "manifest.json").read_text())
        return cls(dir, m["mode"], m["units"])

    def save(self) -> None:
        tmp = self.dir / "manifest.json.tmp"  # write then rename: a crash never leaves half a manifest
        tmp.write_text(json.dumps({"mode": self.mode, "units": self.units}, indent=1))
        tmp.replace(self.dir / "manifest.json")

    def log(self, unit: dict, result: dict) -> None:
        with (self.dir / "log.jsonl").open("a") as f:
            f.write(json.dumps({"id": unit["id"], "at": time.time(), **result}) + "\n")


async def run_until(run: Run, deadline: float, do_unit: Callable[[dict], Awaitable[dict]],
                    control: Callable[[], Awaitable[str | None]] | None = None, clock: Callable[[], float] = time.time) -> str:
    """Runs units until done, the deadline, or a pause/stop/yield from `control`. Returns what ended it."""
    while run.units:
        if clock() >= deadline:
            return "deadline"
        if control and (asked := await control()) in ("pause", "stop", "yield"):
            return asked
        unit = run.units[0]
        result = await do_unit(unit)
        run.log(unit, result)
        run.units.pop(0)
        run.save()
    return "done"
