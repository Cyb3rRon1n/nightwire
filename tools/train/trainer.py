"""One Train run at a time: start, pause, resume, stop, and step aside when the owner needs the GPU.

Pause finishes the unit in flight, then frees the GPU; stop cancels Train's own ComfyUI jobs at once. A run yields
(pauses itself) when the owner queues a ComfyUI job or someone is playing; the API's caller resumes it later."""
import asyncio
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from tools.train.run import Run, run_until


class Trainer:
    def __init__(self, root: Path, gpu, *, units_for: Callable[[str, str | None], list[dict]],
                 do_unit_for: Callable[[str, Run], Callable[[dict], Awaitable[dict]]],
                 live_players: Callable[[], Awaitable[int]], clock: Callable[[], float] = time.time,
                 on_end: Callable[[Run, str], None] | None = None):
        self.root, self.gpu, self.units_for, self.do_unit_for = root, gpu, units_for, do_unit_for
        self.live_players, self.clock, self.on_end = live_players, clock, on_end
        self.run: Run | None = None
        self.task: asyncio.Task | None = None
        self.state, self.why, self.left = "idle", "", 0.0
        self._asked: str | None = None
        self._started: float | None = None

    def status(self) -> dict:
        temp = getattr(self.gpu, "temp", None)
        left = self.left
        if self.state == "running" and self._started is not None:
            left = max(0.0, self.left - (self.clock() - self._started))
        return {"state": self.state, "why": self.why, "mode": self.run.mode if self.run else None,
                "gpu_c": temp() if callable(temp) else None,
                "left_s": round(left), "remaining": len(self.run.units) if self.run else 0,
                "run": self.run.dir.name if self.run else None}

    async def start(self, mode: str, minutes: int, focus: str | None = None) -> dict:
        if self.state in ("running",):
            return {"ok": False, "why": "a run is already going"}
        ok, why = await self.gpu.idle()
        if not ok:
            return {"ok": False, "why": why}
        try:
            units = self.units_for(mode, focus)
        except ValueError as e:  # e.g. a mode that isn't built yet
            return {"ok": False, "why": str(e)}
        if not units:
            return {"ok": False, "why": "nothing to practise for that focus"}
        name = time.strftime("%Y%m%d-%H%M%S") + f"-{mode}"
        self.run = Run.new(self.root / name, mode, units)
        self.left = minutes * 60
        self._go()
        return {"ok": True, "run": name}

    async def resume(self) -> dict:
        if not self.run or self.state not in ("paused", "yielded"):
            return {"ok": False, "why": "nothing to resume"}
        ok, why = await self.gpu.idle()
        if not ok:
            return {"ok": False, "why": why}
        self.run = Run.load(self.run.dir)
        self._go()
        return {"ok": True}

    def pause(self) -> None:
        self._asked = "pause"

    async def stop(self) -> None:
        self._asked = "stop"
        if self.task and not self.task.done():
            self.task.cancel()
        await self.gpu.stop_now()
        self.state, self.why = "stopped", "stopped by the owner"

    def _go(self) -> None:
        self._asked, self.state, self.why = None, "running", ""
        self.task = asyncio.create_task(self._loop())

    async def _control(self) -> str | None:
        if self._asked:
            return self._asked
        if await self.gpu.owner_wants_it():
            self.why = "the owner queued a render"
            return "yield"
        if await self.live_players():
            self.why = "a player is in a game"
            return "yield"
        await self.gpu.cool()
        return None

    async def _loop(self) -> None:
        started = self._started = self.clock()
        try:
            ended = await run_until(self.run, started + self.left, self.do_unit_for(self.run.mode, self.run), control=self._control,
                                    clock=self.clock)
        except asyncio.CancelledError:
            return  # stop() already freed the GPU and set the state
        self.left, self._started = max(0.0, self.left - (self.clock() - started)), None
        await self.gpu.free()
        self.state = {"pause": "paused", "yield": "yielded", "stop": "stopped"}.get(ended, "done")
        if self.on_end and self.state in ("done", "stopped"):
            self.on_end(self.run, self.state)
