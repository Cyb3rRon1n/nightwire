import asyncio
import json

from tools.train.trainer import Trainer


class FakeGpu:
    def __init__(self, busy=None):
        self.busy, self.owner, self.freed, self.stopped, self.unloads = busy, False, 0, 0, []

    async def idle(self):
        return (False, self.busy) if self.busy else (True, "")

    async def owner_wants_it(self):
        return self.owner

    async def cool(self):
        pass

    async def free(self, unload_models=True):
        self.freed += 1
        self.unloads.append(unload_models)

    async def stop_now(self, unload_models=True):
        self.stopped += 1
        self.unloads.append(unload_models)


async def _nosleep(s):
    await asyncio.sleep(0)


def _trainer(tmp_path, gpu=None, players=0, gate=None, fail=None, ended=None):
    done, live = [], {"n": players}
    async def do_unit(unit):
        if gate:
            await gate.wait()
        if fail and unit["id"] in fail:
            raise RuntimeError("boom")
        done.append(unit["id"])
        return {"flags": []}
    async def live_players():
        return live["n"]
    t = Trainer(tmp_path, gpu or FakeGpu(), units_for=lambda mode, focus: [{"id": f"u{i}"} for i in range(3)],
                do_unit_for=lambda mode, run: do_unit, live_players=live_players, sleep=_nosleep,
                on_end=(lambda run, state: ended.append(state)) if ended is not None else None)
    t.live = live
    return t, done


async def test_a_run_goes_to_the_end_frees_the_gpu_and_is_recorded(tmp_path):
    ended = []
    t, done = _trainer(tmp_path, ended=ended)
    assert (await t.start("pictures", minutes=30))["ok"]
    await t.task
    assert done == ["u0", "u1", "u2"] and t.status()["state"] == "done" and t.gpu.freed == 1 and ended == ["done"]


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


async def test_stop_now_cancels_our_jobs_at_once_and_records_the_run(tmp_path):
    gate, ended = asyncio.Event(), []
    t, done = _trainer(tmp_path, gate=gate, ended=ended)
    await t.start("pictures", minutes=30)
    await asyncio.sleep(0)
    await t.stop()
    assert t.gpu.stopped == 1 and t.status()["state"] == "stopped" and done == [] and ended == ["stopped"]


async def test_a_double_start_runs_one_loop(tmp_path):
    t, done = _trainer(tmp_path)
    a, b = await asyncio.gather(t.start("pictures", 30), t.start("pictures", 30))
    await t.task
    assert sorted([a["ok"], b["ok"]]) == [False, True] and done == ["u0", "u1", "u2"]


async def test_an_error_pauses_the_run_with_the_reason_and_it_can_resume(tmp_path):
    t, done = _trainer(tmp_path, fail={"u0", "u1", "u2"})
    await t.start("pictures", 30)
    await t.task
    s = t.status()
    assert s["state"] == "paused" and s["why"].startswith("error") and t.gpu.freed == 1


async def test_yielding_frees_nothing_and_resumes_after_five_quiet_minutes(tmp_path):
    gpu = FakeGpu()
    gpu.owner = True
    t, done = _trainer(tmp_path, gpu=gpu)
    await t.start("pictures", minutes=30)
    await t.task
    assert t.status()["state"] == "yielded" and done == [] and gpu.freed == 0
    gpu.owner = False
    await t.watcher
    await t.task
    assert done == ["u0", "u1", "u2"] and t.status()["state"] == "done"


async def test_a_live_players_narrator_is_never_unloaded(tmp_path):
    gate = asyncio.Event()
    t, _ = _trainer(tmp_path, gate=gate)
    await t.start("game", 30)
    await asyncio.sleep(0)
    t.live["n"] = 1  # a player joins, then the owner pauses: free ComfyUI, keep the shared narrator loaded
    t.pause()
    gate.set()
    await t.task
    assert t.status()["state"] == "paused" and t.gpu.unloads == [False]


async def test_a_run_cut_off_by_a_restart_comes_back_paused(tmp_path):
    gate = asyncio.Event()
    t, _ = _trainer(tmp_path, gate=gate)
    await t.start("pictures", minutes=30)
    await asyncio.sleep(0)
    t.task.cancel()  # the process dies
    again, done = _trainer(tmp_path)
    again.recover()
    assert again.status()["state"] == "paused" and "restarted" in again.status()["why"]
    await again.resume()
    await again.task
    assert done == ["u0", "u1", "u2"]
    (tmp_path / "runs.jsonl").write_text(json.dumps({"run": again.run.dir.name}) + "\n")
    third, _ = _trainer(tmp_path)
    third.recover()
    assert third.status()["state"] == "idle"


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
