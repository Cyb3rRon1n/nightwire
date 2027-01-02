"""The Staff room (owner 2026-12-22: "see each agent/judge, their phase and responsibility in the production process ...
all agents like employees of a company, Nightwire Studio"). One card per member of the production: what they check,
the phases they work in, how often you agree with them, and what they last worked on. Static HTML at
_site/staff/index.html (/review/staff/), built with Dailies."""

import json
from html import escape

from tools.review import agreement
from tools.review_panel import entry

# The studio's phases, as on the Home stage strip (homelab-ops studio-ui/model.js STAGES).
PHASES = ["Story", "Design", "Stage", "Render", "Animate", "Deliver"]

# id, name, kind, what they check, phases, colour. `id` matches the review panel's reviewer names where there is one.
STAFF = [
    ("director", "Director", "You", "Every card ends with you: Keep, Fix or Redo. Your answers are what everyone below is "
     "scored against.", PHASES, "#ff3d8b"),
    ("lead", "Lead artist", "Claude", "Draws, fixes and installs; writes a lean and the reasons on every card; reads the "
     "reviewers and decides what to redraw before a card reaches you.", PHASES, "#5fd3ff"),
    ("keeper", "Model-sheet keeper", "Claude, from your answers", "Keeps each character's list of details: every strand, "
     "pocket and earring, which side it is on, its colour, and what must never appear. Every detail you catch becomes a "
     "row, so nobody misses it twice.", ["Design"], "#e879f9"),
    ("writer", "Character writer", "Claude, from the bible", "Writes who each character is inside first: what they "
     "were made or raised for, what they hide, what they want and will not say. Their faces, tell and habits follow from it, "
     "so no two characters smile, sulk or startle the same way. Proposes; the lead approves.",
     ["Story", "Design"], "#f9a8d4"),
    ("cast", "Cast checker", "Program, no AI", "Compares every character's written expressions with the whole cast and "
     "holds any face another character could wear word for word.", ["Story", "Design"], "#94a3b8"),
    ("measure", "Measuring tool", "Program, no AI", "Measures every view item by item from the list: each colour's side, "
     "part colours against the front, and items that should not be there. A failing check holds the card.", ["Design"], "#9aa3b5"),
    ("finish", "Finish measure", "Program, no AI", "Measures how hard and dark the lines are on every head against the "
     "sheet you kept, and each background against its siblings. A set drawn heavier than your keep is held as a whole "
     "before any reviewer sees it.", ["Design"], "#cbd5e1"),
    ("model", "Model reviewer", "AI, works blind", "Same face, age, build and hair as the main picture; one head and "
     "face shape in every view; no cheek seen from behind.", ["Design", "Render"], "#ffb347"),
    ("colour", "Colour reviewer", "AI, works blind", "Each named colour present under neutral light; no forbidden colour "
     "(a white shirt never blue).", ["Design"], "#c084fc"),
    ("continuity", "Continuity reviewer", "AI, works blind", "Every locked detail in every view, on the right side; no "
     "invented extras; no props on a sheet; colours the same in every view.", ["Design"], "#4ade80"),
    ("figure", "Figure reviewer", "AI, works blind", "Holds every view's body against the main picture and your words for "
     "it: height, waist, hips, legs. Clothes may cover the figure but never hide or change it (a loose cardigan that widens "
     "the hips fails).", ["Design"], "#fda4af"),
    ("hair", "Hair checker", "AI, works blind", "Sees only the head of each view, beside the main picture, and answers "
     "every hair and face row of the list: length, the shaved side, the streak, no cheek from behind.", ["Design"], "#fb7185"),
    ("clothes", "Clothes checker", "AI, works blind", "Sees only the body crops and answers every clothes row: sleeves, "
     "pockets, socks, shoes, and nothing from another outfit (knee pads, straps).", ["Design"], "#38bdf8"),
    ("accessories", "Accessories checker", "AI, works blind", "Sees only the head crop at full size and answers every "
     "accessory row: each earring, cuff and stud on its own ear, no extras.", ["Design"], "#fbbf24"),
    ("retouch", "Retouch inspector", "AI, works blind", "Sees each spot fixed by hand, cut with its surroundings, and says "
     "whether it looks drawn by the same hand: no seam, blur, box edge, or line, colour or light that differs.", ["Design"], "#a78bfa"),
    ("acting", "Acting reviewer", "AI, works blind", "Each expression reads as its name and as the character's own tell, "
     "and feels like who they are inside; never a stock face, never one the design rules out.", ["Design"], "#f472b6"),
    ("layout", "Layout reviewer", "AI, works blind", "Full body, same size and framing across views; nothing cut off.",
     ["Design", "Stage"], "#60a5fa"),
    ("style", "Style reviewer", "AI, works blind", "Same line weight, shading and light as the pier artist (Hachi at the "
     "pier), and every picture of a set drawn by the same hand.", ["Design", "Render"], "#facc15"),
    ("nuc", "Second opinion", "Different AI on the NUC", "A separate model on another machine re-checks likeness and "
     "continuity, so one model's blind spots are not the only ones.", ["Design"], "#34d399"),
    ("loops", "Loop checker", "Program, no AI", "Checks a loop's seam and drift before a video card goes out.",
     ["Animate"], "#a78bfa"),
    ("producer", "Producer", "Program, no AI", "Keeps the Studio status box: where each character is and for how long, why "
     "views are held, sets going round in circles, your open questions, and how steady each reviewer is.", PHASES, "#f0abfc"),
    ("research", "Research department", "Claude, reads outside sources", "Between characters, looks at how other "
     "studios and new tools solve our problems. Proposes only: nothing is used before one test card beats our current look.",
     ["Design", "Render"], "#67e8f9"),
    ("delivery", "Game delivery", "Claude, with programs", "Carries kept work into the game: portraits and the six mood faces "
     "after you keep a card (earlier pictures backed up), each character's style file, and timing live scene pictures.",
     ["Deliver"], "#86efac"),
    # The game sector (its own Claude session since 2026-12-27; handoff 2026-12-27-game-tab). Not scored yet.
    ("gamelead", "Game lead", "Claude, game session", "Chooses what is built next, runs the game departments, and brings "
     "you one card per build.", ["Story"], "#fde047"),  # owner approved the bigger game team 2026-12-27
    ("world", "World office", "Claude, game session", "Keeps the city's facts: people, houses, places, who owes whom.",
     ["Story"], "#fbbf24"),
    ("rules", "Rules and money", "Claude, game session", "Decides what is possible in the game and what it costs.",
     ["Story"], "#f97316"),
    ("story", "Story room", "Claude, game session", "Threats, leads, promises and the daily routines of the city.",
     ["Story"], "#fb7185"),
    ("guide", "Player guide", "AI, works blind", "Plays and reads as a newcomer: is it easy to start, is it clear what "
     "to do, plain words, phone screens.", ["Story"], "#a3e635"),
    ("sense", "Sense checker", "AI, works blind", "Reads finished game sessions without knowing what changed, and flags "
     "anything that contradicts itself.", ["Story"], "#2dd4bf"),
    ("testers", "Test players", "AI players", "Play the game to find where it breaks.", ["Story"], "#c084fc"),
    ("gameresearch", "Game research", "Claude, reads outside sources", "Between builds, looks at how other games and new "
     "tools solve our problems, and finds sources before each build. Proposes only: nothing is used until a test beats what "
     "we have.", ["Story"], "#0ea5e9"),
]
# The studio's departments, in the order a picture moves through them (spec 2026-12-22-studio-departments).
DEPARTMENTS = [
    ("Direction", "Decides what is good enough.", ("director", "lead")),
    ("Design", "Keeps the truth about each character.", ("writer", "cast", "keeper")),
    ("Drawing review", "Checks the drawing as a whole.", ("model", "figure", "layout", "style", "acting")),
    ("Checking", "Goes detail by detail, view by view, before any card reaches you.", ("continuity", "hair", "clothes", "accessories", "retouch")),
    ("Colour and measuring", "Numbers, not opinions.", ("colour", "measure", "finish")),
    ("Second opinion", "Other machines and programs that double-check.", ("nuc", "loops")),
    ("Running the studio", "Watches the whole line and looks outside it.", ("producer", "research")),
    ("Delivery", "Gets kept work into the game.", ("delivery",)),
    ("Game", "Builds the game itself, beside the studio: its world, rules and story.",
     ("gamelead", "world", "rules", "story", "guide", "sense", "testers", "gameresearch")),
]
# A score means something from this many answered views; below it the card says "learning".
NEED = 10
EVERY = ("director", "lead")  # in every phase: named once above the lanes, not in each
CSS = """:root{color-scheme:dark;--bg:#0a0b11;--card:#14161f;--fg:#e9e8f0;--dim:#a3a7b6;--faint:#6b7080;--line:#262a36;--warn:#ffb347;
  --display:"Rajdhani","Arial Narrow",system-ui,sans-serif}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 Inter,system-ui,sans-serif}
main{max-width:1400px;margin:0 auto;padding:64px 16px 24px}
h1{margin:.1em 0;font:700 1.8rem/1 var(--display);letter-spacing:.2em;text-transform:uppercase}
h2{margin:1.2em 0 .4em;font:700 1.1rem var(--display);letter-spacing:.12em;text-transform:uppercase;color:var(--dim)}
p.lead{color:var(--dim);max-width:60em}
.lanes{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px}
.lane{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px}
.lane b{display:block;font:700 .9rem var(--display);letter-spacing:.1em;text-transform:uppercase}
.lane .faces{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}
.face{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:50%;font:700 .8rem var(--display);color:#0a0b11;text-decoration:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}
.who{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:6px;scroll-margin-top:64px}
.who header{display:flex;gap:10px;align-items:center} .who .face{width:44px;height:44px;font-size:1.1rem}
.who h3{margin:0;font:700 1.1rem var(--display);letter-spacing:.08em;text-transform:uppercase}
.who small{color:var(--faint)} .who p{margin:0;color:var(--dim);font-size:.9em}
h3.dept{margin:1em 0 0;font:700 1rem var(--display);letter-spacing:.12em;text-transform:uppercase}
.tags{display:flex;flex-wrap:wrap;gap:4px} .tags span{border:1px solid var(--line);border-radius:999px;padding:0 8px;font-size:.75em;color:var(--dim)}
.score{font-size:.9em} .score.warn{color:var(--warn)} .now{font-size:.8em;color:var(--faint)}
@media (max-width:700px){.lanes{grid-template-columns:repeat(3,minmax(0,1fr))}}"""


CODE = {"cast": "CA", "colour": "CL", "continuity": "CT", "story": "ST"}  # two "CR"s and two "SR"s otherwise


def initials(name: str, mid: str = "") -> str:
    return CODE.get(mid) or "".join(w[0] for w in name.split()[:2]).upper()


def last_work(panels: dict) -> dict[str, tuple[str, str]]:
    """{reviewer: (card folder, at)} of each reviewer's newest stored panel answer."""
    out: dict[str, tuple[str, str]] = {}
    for folder, data in panels.items():
        for reviewer, e in data.items():
            at, _ = entry(e)
            reviewer = "nuc" if reviewer.startswith("nuc-") else reviewer
            if at and at > out.get(reviewer, ("", ""))[1]:
                out[reviewer] = (folder, at)
    return out


def score_line(member: str, panel: dict, lead: dict) -> tuple[str, bool]:
    """(the card's agreement line, whether to mark it). Marked: you overrule them more often than not."""
    if member == "director":
        return "Sets the standard everyone is scored against.", False
    if member == "lead":
        n, a = lead.get("answered", 0), lead.get("agreed", 0)
        r, ra = lead.get("recent", 0), lead.get("recent_agreed", 0)
        return (f"Agreed with you on {a} of {n} cards; {ra} of {r} recently." if n else "No answered cards yet.",
                n >= NEED and ra * 2 < r)
    s = panel.get(member)
    if not s:
        return "Not scored yet: no card they checked has your answer.", False
    line = f"Agreed with you on {s['agreed']} of {s['answered']} views"
    line += f"; caught {s['caught']} the lead artist missed." if s["caught"] else "."
    if s["answered"] < NEED:
        line += " Still learning (too few answers to judge)."
    return line, s["answered"] >= 5 and s["agreed"] * 2 < s["answered"]


def page(panels: dict, store: dict, opinions: dict, picks: dict | None = None) -> str:
    rows = agreement.panel_rows(panels, store, opinions)
    panel = agreement.panel_summary([{**r, "reviewer": "nuc" if r["reviewer"].startswith("nuc-") else r["reviewer"]} for r in rows])
    lead = agreement.summary(agreement.pairs(opinions, store, picks))
    work = last_work(panels)
    face = {m[0]: f'<a class="face" href="#{m[0]}" style="background:{m[5]}" title="{escape(m[1])}">{initials(m[1], m[0])}</a>' for m in STAFF}
    lanes = "".join(f'<div class="lane"><b>{p}</b><div class="faces">{"".join(face[m[0]] for m in STAFF if p in m[4] and m[0] not in EVERY) or "<small>you and me</small>"}</div></div>'
                    for p in PHASES)
    cards = {}
    for mid, name, kind, checks, phases, colour in STAFF:
        line, warn = score_line(mid, panel, lead)
        now = f'<div class="now">Last worked on: {escape(work[mid][0])} · {escape(work[mid][1][:10])}</div>' if mid in work else ""
        cards[mid] = (f'<article class="who" id="{mid}"><header><span class="face" style="background:{colour}">{initials(name, mid)}</span>'
                     f'<div><h3>{escape(name)}</h3><small>{escape(kind)}</small></div></header><p>{escape(checks)}</p>'
                     f'<div class="tags">{"".join(f"<span>{p}</span>" for p in phases)}</div>'
                     f'<div class="score{" warn" if warn else ""}">{"⚠ " if warn else ""}{escape(line)}</div>{now}</article>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Staff · Nightwire Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Inter:wght@400;500;600&display=swap">'
            f'<style>{CSS}</style></head><body><main><h1>Staff</h1>'
            '<p class="lead">Everyone who works on a Nightwire picture before it reaches you, and what they answer for. The AI '
            'reviewers work blind: each sees only the pictures and its own question, never the others\' answers or mine. '
            'At the gate each reviewer sits three times and two of the three must agree to hold a view; an identity problem '
            'holds even if seen once. '
            '⚠ marks someone you overrule more often than not; they get retrained or replaced.</p>'
            f'<h2>Who works in each phase</h2><p class="lead">You and I are in every phase; the specialists below come in where they are needed.</p><div class="lanes">{lanes}</div>'
            '<h2>The team</h2>' + "".join(f'<h3 class="dept">{escape(d)}</h3><p class="lead">{escape(w)}</p><div class="grid">{"".join(cards[m] for m in ids)}</div>'
                                          for d, w, ids in DEPARTMENTS) + '</main>'
            '<script type="module">import("/studio-ui/topbar.js").then(m => m.mountTopBar("staff", {fixed: true})).catch(() => {});</script>'
            '</body></html>')


def build_staff(ctx, opinions: dict, picks: dict | None = None):
    pd = ctx["design_dir"] / "review" / "panel"
    panels = {f.stem: json.loads(f.read_text()) for f in sorted(pd.glob("*.json"))} if pd.exists() else {}
    out = ctx["site"] / "staff" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(panels, ctx["images"] or {}, opinions, picks))
    return out
