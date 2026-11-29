"""Test v6: v5's photos (pose already right) + an anime step that keeps the pose. The owner rejected v5's desk and bar
shots (2026-11-28) because the anime repaint, guided by depth only, turned Saeko around and melted Rin's chair. Here the
photo's DWPose skeleton also guides the repaint (NoobAI openpose ControlNet), and every result is checked against the
photo's skeleton: facing direction, torso position and size must match, or the picture is marked FAIL.
Run from the repo root: .venv/bin/python tools/photo_first/v6_posed_anime.py SHOT PHOTO_SEED [SEED ...]"""
import asyncio, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v1_whole_plate as v1
from v5_guided import SHOTS, OUT as V5, URL

OUT = Path(__file__).parent / "out" / "v6"
POSE_CN = (0.8, 0.8)  # (strength, end)
QA_PY = str(Path.home() / ".cache/nightwire-qa/bin/python")


def anime_wf(s, photo, depth, pose, seed, back=False):
    wf = v1.anime_wf(s, photo, depth, seed, v1.ANIME_DENOISE)
    # the grey figure's own skeleton: drawn from the 3D pose, so left/right and facing are right (a detector run on a
    # back view puts a face on the back of the head)
    wf["50"] = {"class_type": "LoadImage", "inputs": {"image": pose}}
    if back:  # anime models pull hard toward a face: drop eye words, ask for the back, forbid the face
        t = wf["6"]["inputs"]["text"]
        wf["6"]["inputs"]["text"] = ", ".join(w for w in t.split(", ") if "eyes" not in w) + ", from behind, facing away, back focus"
        wf["7"]["inputs"]["text"] += ", looking at viewer, facing viewer, face, eyes"
    wf["51"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "noob_openpose_pre.safetensors"}}
    wf["52"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["42", 0], "negative": ["42", 1], "control_net": ["51", 0],
                "image": ["50", 0], "strength": POSE_CN[0], "start_percent": 0.0, "end_percent": POSE_CN[1]}}
    wf["3"]["inputs"].update(positive=["52", 0], negative=["52", 1])
    return wf


def check(name, image):
    """Tagger + person detector (CPU, the QA venv): is she where the grey figure was, about its size, and facing the
    same way? Returns a list of problems."""
    pts = json.loads((V5 / name / "board.pose.json").read_text())[name]
    xs, ys = [p[0] for p in pts["points"].values()], [p[1] for p in pts["points"].values()]
    box = [min(xs), min(ys), max(xs), min(1.0, max(ys))]
    out = subprocess.run([QA_PY, str(Path(__file__).parent / "pose_check.py"), str(image), json.dumps(box),
                          "back" if pts.get("back") else "front"], capture_output=True, text=True, cwd=".")
    if out.returncode:
        raise RuntimeError(out.stderr[-800:])
    return json.loads(out.stdout)


async def main(name, photo_seed, seeds):
    from narrator.comfyui_backend import ComfyUIBackend
    s, d = SHOTS[name], OUT / name
    d.mkdir(parents=True, exist_ok=True)
    photo, depth = V5 / name / f"photo-{photo_seed}.png", V5 / name / f"photo-{photo_seed}.depth.png"
    if not depth.exists():
        from tools.shorts.plate_camera import depth_map
        depth_map(photo).save(depth)
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=900.0)
    print(name, "photo", photo_seed, check(name, photo) or "PASS", flush=True)
    back = json.loads((V5 / name / "board.pose.json").read_text())[name].get("back", False)
    pose = await be.upload_image(f"v6-{name}-pose.png", (V5 / name / "board.pose.png").read_bytes())
    pn = await be.upload_image(f"v6-{name}-photo-{photo_seed}.png", photo.read_bytes())
    dn = await be.upload_image(f"v6-{name}-pdepth-{photo_seed}.png", depth.read_bytes())
    report = {}
    for seed in seeds:
        out = d / f"anime-{photo_seed}-{seed}.png"
        out.write_bytes(await be.run_workflow(anime_wf(s, pn, dn, pose, seed, back)))
        bad = check(name, out)
        report[out.name] = bad
        print(name, seed, "PASS" if not bad else "FAIL: " + "; ".join(bad), flush=True)
    (d / f"check-{photo_seed}.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    try:
        asyncio.run(main(sys.argv[1], int(sys.argv[2]), [int(x) for x in sys.argv[3:]] or [5, 6, 7, 8]))
    finally:
        v1.comfy_free()
