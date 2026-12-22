"""NUC juror: Qwen3-VL on the NUC answers the Model and Continuity briefs (a different model family from the lead artist).

    python -m tools.nuc_juror judge CARD model WHO:STATE --views DIR
    python -m tools.nuc_juror control model WHO:STATE      # negative controls, nothing saved
"""

import argparse
import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import review_panel

NUC = "http://192.168.10.21:11434"
ALLOWED = ("model", "continuity")
DESIGN_DATA = review_panel.ROOT / "design-data"
CONTROLS = Path.home() / ".cache/nightwire-qa/controls"


class JurorUnavailable(Exception):
    pass


def _encode(path: Path, side: int = 1024) -> str:
    """Shrink for the CPU-only NUC: a full 2688x4032 sheet got HTTP 400 / minutes of vision tokens."""
    import io
    from PIL import Image
    img = Image.open(path).convert("RGB")
    img.thumbnail((side, side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def ask(prompt: str, images: list[Path], host: str = NUC, model: str = "qwen3-vl:30b", timeout: float = 600) -> str:
    body = {"model": model, "format": "json", "think": False, "stream": False, "keep_alive": "2m",
            "options": {"num_ctx": 8192},
            "messages": [{"role": "user", "content": prompt,
                          "images": [_encode(p) for p in images]}]}
    req = urllib.request.Request(f"{host}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["message"]["content"]
    except (OSError, ValueError, KeyError) as e:  # URLError, HTTPError, timeouts are OSError
        raise JurorUnavailable(f"{type(e).__name__}: {e}") from e


def judge(reviewer: str, prompts: dict[str, str], images: dict[str, Path], **kw) -> dict:
    """Ask the NUC about ONE picture per call (a view took ~5 min on CPU), each with its own brief, and merge the answers.
    An empty or unparsable reply is asked once more. Raises JurorUnavailable, or ValueError naming the view whose reply
    was rejected, with the start of the raw reply."""
    if reviewer not in ALLOWED:
        raise ValueError(f"the NUC only judges {', '.join(ALLOWED)}, not {reviewer}")
    merged = {}
    for view, path in images.items():
        for last in (False, True):
            raw = ask(prompts[view], [path], **kw)
            try:
                merged.update(review_panel.parse_answer(raw, [view]))
                break
            except ValueError as e:
                if last:
                    raise ValueError(f"{view}: {e}; reply: {raw[:300]!r}") from e
    return merged


def view_briefs(reviewer: str, who: str, state: str, files: dict[str, Path], facts: dict[str, list[str]]) -> dict[str, str]:
    """One brief per picture, worded for an attached image, with only that picture's measurements."""
    return {s: review_panel.brief(reviewer, who, state, {s: p}, {s: facts[s]} if s in facts else {}, attached=True)
            for s, p in files.items()}


def judge_card(card: str, reviewer: str, prompts: dict[str, str], images: dict[str, Path], **kw) -> dict | None:
    """All-or-nothing: any view unavailable or rejected -> None and nothing stored."""
    try:
        answer = judge(reviewer, prompts, images, **kw)
    except JurorUnavailable as e:
        print(f"NUC unavailable: {e}")
        return None
    except ValueError as e:
        if reviewer not in ALLOWED:
            raise
        print(f"NUC answer rejected: {e}")
        return None
    review_panel.save(card, f"nuc-{reviewer}", answer)
    return answer


def controls(who: str, state: str) -> list[tuple[str, Path, bool, str]]:
    """(label, path, expected_ok, reviewer) - two pictures the juror must fail: another character's front, and this front with its hue turned 120 degrees."""
    from PIL import Image
    rel = Path("wardrobe") / state / "sheet" / "front.png"
    own = DESIGN_DATA / who / rel
    other = next((p for d in sorted(DESIGN_DATA.iterdir()) if d.name != who and (p := d / rel).exists()), None)
    if other is None:
        raise ValueError(f"no other character has a {state} sheet front ({rel}) to use as a control")
    CONTROLS.mkdir(parents=True, exist_ok=True)
    img = Image.open(own).convert("RGB")
    h, s, v = img.convert("HSV").split()
    h = h.point(lambda x: (x + 85) % 256)  # 120/360 of the 0-255 hue range
    shifted = CONTROLS / f"{who}-{state}-hue120.png"
    Image.merge("HSV", (h, s, v)).convert("RGB").save(shifted)
    return [(f"another character ({other.parents[3].name})", other, False, "model"),
            ("hue shifted 120 degrees", shifted, False, "continuity")]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("card")
    c = sub.add_parser("control")
    for p in (j, c):
        p.add_argument("reviewer", choices=ALLOWED)
        p.add_argument("target", help="WHO:OUTFIT")
    j.add_argument("--views", required=True, type=Path)
    a = ap.parse_args(argv)
    who, _, state = a.target.partition(":")
    if a.cmd == "judge":
        files = review_panel._view_files(a.views)
        prompts = view_briefs(a.reviewer, who, state, files, review_panel.card_facts(a.views, files))
        print(json.dumps(judge_card(a.card, a.reviewer, prompts, files), indent=1))
        return
    for label, path, expected, reviewer in controls(who, state):
        if reviewer != a.reviewer:
            continue
        prompt = review_panel.brief(a.reviewer, who, state, {"front": path}, {}, attached=True)
        try:
            ok = judge(a.reviewer, {"front": prompt}, {"front": path})["front"]["ok"]
        except (JurorUnavailable, ValueError) as e:
            print(f"{label}: no answer ({e})")
            continue
        print(f"{label}: {'PASS' if ok == expected else 'FAIL'} (model said ok={ok}, expected ok={expected})")


if __name__ == "__main__":
    main()
