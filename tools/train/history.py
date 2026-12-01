"""Pass rate per run, keyed by what was tested with (code version and models), so a change in a model or the suite
shows up as a step in the chart rather than as fake progress."""
import json
import subprocess
import time
from pathlib import Path


def summarise(run_dir: Path) -> dict:
    rows = [json.loads(x) for x in (run_dir / "log.jsonl").read_text().splitlines()] if (run_dir / "log.jsonl").exists() else []
    tested = [r for r in rows if "flags" in r]
    clean = [r for r in tested if not r["flags"]]
    return {"units": len(tested), "clean": len(clean), "pass_rate": round(len(clean) / len(tested), 3) if tested else None,
            "findings": sum(bool(r.get("finding")) for r in rows),
            "regressions_failed": sum(bool(r.get("finding")) and str(r.get("id", "")).startswith("regression-") for r in rows)}


def suite_version() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip()
    except OSError:
        return "unknown"


def record(root: Path, run_dir: Path, mode: str, models: list[str], state: str) -> dict:
    entry = {"run": run_dir.name, "mode": mode, "ended": state, "at": time.time(), "suite": suite_version(),
             "models": sorted(models), **summarise(run_dir)}
    with (root / "runs.jsonl").open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry
