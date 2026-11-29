"""v10: the earlier kept stills (Rin desk, Saeko bar from v7's measured sizes; Saeko home from v5) re-shot with the
Z-Image photo step (owner 2026-11-29: "redo the other images with z-image as well"). Same plates, rulers, guides and
anime step; output in out/v10, one Dailies card per shot beside the RealVisXL version.
Run from the repo root: .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v10_redo_zimage.py [SHOT ...]"""
import asyncio, json, sys, traceback
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v7_measured  # noqa: F401  registers the measured rulers for rin-desk and saeko-bar
import v5_guided as v5
import v6_posed_anime as v6
import v1_whole_plate as v1

v5.OUT = v6.V5 = v6.OUT = OUT = Path(__file__).parent / "out" / "v10"
SHOTS = ["rin-desk", "saeko-bar", "saeko-home"]


def run(name):
    v5.guides(name)
    asyncio.run(v5.photos(name, [11, 22, 33]))
    scores = {seed: v6.check(name, OUT / name / f"photo-{seed}.png") for seed in (11, 22, 33)}
    for k, bad in scores.items():
        print(name, "photo", k, "PASS" if not bad else "FAIL: " + "; ".join(bad), flush=True)
    best = min(scores, key=lambda k: len(scores[k]))
    asyncio.run(v6.main(name, best, [5, 6, 7, 8]))
    return {"photo_checks": scores, "photo": best}


if __name__ == "__main__":
    log = OUT / "batch.json"
    OUT.mkdir(parents=True, exist_ok=True)
    done = json.loads(log.read_text()) if log.exists() else {}
    try:
        for n in (sys.argv[1:] or SHOTS):
            if n in done and "error" not in done[n]:
                continue
            try:
                done[n] = run(n)
            except Exception as e:
                traceback.print_exc()
                done[n] = {"error": repr(e)[:400]}
            log.write_text(json.dumps(done, indent=1))
    finally:
        v1.comfy_free()
