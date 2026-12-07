"""Asks a small local vision model, yes or no, whether each identity mark of a character is visible in an image
(owner 2026-11-30: details must stay true to the character). CCIP scores the face as a whole; the WD14 tags miss
marks they have no tag for, such as "chrome on the right arm only", and coloured light hides colours from both.
CPU-friendly: Qwen3-VL 4B through Ollama (Apache-2.0; `ollama pull qwen3-vl:4b`).

    .venv/bin/python -m tools.feature_check IMAGE... --character SLUG [--state STATE] [--model qwen3-vl:4b]

A "no" is a prompt to look, not a verdict: small models are weak on left/right and tiny marks."""

import argparse
import base64
import io
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

from narrator.designs import load_design

# NUC Arc iGPU first (~75 s an image, keeps the 4070 free), then gpu-box's 4070 (seconds) if the NUC can't answer;
# NW_OLLAMA pins one host. This laptop's CPU takes 8+ min.
HOSTS = [os.environ["NW_OLLAMA"]] if os.environ.get("NW_OLLAMA") else ["http://192.168.10.21:11434", "http://192.168.10.41:11434"]
PROMPT = ("This is an anime-style picture of one character. The head is shown again, enlarged, in the second picture. "
          "Light can be coloured, so judge shapes and how dark or light a colour is, not the hue. For each numbered "
          "description answer \"yes\" if the picture matches it, \"no\" if it clearly does not, or \"unclear\" if it "
          "cannot be seen. Reply as JSON: {\"1\": {\"answer\": ..., \"why\": \"a few words\"}, ...}.\n\n")


def marks(d, state: str | None) -> list[str]:
    """The identity marks, plus the outfit of the shown wardrobe state."""
    out = list(d.identity)
    if state and state in d.wardrobe:
        out.append("wearing: " + d.wardrobe[state].tags)
    return out


def _jpeg(im, side: int) -> str:
    im = im.convert("RGB")
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=90)
    return base64.b64encode(b.getvalue()).decode()


def ask(path: Path, questions: list[str], model: str) -> dict[str, dict]:
    from imgutils.detect import detect_heads
    from PIL import Image
    im = Image.open(path).convert("RGB")
    heads = [h[0] for h in detect_heads(im)]
    images = [_jpeg(im, 1024)]
    if heads:
        x0, y0, x1, y1 = max(heads, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        pad = (x1 - x0) // 2
        images.append(_jpeg(im.crop((max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, im.width), min(y1 + pad, im.height))), 768))
    text = PROMPT + "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
    # no "temperature": 0: with it qwen3-vl loops until num_predict and leaves content empty (2026-12-06, both hosts)
    body = {"model": model, "stream": False, "think": False, "keep_alive": 0, "options": {"num_predict": 1500},
            "messages": [{"role": "user", "content": text, "images": images}]}
    for host in HOSTS:
        try:
            req = urllib.request.Request(host + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
            # no "format": "json": with it qwen3-vl puts the whole answer in the thinking field and leaves content empty
            content = json.loads(urllib.request.urlopen(req, timeout=300).read())["message"]["content"]
            reply = json.loads(re.search(r"\{.*\}", content.split("</think>")[-1], re.S)[0])
            break
        except (OSError, ValueError, TypeError, KeyError) as e:  # down, timed out, or no JSON in the reply
            print(f"feature_check: {host} gave no answer ({e!r:.120})", file=sys.stderr)
    else:
        raise RuntimeError(f"no vision host answered: {HOSTS}")
    return {q: reply.get(str(i), {"answer": "unclear", "why": "no answer"}) for i, q in enumerate(questions, 1)}


def failed(answers: dict[str, dict]) -> list[str]:
    return [q for q, a in answers.items() if str(a.get("answer", "")).lower().startswith("no")]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", nargs="+", type=Path)
    p.add_argument("--character", required=True)
    p.add_argument("--state")
    p.add_argument("--model", default="qwen3-vl:4b")
    p.add_argument("--designs-dir", type=Path, default=Path("narrator/worlds/designs"))
    a = p.parse_args(argv)
    qs = marks(load_design(a.designs_dir / f"{a.character}.toml"), a.state)
    for path in a.images:
        ans = ask(path, qs, a.model)
        print(json.dumps({"image": str(path), "missing": failed(ans), "answers": ans}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
