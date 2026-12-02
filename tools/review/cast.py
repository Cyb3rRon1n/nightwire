"""The Cast page (owner 2026-12-01, replaces the stale "Cast and places" page): every approved character as they stand
now, one section each: portrait per wardrobe state (signature first), each state's sheets, the kept library stills,
bio, canon, identity and outfits. Drafts are listed at the end as proposals. Static HTML at _site/cast/index.html."""

from html import escape
from pathlib import Path

from tools.review.producers import STATE_SHEETS, states
from tools.review.registry import web_copy

CSS = """:root{color-scheme:dark;--bg:#0a0b11;--card:#14161f;--fg:#e9e8f0;--dim:#a3a7b6;--faint:#6b7080;--line:#262a36;--accent:#ff3d8b;--label:#5fd3ff;
  --display:"Rajdhani","Arial Narrow",system-ui,sans-serif}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 Inter,system-ui,sans-serif}
main{max-width:1600px;margin:0 auto;padding:12px 16px 24px}
a{color:var(--label)}
header{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;align-items:baseline}
h1{margin:.1em 0;font:700 1.8rem/1 var(--display);letter-spacing:.2em;text-transform:uppercase}
h2{scroll-margin-top:8px;margin:1.6em 0 .3em;font:700 1.3rem var(--display);color:var(--label);text-transform:uppercase;letter-spacing:.12em}
h3{margin:1em 0 .3em;font:700 1rem var(--display);text-transform:uppercase;letter-spacing:.1em}
p,li{color:var(--dim);font-size:.92em} ul{margin:.3em 0;padding-left:1.2em}
.index{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:8px;margin-top:.8rem}
.index a{display:block;text-decoration:none;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden;font-size:.85em}
.index a:hover{border-color:var(--accent)} .index img{width:100%;aspect-ratio:3/4;object-fit:cover;display:block;background:#000}
.index span{display:block;padding:4px 6px}
section,details.who{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:4px 14px 12px;margin-top:1rem}
/* one fold per character (owner 2026-12-02: the page was 40,000 px); the index or the name opens it */
details.who{padding:0 14px;scroll-margin-top:8px} details.who[open]{padding-bottom:12px}
details.who>summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;gap:.2rem 1rem;align-items:baseline;padding:10px 0}
details.who>summary::-webkit-details-marker{display:none}
details.who>summary h2{margin:0} details.who>summary h2::before{content:"▸ ";color:var(--faint)} details.who[open]>summary h2::before{content:"▾ "}
details.who>summary .sum{color:var(--faint);font-size:.85em} details.who>summary:focus-visible{outline:2px solid var(--label);outline-offset:2px}
.tools{display:flex;gap:8px;margin-top:.8rem} .tools button{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 10px;cursor:pointer;font:inherit;font-size:.85em}
.tools button:hover{border-color:var(--accent)}
.row{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px}
.row a{flex:none;width:140px;text-decoration:none;color:var(--dim);font-size:.75em}
.row a.big{width:220px} .row img{width:100%;height:150px;object-fit:cover;display:block;border-radius:4px;background:#000}
.row a.big img{height:290px} .row a:hover img{outline:2px solid var(--accent)}
.state{color:var(--faint)}"""


# The index and #slug links open that character's fold; pictures inside a closed fold aren't loaded until it opens.
JS = """const show = id => { const d = document.getElementById(id); if (d && d.tagName === "DETAILS") { d.open = true; d.scrollIntoView(); } };
document.querySelectorAll(".index a").forEach(a => a.addEventListener("click", e => { e.preventDefault(); history.replaceState(null, "", a.hash); show(a.hash.slice(1)); }));
document.querySelectorAll("[data-open]").forEach(b => b.addEventListener("click", () => document.querySelectorAll("details.who").forEach(d => d.open = !!b.dataset.open)));
if (location.hash) show(decodeURIComponent(location.hash.slice(1)));"""


def _thumb(src: Path, site: Path, rel: str, label: str, big=False) -> str:
    full = web_copy(src, site, f"{rel}.jpg")
    small = web_copy(src, site, f"{rel}-t.jpg", 600)
    return (f'<a{" class=big" if big else ""} href="{full}"><img src="{small}" loading="lazy" alt="{escape(label)}">'
            f"{escape(label)}</a>")


def _items(title: str, rows) -> str:
    rows = list(rows)
    return f"<h3>{title}</h3><ul>{''.join(f'<li>{escape(r)}</li>' for r in rows)}</ul>" if rows else ""


def _portrait(folder: Path, d) -> Path | None:
    """The first state's portrait (signature first), else the original top-level one."""
    for s in states(d):
        if (folder / "wardrobe" / s / "portrait.png").exists():
            return folder / "wardrobe" / s / "portrait.png"
    return folder / "portrait.png" if (folder / "portrait.png").exists() else None


def _section(slug: str, d, ctx) -> str:
    folder, site = ctx["design_dir"] / slug, ctx["site"]
    kept = ctx.get("kept", {}).get(slug, [])
    summary = f"{len(states(d))} outfit{'s' if len(states(d)) != 1 else ''}" + (f" · {len(kept)} kept still{'s' if len(kept) != 1 else ''}" if kept else "")
    parts = [f'<details class="who" id="{slug}"><summary><h2>{escape(d.name)}</h2><span class="sum">{summary}</span></summary>']
    if getattr(d, "bio", ""):
        parts.append(f"<p>{escape(d.bio)}</p>")
    for s in states(d):
        f, w = folder / "wardrobe" / s, d.wardrobe[s]
        parts.append(f"<h3>{escape(s.capitalize())}</h3><p>{escape(w.text)}</p>")
        thumbs = [_thumb(f / f"{n}.png", site, f"cast/{slug}/{s}/{n}", label, big=n == "portrait")
                  for n, label in STATE_SHEETS if (f / f"{n}.png").exists()]
        parts.append(f'<div class="row">{"".join(thumbs)}</div>' if thumbs else '<p class="state">No sheets yet.</p>')
    if not states(d) and (p := _portrait(folder, d)):
        parts.append(f'<div class="row">{_thumb(p, site, f"cast/{slug}/portrait", "Portrait", big=True)}</div>')
    if kept:
        parts.append('<h3>Kept library stills</h3><div class="row">'
                     + "".join(_thumb(k, site, f"cast/{slug}/kept/{k.stem}", k.name.removesuffix("-full.jpg"), big=True) for k in kept)
                     + "</div>")
    parts += [_items("Canon", getattr(d, "canon", [])), _items("Identity", getattr(d, "identity", [])), "</details>"]
    return "".join(parts)


def build_cast(ctx) -> Path:
    chars = {s: d for s, d in sorted(ctx["designs"].items()) if d.kind == "character"}
    cast = {s: d for s, d in chars.items() if d.status == "approved"}
    drafts = {s: d for s, d in chars.items() if d.status == "draft"}
    index = []
    for slug, d in cast.items():
        p = _portrait(ctx["design_dir"] / slug, d)
        img = f'<img src="{web_copy(p, ctx["site"], f"cast/{slug}/index.jpg", 400)}" loading="lazy" alt="">' if p else ""
        index.append(f'<a href="#{slug}">{img}<span>{escape(d.name)}</span></a>')
    body = [f'<div class="index">{"".join(index)}</div>',
            '<div class="tools"><button type="button" data-open="1">Open all</button><button type="button" data-open="">Close all</button></div>',
            *(_section(s, d, ctx) for s, d in cast.items())]
    if drafts:
        body.append('<h2 id="proposals">Proposals</h2><p class="state">New characters waiting on a decision in Dailies.</p>'
                    + "".join(f"<section><h3>{escape(d.name)}</h3><p>{escape(getattr(d, 'bio', ''))}</p></section>" for d in drafts.values()))
    page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Cast</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Inter:wght@400;500;600&display=swap">'
            f'<style>{CSS}</style></head><body><main><header><h1>Cast</h1><a href="/">← Nightwire Studio</a><a href="/review/">Dailies</a></header>'
            '<p class="state">Every character as they stand now: one portrait per outfit, the signature look first, then the sheets and the kept library stills they are checked against. Tap any picture for full size.</p>'
            + "".join(body) + f"</main><script>{JS}</script></body></html>")
    out = ctx["site"] / "cast" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out
