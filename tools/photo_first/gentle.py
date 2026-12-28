"""Run a phototest script with a gentler GPU: cool at 74C -> 62C, rest 45 s after every job, and hold while anyone plays Nightwire."""
import asyncio, json, runpy, sys, urllib.request
sys.path.insert(0, ".")
import narrator.comfyui_backend as cb
assert hasattr(cb, "GPU_COOL_C"), cb.__file__
cb.GPU_HOT_C, cb.GPU_COOL_C = 74, 62
LIVE = "http://192.168.10.41:8000/api/live"
def players():
    try:
        with urllib.request.urlopen(LIVE, timeout=5) as r:
            return int(json.load(r)["players"])
    except Exception:
        return 0  # game server off = nobody playing
_run = cb.ComfyUIBackend.run_workflow
async def run(self, *a, **k):
    out = await _run(self, *a, **k)
    await asyncio.sleep(45)
    while players() > 0:  # the game uses the same card for its storyteller, voices and scene pictures
        await asyncio.sleep(60)
    return out
cb.ComfyUIBackend.run_workflow = run
script = sys.argv.pop(1)
sys.argv[0] = script
runpy.run_path(script, run_name="__main__")
