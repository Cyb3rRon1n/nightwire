"""Hero still recipe, the two steps after the anime takes (owner 2026-11-30: "remove chances for errors").

    pick SHOT          score every LoRA take of the shot and name the best: right person first (CCIP rank 1), then the
                       fewest missing required tags, then the closest face. Copy the printed finish command.
    card SHOT TAKE     score the finished still and build its review card. Refused when the face ranks closer to
                       another character (the 2026-11-30 Ide and Rin cards slipped through by eye); --force REASON
                       overrides and writes the reason on the card. --features also asks tools.feature_check
                       (Ollama on the gpu-box) which identity marks show and puts the answers on the card.

Run from the repo root with .venv/bin/python tools/photo_first/hero_card.py ... Full recipe: .claude/skills/hero-still."""
import argparse, io, json, shutil, sys, tempfile
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))

V12 = Path(__file__).parent / "out" / "v12"
EXP = Path("design-data/review/experiments")
LIBS = [Path("design-data/lab-archive/2026-11-06/world-page"), Path("design-data/lab-archive/workdir/world-page")]


def shot(name: str) -> dict:
    import v6_posed_anime as v6
    import v11_hero  # noqa: F401  registers the hero shots
    return v6.SHOTS[name]


def gate(paths: list[Path], who: str, state: str) -> dict:
    """image_gate's report for these images, keyed by file name."""
    from tools import image_gate
    with tempfile.TemporaryDirectory() as out:
        image_gate.main([*map(str, paths), "--character", who, "--state", state, "--people", "1", "--out", out])
        return {Path(k).name: v for k, v in json.loads((Path(out) / "report.json").read_text()).items()}


def best(report: dict) -> str:
    """Right person first (CCIP rank 1), then fewest missing required tags, then the closest face."""
    def key(k):
        v = report[k]
        missing = next((f.removeprefix("missing: ").split(", ") for f in v["flags"] if f.startswith("missing: ")), [])
        return (v.get("rank", 99), len(missing), v.get("difference", 9))
    return min(report, key=key)


def pick(name: str) -> None:
    s = shot(name)
    takes = sorted((V12 / name).glob("anime-*-nw_*.png"))
    report = gate(takes, s["who"], s.get("state", "work"))
    for k, v in report.items():
        print(f"  {k}: rank {v.get('rank')} of {v.get('of')}, difference {v.get('difference', 9):.3f}, {v['flags'] or 'no flags'}")
    b = best(report)
    take = b.split("-nw_")[0].removeprefix("anime-")
    print(f"best: {b}\nfinish: .venv/bin/python tools/photo_first/gentle.py tools/photo_first/finish.py {V12 / name / b} "
          f"{s['who']} {s.get('state', 'work')} {V12 / name / f'finished-{take}.png'} --face --denoise 0.6 --tile 0.3 "
          f"--lora nw_{s['who']}.safetensors")


def _face(path: Path, size: int = 500):
    from PIL import Image
    from tools.scene_images import face_box
    b = path.read_bytes()
    box = face_box(b)
    im = Image.open(io.BytesIO(b)).convert("RGB")
    return (im.crop(box) if box else im).resize((size, size), Image.LANCZOS)


def features(still: Path, who: str, state: str, model: str = "qwen3-vl:4b") -> dict:
    """features.json for the review card: feature_check's yes / no / unclear per identity mark, keyed by file name."""
    from narrator.designs import load_design
    from tools import feature_check
    qs = feature_check.marks(load_design(Path("narrator/worlds/designs") / f"{who}.toml"), state)
    said = lambda a: next((w for w in ("yes", "no") if str(a.get("answer", "")).lower().startswith(w)), "unclear")  # noqa: E731
    return {still.name: {"checks": [{"mark": q, "answer": said(a)} for q, a in feature_check.ask(still, qs, model).items()]}}


def card(name: str, take: str, title: str, notes: str, own: str, other: str, other_label: str,
         finished: str | None, folder: str | None, force: str | None, rough: str | None = None,
         before: str | None = None, check_features: bool = False) -> None:
    from PIL import Image, ImageDraw
    s = shot(name)
    who, state = s["who"], s.get("state", "work")
    fin = V12 / name / (finished or f"finished-{take}.png")
    rough = V12 / name / rough if rough else next((V12 / name).glob(f"anime-{take}-nw_*.png"))
    r = gate([fin], who, state)[fin.name]
    print(f"{fin.name}: rank {r.get('rank')} of {r.get('of')}, flags {r['flags'] or 'none'}")
    if r.get("rank") != 1 and not force:
        sys.exit(f"refused: the face reads closer to {r.get('closest')} than to {who}. Redo the take, or --force REASON.")
    d = EXP / (folder or f"hero-{name}")
    if d.exists():
        sys.exit(f"{d} exists: never reuse a card folder, pass --folder NEW-NAME")
    d.mkdir(parents=True)
    shutil.copy(fin, d / "finished.png")
    shutil.copy(rough, d / "rough.png")
    portrait = Path("design-data") / who / "wardrobe" / state / "portrait.png"
    sheet = Image.new("RGB", (1500, 530), "black")
    dr = ImageDraw.Draw(sheet)
    for i, (label, p) in enumerate((("approved portrait", portrait), ("rough", rough), ("finished", fin))):
        sheet.paste(_face(p), (i * 500, 30))
        dr.text((i * 500 + 8, 8), label, fill="white")
    sheet.save(d / "closeup.jpg", quality=90)
    lib = lambda f: next(l / f for l in LIBS if (l / f).exists())  # noqa: E731
    shutil.copy(lib(own), d / "own.jpg")
    shutil.copy(lib(other), d / "other.jpg")
    first = who.split("-")[0].capitalize()
    context = notes + (f"\n\nShown despite the face check ({r.get('closest')} scored closer): {force}" if force else "")
    m = {"title": title, "context": context, "files": ["finished.png"],
         "compare": [{"label": "The rough (best LoRA anime take)", "file": "rough.png"},
                     {"label": "Face: approved portrait · rough · finished", "file": "closeup.jpg"},
                     {"label": f"Library: {first}'s own kept still", "file": "own.jpg"},
                     {"label": f"Library: {other_label}", "file": "other.jpg"}]}
    if before:
        shutil.copy(before, d / "before.png")
        m["compare"].insert(0, {"label": "Before (the last round)", "file": "before.png"})
    (d / "manifest.json").write_text(json.dumps(m, indent=1))
    (d / "step").write_text("finished")
    (d / "versus").write_text("own")
    (d / "pick").write_text("finished.png")
    (d / "likeness.json").write_text(json.dumps({"finished.png": {k: r[k] for k in ("rank", "of", "closest", "difference")}}, indent=1))
    if check_features:
        (d / "features.json").write_text(json.dumps(features(d / "finished.png", who, state), indent=1))
    print("built", d, "- now: .venv/bin/python -m tools.review build, then the printed rsync")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pick").add_argument("shot")
    c = sub.add_parser("card")
    c.add_argument("shot")
    c.add_argument("take", help="e.g. 22-7 (photo seed - anime seed)")
    for f in ("title", "notes", "own", "other", "other_label"):
        c.add_argument(f"--{f.replace('_', '-')}", required=True)
    c.add_argument("--finished", help="finished file name if not finished-TAKE.png (e.g. after a local fix)")
    c.add_argument("--folder", help="card folder name (default hero-SHOT); never reuse one")
    c.add_argument("--force", metavar="REASON")
    c.add_argument("--rough", help="anime take file name if not the first anime-TAKE-nw_* (e.g. a -house2 take)")
    c.add_argument("--before", help="an earlier finished still to show first, for a before and after")
    c.add_argument("--features", action="store_true", help="check the identity marks on the finished still (tools.feature_check)")
    a = p.parse_args()
    if a.cmd == "pick":
        pick(a.shot)
    else:
        card(a.shot, a.take, a.title, a.notes, a.own, a.other, a.other_label, a.finished, a.folder, a.force, a.rough, a.before, a.features)
