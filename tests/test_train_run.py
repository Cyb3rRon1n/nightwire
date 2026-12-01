import json

from tools.train.run import Run, run_until


def _run(tmp_path, n=3):
    return Run.new(tmp_path / "r1", "pictures", [{"id": f"u{i}"} for i in range(n)])


async def test_units_run_in_order_and_each_is_logged_as_it_finishes(tmp_path):
    run, seen = _run(tmp_path), []
    async def do(unit):
        seen.append(unit["id"])
        return {"ok": True}
    assert await run_until(run, deadline=1e12, do_unit=do) == "done"
    assert seen == ["u0", "u1", "u2"]
    lines = [json.loads(x) for x in (tmp_path / "r1" / "log.jsonl").read_text().splitlines()]
    assert [x["id"] for x in lines] == seen and all(x["ok"] for x in lines)
    assert json.loads((tmp_path / "r1" / "manifest.json").read_text())["units"] == []


async def test_the_deadline_stops_between_units_and_a_resume_finishes_only_the_rest(tmp_path):
    run, clock, seen = _run(tmp_path), iter([0, 99]), []
    async def do(unit):
        seen.append(unit["id"])
        return {}
    assert await run_until(run, deadline=10, do_unit=do, clock=lambda: next(clock)) == "deadline"
    assert seen == ["u0"]
    again = Run.load(tmp_path / "r1")
    assert await run_until(again, deadline=1e12, do_unit=do) == "done"
    assert seen == ["u0", "u1", "u2"]


async def test_pause_and_stop_are_read_between_units(tmp_path):
    run, asks = _run(tmp_path), iter([None, "pause"])
    async def do(unit):
        return {}
    async def control():
        return next(asks)
    assert await run_until(run, deadline=1e12, do_unit=do, control=control) == "pause"
    assert [u["id"] for u in Run.load(tmp_path / "r1").units] == ["u1", "u2"]


async def test_a_crash_mid_unit_loses_only_that_unit(tmp_path):
    run = _run(tmp_path)
    async def do(unit):
        if unit["id"] == "u1":
            raise RuntimeError("ComfyUI died")
        return {}
    try:
        await run_until(run, deadline=1e12, do_unit=do)
    except RuntimeError:
        pass
    assert [u["id"] for u in Run.load(tmp_path / "r1").units] == ["u1", "u2"]
