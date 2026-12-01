"""One Train run at a time: start, pause, resume, stop, and step aside when the owner needs the GPU.

- Pause finishes the unit in flight, then frees the GPU. Stop cancels Train's own ComfyUI jobs at once.
- A run yields (pauses itself) when the owner queues a ComfyUI job or someone is playing. It frees nothing then (the
  owner's job is about to use the GPU anyway) and resumes by itself after 5 idle minutes.
- An error pauses the run with the reason. A service restart finds the unfinished run on disk and offers Resume.
- Start and Resume take a lock, so a double click can't start two loops."""
import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from tools.train.run import Run, run_until

IDLE_BEFORE_RESUME_S = 300
WATCH_EVERY_S = 30


class Trainer:
    def __init__(self, root: Path, gpu, *, units_for: Callable[[str, str | None], list[dict]],
                 do_unit_for: Callable[[str, Run], Callable[[dict], Awaitable[dict]]],
                 live_players: Callable[[], Awaitable[int]], clock: Callable[[], float] = time.time,
                 on_end: Callable[[Run, str], None] | None = None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self.root, self.gpu, self.units_for, self.do_unit_for = root, gpu, units_for, do_unit_for
        self.live_players, self.clock, self.on_end, self.sleep = live_players, clock, on_end, sleep
        self.run: Run | None = None
        self.task: asyncio.Task | None = None
        self.watcher: asyncio.Task | None = None
        self.state, self.why = "idle", ""
        self._asked: str | None = None
        self._started: float | None = None
        self._lock = asyncio.Lock()

    @property
    def left(self) -> float:
        if not self.run:
            return 0.0
        if self.state == "running" and self._started is not None:
            return max(0.0, self.run.left - (self.clock() - self._started))
        return self.run.left

    def status(self) -> dict:
        temp = getattr(self.gpu, "temp", None)
        return {"state": self.state, "why": self.why, "mode": self.run.mode if self.run else None,
                "gpu_c": temp() if callable(temp) else None, "left_s": round(self.left),
                "remaining": len(self.run.units) if self.run else 0, "run": self.run.dir.name if self.run else None}

    def recover(self) -> None:
        """After a restart: the newest run with units left and no history entry becomes a paused run."""
        ended = set()
        if (self.root / "runs.jsonl").exists():
            ended = {json.loads(x)["run"] for x in (self.root / "runs.jsonl").read_text().splitlines() if x.strip()}
        for m in sorted(self.root.glob("*/manifest.json"), reverse=True):
            run = Run.load(m.parent)
            if run.units and run.dir.name not in ended:
                self.run, self.state, self.why = run, "paused", "interrupted (the service restarted)"
                return

    async def start(self, mode: str, minutes: int, focus: str | None = None) -> dict:
        async with self._lock:
            if self.state in ("running", "yielded"):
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
            n = 1
            while (self.root / name).exists():  # two starts in one second
                n, name = n + 1, f"{time.strftime('%Y%m%d-%H%M%S')}-{mode}-{n + 1}"
            run = Run.new(self.root / name, mode, units)
            run.left = minutes * 60
            run.save()
            self._go(run)
            return {"ok": True, "run": name}

    async def resume(self) -> dict:
        async with self._lock:
            if not self.run or self.state not in ("paused", "yielded"):
                return {"ok": False, "why": "nothing to resume"}
            ok, why = await self.gpu.idle()
            if not ok:
                return {"ok": False, "why": why}
            self._go(Run.load(self.run.dir))
            return {"ok": True}

    def pause(self) -> None:
        self._asked = "pause"
        self._stop_watching()

    async def stop(self) -> None:
        self._asked = "stop"
        self._stop_watching()
        if self.task and not self.task.done():
            self.task.cancel()
        try:
            players = await self.live_players()
        except Exception:  # noqa: BLE001
            players = 1  # unsure: keep the narrator loaded
        await self.gpu.stop_now(unload_models=not players)
        if self.run and self.state != "stopped":
            self.run.left = self.left
            self.run.save()
            if self.on_end:
                self.on_end(self.run, "stopped")
        self.state, self.why = "stopped", "stopped by the owner"

    def _go(self, run: Run) -> None:
        self.run, self._asked, self.state, self.why = run, None, "running", ""
        self.task = asyncio.create_task(self._loop(run))

    def _stop_watching(self) -> None:
        if self.watcher and not self.watcher.done():
            self.watcher.cancel()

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

    async def _loop(self, run: Run) -> None:
        started = self._started = self.clock()
        ended = "error"
        try:
            ended = await run_until(run, started + run.left, self.do_unit_for(run.mode, run), control=self._control,
                                    clock=self.clock)
        except asyncio.CancelledError:
            raise  # stop() frees the GPU, records and sets the state
        except Exception as e:  # noqa: BLE001 - the loop itself broke (ComfyUI or Ollama unreachable): pause, say why
            self.why = f"error: {type(e).__name__}: {e}"
        finally:
            run.left, self._started = max(0.0, run.left - (self.clock() - started)), None
            run.save()
        if ended == "error" and not self.why.startswith("error"):
            self.why = "error: three units failed in a row (see the run log)"
        if ended != "yield":  # a yield leaves the GPU to whoever wants it; freeing would unload their models
            await self._free()
        self.state = {"pause": "paused", "yield": "yielded", "stop": "stopped", "error": "paused"}.get(ended, "done")
        if ended == "yield":
            self.watcher = asyncio.create_task(self._watch())
        if self.on_end and self.state in ("done", "stopped"):
            self.on_end(run, self.state)

    async def _free(self) -> None:
        try:
            await self.gpu.free(unload_models=not await self.live_players())  # never unload a live player's narrator
        except Exception as e:  # noqa: BLE001 - a box that can't be reached has nothing loaded by us to free
            self.why = self.why or f"couldn't free the GPU: {e}"

    async def _watch(self) -> None:
        """After a yield: resume once the box has been idle (no foreign jobs, no players) for 5 minutes."""
        quiet = 0.0
        while self.state == "yielded":
            await self.sleep(WATCH_EVERY_S)
            try:
                idle = (await self.gpu.idle())[0] and not await self.live_players()
            except Exception:  # noqa: BLE001 - try again next round
                idle = False
            quiet = quiet + WATCH_EVERY_S if idle else 0.0
            if quiet >= IDLE_BEFORE_RESUME_S:
                await self.resume()
                return
