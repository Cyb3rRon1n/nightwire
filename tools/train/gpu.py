"""The GPU lock for Train: one GPU job at a time on the 12 GB 4070 (ComfyUI and the narrator don't fit together).
Train starts only when ComfyUI's queue and Ollama hold nothing of anyone else's, waits out heat (74 -> 62 C, the
gentle rule), and frees, stops or yields touching only the prompts and models it started itself."""
from collections.abc import Awaitable, Callable

HOT_C, COOL_C = 74, 62


class Gpu:
    def __init__(self, http, comfy: str, ollama: str, *, temp: Callable[[], int | None],
                 sleep: Callable[[float], Awaitable[None]]):
        self.http, self.comfy, self.ollama, self.temp, self.sleep = http, comfy.rstrip("/"), ollama.rstrip("/"), temp, sleep
        self.prompts: set[str] = set()  # ComfyUI prompt ids Train submitted
        self.models: set[str] = set()  # Ollama models Train loaded

    async def _queue(self) -> tuple[list[str], list[str]]:
        q = await self.http.get_json(f"{self.comfy}/queue")
        return [i[1] for i in q.get("queue_running", [])], [i[1] for i in q.get("queue_pending", [])]

    async def owner_wants_it(self) -> bool:
        running, pending = await self._queue()
        return any(p not in self.prompts for p in running + pending)

    async def idle(self) -> tuple[bool, str]:
        running, pending = await self._queue()
        if foreign := [p for p in running + pending if p not in self.prompts]:
            return False, f"ComfyUI is busy with {len(foreign)} job(s)"
        names = [m["name"] for m in (await self.http.get_json(f"{self.ollama}/api/ps")).get("models", [])]
        if foreign := [n for n in names if n not in self.models]:
            return False, f"Ollama has {', '.join(foreign)} loaded"
        return True, ""

    async def cool(self) -> None:
        """Hot: wait until cool. An unreadable temperature never blocks (same rule as the renders)."""
        t = self.temp()
        if t is None or t < HOT_C:
            return
        while t is not None and t > COOL_C:
            await self.sleep(20)
            t = self.temp()

    async def free(self, unload_models: bool = True) -> None:
        """ComfyUI drops its models; Ollama drops the models Train loaded (unless `unload_models` is False, e.g. a
        player's narrator uses the same model), then waits until /api/ps confirms they're gone."""
        await self.http.post_json(f"{self.comfy}/free", {"unload_models": True, "free_memory": True})
        if unload_models:
            for m in sorted(self.models):
                await self.http.post_json(f"{self.ollama}/api/generate", {"model": m, "keep_alive": 0})
            for _ in range(10):  # unloading is asynchronous; a quick Resume would see "our" model as foreign
                names = {x["name"] for x in (await self.http.get_json(f"{self.ollama}/api/ps")).get("models", [])}
                if not names & self.models:
                    break
                await self.sleep(1)
        self.models.clear()

    async def stop_now(self, unload_models: bool = True) -> None:
        running, pending = await self._queue()
        if ours := [p for p in pending if p in self.prompts]:
            await self.http.post_json(f"{self.comfy}/queue", {"delete": ours})
        for p in running:
            if p in self.prompts:
                await self.http.post_json(f"{self.comfy}/interrupt", {"prompt_id": p})
        await self.free(unload_models)
