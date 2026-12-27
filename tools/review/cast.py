"""The Cast page, fresh start (owner 2026-12-22: "remove all the old stuff and just start fresh"): one tile per
character that has a main reference picture, with how far its fresh set has got. No old portraits, sheets, stills or
bios. Static HTML at _site/cast/index.html (/review/cast/#<slug> goes to one tile), and the same facts in
_site/studio.json for the Studio home page."""

import datetime as dt
import json
import re
from html import escape
from pathlib import Path

from tools.review import where
from tools.review.registry import web_copy
from tools.review_panel import HOLDING, entry

FRESH_START = "2026-12-22"
STEPS = ["Main picture", "Detail list", "Sheet with reviewers", "Passed the gate", "Card for you"]

CSS = """:root{color-scheme:dark;--bg:#0a0b11;--card:#14161f;--fg:#e9e8f0;--dim:#a3a7b6;--faint:#6b7080;--line:#262a36;--accent:#ff3d8b;--label:#5fd3ff;
  --display:"Rajdhani","Arial Narrow",system-ui,sans-serif}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 Inter,system-ui,sans-serif}
main{max-width:1600px;margin:0 auto;padding:64px 16px 24px}
a{color:var(--label)}
header{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;align-items:baseline}
h1{margin:.1em 0;font:700 1.8rem/1 var(--display);letter-spacing:.2em;text-transform:uppercase}
h2{margin:0 0 .3em;font:700 1.15rem var(--display);color:var(--label);text-transform:uppercase;letter-spacing:.1em}
p,li{color:var(--dim);font-size:.88em;margin:.4em 0} ul{margin:.3em 0;padding-left:1.1em}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:10px;margin-top:.8rem}
article{scroll-margin-top:64px;display:grid;grid-template-columns:105px 1fr;gap:12px;align-content:start;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;overflow-wrap:anywhere}
article:target{border-color:var(--accent)}
article img{width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:6px;background:#000;display:block}
ol{list-style:none;margin:0;padding:0;font-size:.85em}
ol li{margin:.15em 0;font-size:1em;color:var(--faint)} ol li::before{content:"○ "}
ol li.done{color:var(--fg)} ol li.done::before{content:"✓ ";color:var(--label)}
ol li.now{color:var(--accent);font-weight:600} ol li.now::before{content:"● "}
.more{grid-column:1/-1} .note{color:var(--accent)} .where{color:var(--label)}"""


def cards_for(slug: str, slugs, cards) -> list[str]:
    """The panel cards of one character. A card is `<name>-...` where <name> is the whole slug, or one word of it that
    no other character's slug has ("tadamori-sheet-4", not "hoshikawa-..."). `cal-*` cards are reviewer calibration
    runs, not a character's set. The gate office names its cards `<slug>:<outfit>`."""
    own = {w for w in slug.split("-") if sum(w in s.split("-") for s in slugs) == 1}
    return [c for c in cards if not c.startswith("cal-") and (c.startswith((slug + "-", slug + ":")) or c.split("-")[0] in own)]


def panel_summary(design_dir: Path, cards: list[str]) -> dict | None:
    """The latest of these cards reviewed since the fresh start: views passed and held, and the top 3 holding reasons
    (identity first, then how often said). The second opinion (nuc-*) does not hold a view, as in card_notes."""
    seen = []
    for card in cards:
        data = json.loads((design_dir / "review" / "panel" / f"{card}.json").read_text())
        entries = [entry(e) for who, e in data.items() if not who.startswith("nuc-")]
        at = max((t for t, _ in entries), default="")
        if at >= FRESH_START:
            seen.append((at, card, [a for _, a in entries]))
    if not seen:
        return None
    _, card, answers = max(seen)
    views, held, reasons = set(), set(), {}
    for answer in answers:
        for view, a in answer.items():
            views.add(view)
            for i in a["issues"]:
                if i["severity"] not in HOLDING:
                    continue
                held.add(view)
                item = re.match(r"\[([^\]]+)\]\s*(.*)", i["what"])  # part checkers lead with the detail's id: one reason per detail
                key = item[1] if item else i["what"].lower()
                r = reasons.setdefault(key, [False, 0, f"{item[1]}: {item[2]}" if item else i["what"]])
                r[0] |= i["severity"] == "identity"
                r[1] += 1
    top = sorted(reasons.values(), key=lambda r: (not r[0], -r[1]))[:3]
    return {"card": card, "passed": len(views - held), "held": len(held),
            "reasons": [t if len(t) <= 120 else t[:119].rstrip() + "…" for _, _, t in top]}


def _character(slug: str, name: str, slugs, cards, carded: set, ctx) -> dict:
    folder = ctx["design_dir"] / slug
    panel = panel_summary(ctx["design_dir"], cards_for(slug, slugs, cards))
    answered = any(i.startswith(f"character--{slug}--") and (r.get("at") or "") >= FRESH_START
                   for i, r in (ctx.get("images") or {}).items())
    raw = [True, any(folder.glob("inventory/*.json")), panel is not None, (folder / "fresh.json").exists(),
           slug in carded or answered]
    done = [all(raw[:n + 1]) for n in range(len(raw))]  # a step counts only when every step before it is done (a sheet made before its list is not step 3)
    note = folder / "fresh-note.txt"
    thumb = web_copy(folder / "main-reference.png", ctx["site"], f"cast/{slug}/main-thumb.jpg", 600)
    return {"slug": slug, "name": name, "where": where.read(folder), "image": thumb.removeprefix("/review/"), "done": done,
            "step": max(n for n, d in enumerate(done) if d),
            "note": next(iter(note.read_text().strip().splitlines()), "") if note.exists() else "", "panel": panel}


def _tile(c: dict) -> str:
    steps = "".join(f'<li class="{"done" if d else "now" if n == c["step"] + 1 else "todo"}">{label}</li>'
                    for n, (label, d) in enumerate(zip(STEPS, c["done"])))
    more = f'<p class="note">{escape(c["note"])}</p>' if c["note"] else ""
    if p := c["panel"]:
        more += (f'<p>Latest reviewed sheet ({escape(p["card"])}): {p["passed"]} view{"s" if p["passed"] != 1 else ""} passed · {p["held"]} held</p>'
                 + (f'<ul>{"".join(f"<li>{escape(r)}</li>" for r in p["reasons"])}</ul>' if p["reasons"] else ""))
    src = f'/review/{c["image"]}'
    now = ""
    if w := c["where"]:
        now = f'<p class="where">Now: {escape(w["dept"])} — {escape(", ".join(x for x in (w["who"], w["what"]) if x))}</p>'
    return (f'<article id="{c["slug"]}"><a href="{src}"><img src="{src}" loading="lazy" alt="{escape(c["name"])}"></a>'
            f'<div><h2>{escape(c["name"])}</h2>{now}<ol>{steps}</ol></div>' + (f'<div class="more">{more}</div>' if more else "") + "</article>")


def build_cast(ctx) -> Path:
    dd, site = ctx["design_dir"], ctx["site"]
    designs = {s: d for s, d in sorted(ctx["designs"].items()) if d.kind == "character"}
    cards = [f.stem for f in sorted((dd / "review" / "panel").glob("*.json"))]
    items = site / "items.json"  # written earlier in the same build
    rows = json.loads(items.read_text())["items"] if items.exists() else []
    carded = {r["project"] for r in rows if r["kind"] == "character"}  # only made once fresh.json exists
    cast = [_character(s, d.name, designs, cards, carded, ctx) for s, d in designs.items()
            if (dd / s / "main-reference.png").exists()]
    page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Cast — fresh start</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Inter:wght@400;500;600&display=swap">'
            f'<style>{CSS}</style></head><body><main><header><h1>Cast — fresh start</h1><a href="/">← Nightwire Studio</a><a href="/review/">Dailies</a></header>'
            "<p>Every character starts again from one main picture. Each one shows how far it has got. Tap a picture to see it larger.</p>"
            f'<div class="grid">{"".join(map(_tile, cast))}</div></main>'
            '<script type="module">import("/studio-ui/topbar.js").then(m => m.mountTopBar("cast", {fixed: true})).catch(() => {});</script>'
            "</body></html>")
    out = site / "cast" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    keys = ("slug", "name", "image", "step", "note", "panel", "where")
    (site / "studio.json").write_text(json.dumps({"updated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                                                  "characters": [{**{k: c[k] for k in keys}, "steps": STEPS} for c in cast]}, indent=1))
    return out
