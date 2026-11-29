"""Run with the QA venv (~/.cache/nightwire-qa/bin/python): pose_check.py IMAGE '[x0,y0,x1,y1]' back|front
Prints a JSON list of problems: no person where the grey figure was, wrong size, or facing the wrong way."""
import json, sys
from imgutils.detect import detect_person
from imgutils.tagging import get_wd14_tags
from PIL import Image

im = Image.open(sys.argv[1]).convert("RGB")
W, H = im.size
x0, y0, x1, y1 = json.loads(sys.argv[2])
facing = sys.argv[3]
want = ((x0 + x1) / 2, (y0 + y1) / 2, y1 - y0)
bad = []
people = [b for b, _, s in detect_person(im) if s > 0.25]
best = None
for (a, b, c, d) in people:
    cx, cy, h = (a + c) / 2 / W, (b + d) / 2 / H, (d - b) / H
    dist = max(abs(cx - want[0]), abs(cy - want[1]))
    if best is None or dist < best[0]:
        best = (dist, h, (a, b, c, d))
if best is None or best[0] > 0.12:
    bad.append("no person where the grey figure was")
else:
    if not 0.6 < best[1] / want[2] < 2.0:  # skeleton box runs eyes to ankles, so a real person reads taller
        bad.append(f"size changed (x{best[1] / want[2]:.2f})")
    a, b, c, d = best[2]
    pad = (c - a) * 0.25
    tags = get_wd14_tags(im.crop((max(0, a - pad), max(0, b - pad), min(W, c + pad), min(H, d + pad))),
                         model_name="EVA02_Large", general_threshold=0.0, character_threshold=1.0,
                         no_underline=True, drop_overlap=False)[1]
    back, look = tags.get("from behind", 0), tags.get("looking at viewer", 0)
    if facing == "back" and (back < 0.35 or look > 0.3):
        bad.append(f"not from behind (from behind {back:.2f}, looking at viewer {look:.2f})")
if best:  # boxes centred inside the matched one are the same person (with or without her stool)
    a, b, c, d = best[2]
    others = [p for p in people if not (a <= (p[0] + p[2]) / 2 <= c and b <= (p[1] + p[3]) / 2 <= d)]
    if others:
        bad.append(f"{len(others)} more people")
print(json.dumps(bad))
