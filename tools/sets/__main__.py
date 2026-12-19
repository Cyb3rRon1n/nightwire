"""3D location sets: one place built once in Blender, painted by StableGen with our anime model, then rendered from
angles nobody painted, so the place stays the same place (cards test--stablegen-alley-3d*, owner kept 2026-12-19).

    python -m tools.sets OUTDIR [--seed 7] [--skip-paint]

Steps: build the set (tools/sets/blender_alley.py) -> paint it from every set camera (blender_paint.py, windowed
Blender under xvfb-run, about 3-5 min on the gpu-box 4070) -> render the check angles with Cycles + OSL on the CPU
(blender_render.py) -> night sky + light anime pass (anime.py) -> OUTDIR/<view>.png.
Check the GPU is idle first (GPU-gentle rules). Needs: local Blender 4.5 (NIGHTWIRE_LOCAL_BLENDER), xvfb-run, and the
StableGen 0.5.0 extension in Blender (github.com/sakalond/StableGen releases, "Install from Disk"); the gpu-box
already has the nodes and models it uses. --skip-paint re-renders OUTDIR/painted.blend.
"""
import argparse
import asyncio
import io
import os
import subprocess
from pathlib import Path

from PIL import Image

from tools.sets import anime

HERE = Path(__file__).parent
BLENDER = Path(os.environ.get("NIGHTWIRE_LOCAL_BLENDER", Path.home() / "opt" / "blender" / "blender"))
STABLEGEN = Path.home() / ".config" / "blender" / "4.5" / "extensions" / "user_default" / "stablegen"


def blender(*args: str, expect: Path, window: bool = False) -> None:
    """Run Blender; the step worked when `expect` exists afterwards (Blender exits 0 even when a script fails)."""
    cmd = [str(BLENDER), "-b", *args]
    if window:
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24", str(BLENDER), "--online-mode", *args]
    log = subprocess.run(cmd, capture_output=True, text=True).stdout
    if not expect.exists():
        raise SystemExit(f"{expect.name} was not made:\n" + "\n".join(log.splitlines()[-15:]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--skip-paint", action="store_true")
    ap.add_argument("--comfyui-url", default="http://192.168.10.41:8188")
    a = ap.parse_args(argv)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not STABLEGEN.exists():
        raise SystemExit(f"StableGen is not installed in Blender ({STABLEGEN}); see this module's notes")
    set_blend = out / "set.blend"
    if not a.skip_paint:
        blender("--factory-startup", "--python", str(HERE / "blender_alley.py"), "--", str(set_blend), expect=set_blend)
        (out / "painted.blend").unlink(missing_ok=True)
        blender(str(set_blend), "--python", str(HERE / "blender_paint.py"), "--", str(out), str(a.seed),
                expect=out / "painted.blend", window=True)
    renders = out / "renders"
    blender(str(out / "painted.blend"), "--python", str(HERE / "blender_render.py"), "--", str(renders),
            str(out / "set.views.json"), expect=renders / "View_3_high.png")
    views = {p.stem: Image.open(p) for p in sorted(renders.glob("View_*.png"))}
    for name, png in asyncio.run(anime.finish(views, a.seed, a.comfyui_url)).items():
        Image.open(io.BytesIO(png)).save(out / f"{name}.png")
        print(out / f"{name}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
