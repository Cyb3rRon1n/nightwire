"""Run a phototest script with a gentler GPU: cool at 74C -> 62C, rest 45 s after every job, and hold while anyone plays Nightwire."""
import asyncio, runpy, sys, time
from pathlib import Path
sys.path.insert(0, ".")
WAIT_LOG = Path.home() / ".cache/nightwire-qa/player-waits.tsv"  # start time <tab> seconds held
import narrator.comfyui_backend as cb
assert hasattr(cb, "GPU_COOL_C"), cb.__file__
cb.GPU_HOT_C, cb.GPU_COOL_C = 74, 62
from tools.photo_first.live import players
_run = cb.ComfyUIBackend.run_workflow
async def run(self, *a, **k):
    out = await _run(self, *a, **k)
    await asyncio.sleep(45)
    start = time.time()
    while players() > 0:  # the game uses the same card for its storyteller, voices and scene pictures
        await asyncio.sleep(60)
    if (held := time.time() - start) > 1:  # proof for the hardware question: how long the studio waits on players
        WAIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with WAIT_LOG.open("a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start))}\t{held:.0f}\n")
    return out
cb.ComfyUIBackend.run_workflow = run
script = sys.argv.pop(1)
sys.argv[0] = script
runpy.run_path(script, run_name="__main__")
