"""Picture practice: render a test shot in the house style, check it, and when the outfit check flags it, try the
obvious fix (the flagged garment as a negative word) on the same seed. The before/after is a finding for the owner;
nothing is written to a design until the owner keeps the card. Checks rank; only extra hands fail a shot outright
(the 2026-12-01 calibration on 336 verdicts)."""
import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

# The CPU checkers' Python: the QA venv on a workstation, the container's own python on gpu-box (TRAIN_QA_PYTHON).
QA_PYTHON = Path(os.environ.get("TRAIN_QA_PYTHON") or Path.home() / ".cache" / "nightwire-qa" / "bin" / "python")


def propose(flags: list[str]) -> list[str]:
    """Outfit flags -> negative words: a wrong-colour garment is negated; one already in the negative gets weight."""
    out = []
    for f in flags:
        if m := re.match(r"(.+?) \(\d\.\d\d\), sheet has ", f):
            word = m.group(1)
        elif m := re.match(r"(.+?) \(\d\.\d\d\) is in the negative", f):
            word = f"({m.group(1)}:1.3)"
        else:
            continue
        if word not in out:
            out.append(word)
    return out


async def practice_unit(unit: dict, *, render, check, prompts, out: Path, seed: int) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    stem = unit["id"].replace("/", "--")
    pos, neg = prompts(unit)
    before = out / f"{stem}-before.png"
    before.write_bytes(await render(pos, neg, seed))
    first = await check(before, unit["character"], unit["state"])
    if first["hands_fail"]:
        return {"flags": first["flags"], "finding": {"kind": "hands", "unit": unit, "flags": first["flags"],
                                                     "before": before.name}}
    if unit.get("regression") and first["flags"]:  # a kept fix that stopped working
        return {"flags": first["flags"], "finding": {"kind": "outfit", "unit": unit, "flags": ["regression: " + f for f in first["flags"]],
                                                     "proposal": propose(first["flags"]), "after_flags": first["flags"],
                                                     "fixed": False, "before": before.name, "after": before.name}}
    if unit.get("heldout") or not (words := propose(first["flags"])):  # held-out shots are measured, never tuned
        return {"flags": first["flags"], "finding": None}
    after = out / f"{stem}-after.png"
    after.write_bytes(await render(pos, ", ".join([neg, *words]), seed))
    second = await check(after, unit["character"], unit["state"])
    return {"flags": first["flags"], "finding": {
        "kind": "outfit", "unit": unit, "flags": first["flags"], "proposal": words, "after_flags": second["flags"],
        "fixed": not second["flags"], "before": before.name, "after": after.name}}


async def qa_check(path: Path, character: str, state: str) -> dict:
    """The CPU checks in the QA venv (imgutils lives there, not in the server image): image_gate's hand count and
    tools.outfit_check. Run in a thread, so Stop and Status still answer while the checkers load their models."""
    return await asyncio.to_thread(_qa_check, path, character, state)


def _qa_check(path: Path, character: str, state: str) -> dict:
    flags, hands_fail = [], False
    design_dir = os.environ.get("NIGHTWIRE_DESIGN_DIR", "design-data")
    r = subprocess.run([str(QA_PYTHON), "-m", "tools.outfit_check", str(path), "--character", character, "--state", state,
                        "--design-dir", design_dir, "--json"], capture_output=True, text=True, timeout=600)
    for line in r.stdout.splitlines():
        if line.startswith("{"):
            flags += json.loads(line)["flags"]
    gate_out = path.parent / f"{path.stem}-gate"
    subprocess.run([str(QA_PYTHON), "-m", "tools.image_gate", str(path), "--out", str(gate_out)],
                   capture_output=True, text=True, timeout=600)
    report = gate_out / "report.json"
    if report.exists():
        for f in json.loads(report.read_text()).get(str(path), {}).get("flags", []):
            if f.startswith("hands:"):
                hands_fail = True
                flags.append(f)
    return {"hands_fail": hands_fail, "flags": flags}


def shot_prompts(designs_dir: Path):
    """unit -> (positive, negative): the same prompts the sheets use for that head angle or body view."""
    from narrator.design_sheets import body_view_prompts, head_angle_prompts
    from narrator.designs import load_design

    def prompts(unit: dict) -> tuple[str, str]:
        d = load_design(designs_dir / f"{unit['character']}.toml")
        source = head_angle_prompts if unit["kind"] == "headangle" else body_view_prompts
        _, pos, neg = next(p for p in source(d, unit["state"]) if p[0] == unit["label"])
        return pos, neg
    return prompts


def make_render(backend, style_ref: str, *, weight: float = 0.4):
    """(pos, neg, seed) -> png in the house drawing style; `style_ref` is the uploaded house-style image name."""
    from narrator.design_sheets import EXPRESSION_SIZE, candidate_workflow, kept_style_workflow

    async def render(pos: str, neg: str, seed: int) -> bytes:
        wf = candidate_workflow(pos, neg, seed)
        size = EXPRESSION_SIZE if "portrait, head and shoulders" in pos else (832, 1216)
        wf["5"]["inputs"].update(width=size[0], height=size[1])
        return await backend.run_workflow(kept_style_workflow(wf, style_ref, weight))
    return render
