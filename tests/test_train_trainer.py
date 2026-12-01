import asyncio

from tools.train.trainer import Trainer


class FakeGpu:
    def __init__(self, busy=None):
        self.busy, self.owner, self.freed, self.stopped = busy, False, 0, 0

    async def idle(self):
        return (False, self.busy) if self.busy else (True, "")

    async def owner_wants_it(self):
        return self.owner

    async def cool(self):
        pass

    async def free(self):
        self.freed += 1

    async def stop_now(self):
        self.stopped += 1


def _trainer(tmp_path, gpu=None, players=0, gate=None):
    done = []
    async def do_unit(unit):
        if gate:
            await gate.wait()
        done.append(unit["id"])
        return {}
    async def live():
        return players
    t = Trainer(tmp_path, gpu or FakeGpu(), units_for=lambda mode, focus: [{"id": f"u{i}"} for i in range(3)],
                do_unit_for=lambda mode, run: do_unit, live_players=live)
    return t, done


async def test_a_run_goes_to_the_end_and_frees_the_gpu(tmp_path):
    t, done = _trainer(tmp_path)
    assert (await t.start("pictures", minutes=30))["ok"]
    await t.task
    assert done == ["u0", "u1", "u2"] and t.status()["state"] == "done" and t.gpu.freed == 1


async def test_it_will_not_start_on_a_busy_gpu_and_says_why(tmp_path):
    t, _ = _trainer(tmp_path, gpu=FakeGpu(busy="ComfyUI is busy with 1 job(s)"))
    r = await t.start("pictures", minutes=30)
    assert not r["ok"] and "ComfyUI" in r["why"]


async def test_pause_finishes_the_unit_frees_the_gpu_and_resume_does_the_rest(tmp_path):
    gate = asyncio.Event()
    t, done = _trainer(tmp_path, gate=gate)
    await t.start("game", minutes=30)
    await asyncio.sleep(0)
    t.pause()
    gate.set()
    await t.task
    assert t.status()["state"] == "paused" and done == ["u0"] and t.gpu.freed == 1
    await t.resume()
    await t.task
    assert done == ["u0", "u1", "u2"] and t.status()["state"] == "done"


async def test_stop_now_cancels_our_jobs_at_once(tmp_path):
    gate = asyncio.Event()
    t, done = _trainer(tmp_path, gate=gate)
    await t.start("pictures", minutes=30)
    await asyncio.sleep(0)
    await t.stop()
    assert t.gpu.stopped == 1 and t.status()["state"] == "stopped" and done == []


async def test_it_steps_aside_for_the_owners_render_or_a_live_player(tmp_path):
    gpu = FakeGpu()
    gpu.owner = True
    t, done = _trainer(tmp_path, gpu=gpu)
    await t.start("pictures", minutes=30)
    await t.task
    assert t.status()["state"] == "yielded" and done == [] and gpu.freed == 1
    t2, done2 = _trainer(tmp_path / "b", players=1)
    await t2.start("game", minutes=30)
    await t2.task
    assert t2.status()["state"] == "yielded" and "player" in t2.status()["why"]


async def test_a_mode_that_isnt_built_or_an_empty_focus_is_refused_with_a_reason(tmp_path):
    def units_for(mode, focus):
        if mode == "game":
            raise ValueError("game practice isn't built yet")
        return []
    async def live():
        return 0
    t = Trainer(tmp_path, FakeGpu(), units_for=units_for, do_unit_for=lambda m, r: None, live_players=live)
    assert (await t.start("game", 30)) == {"ok": False, "why": "game practice isn't built yet"}
    assert not (await t.start("pictures", 30, focus="nobody"))["ok"]


async def test_status_counts_time_down_while_running_and_reports_the_gpu_temperature(tmp_path):
    gate = asyncio.Event()
    now = [1000.0]
    t, _ = _trainer(tmp_path, gate=gate)
    t.clock = lambda: now[0]
    t.gpu.temp = lambda: 61
    await t.start("pictures", minutes=30)
    await asyncio.sleep(0)
    now[0] += 600
    s = t.status()
    assert s["left_s"] == 1200 and s["gpu_c"] == 61 and s["state"] == "running"
    gate.set()
    await t.task
