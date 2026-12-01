"""Train runs on gpu-box; reviews are built and verdicts learned here. This moves what each side owns:

    python -m tools.train.sync push   # reference turnarounds + regressions/suppress lists -> gpu-box
    python -m tools.train.sync pull   # gpu-box runs, history, coverage -> design-data/train/

push runs after `python -m tools.train.learn`; pull runs inside `python -m tools.review build`. Both best effort.
"""
import subprocess
import sys
from pathlib import Path

HOST = "192.168.10.41"
REMOTE = "nightwire-train-data/design-data"  # under the gpu-box user's home; mounted at /data/design-data
SSH = "ssh -o ConnectTimeout=5 -o BatchMode=yes"  # never hang a review build on an unreachable box
OURS = ("learned.json", "regressions.json", "suppress.json", "needs-code.jsonl")  # written here, never pulled over


def push_args(design_dir: Path) -> list[list[str]]:
    sheets = ["rsync", "-a", "-e", SSH, "--prune-empty-dirs", "--include=*/", "--include=*/wardrobe/*/turnaround.png", "--exclude=*",
              f"{design_dir}/", f"{HOST}:{REMOTE}/"]
    lists = [str(design_dir / "train" / f) for f in ("regressions.json", "suppress.json") if (design_dir / "train" / f).exists()]
    return [sheets] + ([["rsync", "-a", "-e", SSH, *lists, f"{HOST}:{REMOTE}/train/"]] if lists else [])


def pull_args(design_dir: Path) -> list[str]:
    return ["rsync", "-a", "-e", SSH, *(f"--exclude={f}" for f in OURS), f"{HOST}:{REMOTE}/train/", f"{design_dir}/train/"]


def _run(args: list[str]) -> bool:
    try:
        subprocess.run(args, check=True, timeout=300, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError) as e:
        print(f"train sync: {' '.join(args[:2])} failed ({e})", file=sys.stderr)
        return False


def push(design_dir: Path = Path("design-data")) -> bool:
    subprocess.run([*SSH.split(), HOST, f"mkdir -p {REMOTE}/train"], capture_output=True, timeout=30)
    return all(_run(a) for a in push_args(design_dir))


def pull(design_dir: Path = Path("design-data")) -> bool:
    (design_dir / "train").mkdir(parents=True, exist_ok=True)
    return _run(pull_args(design_dir))


if __name__ == "__main__":
    ok = {"push": push, "pull": pull}[sys.argv[1]]()
    raise SystemExit(0 if ok else 1)
