"""The Studio's Game tab: _site/game/index.html (/review/game/), built with Dailies. Read-only, phone first, four parts:
the live game (polls the game server's /api/status through the Studio's own server at /svc/nightwire/status), who owes
whom, the world cards, and the latest ties check. Secrets stay behind a tap so the page never spoils the owner's game.
Handoff: ~/.local/share/nightwire-handoff/2026-12-27-game-tab.md; status fields: docs/superpowers/specs/2026-12-27-ledger-of-ties-design.md."""
import json
import re
from collections import defaultdict
from html import escape

from tools.review.staff import CSS as STAFF_CSS

STATUS = "/svc/nightwire/status"
SECRET = re.compile(r"(Secret: .*?)(?=\s[A-Z][a-z]+: |$)")

CSS = STAFF_CSS + """
.state{font:700 26px/1.2 var(--display);padding:14px 16px;border-radius:10px;background:var(--card);border:1px solid var(--line);margin:8px 0}
.state.good{border-color:#2f7d55} .state.look{border-color:var(--warn);color:var(--warn)} .state.none{color:var(--dim)}
.game,.entry{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0}
.game dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;margin:0} .game dt{color:var(--dim)} .game dd{margin:0}
.alarm{color:var(--warn)} .quiet{color:var(--faint)} details>summary{cursor:pointer;color:var(--dim)} .secret>summary{color:#c79bff}
ul.ties{list-style:none;padding:0;margin:6px 0} ul.ties li{padding:6px 0;border-top:1px solid var(--line)}
select{font:inherit;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:8px;width:100%;max-width:420px}
table{border-collapse:collapse} td,th{padding:4px 10px;border-top:1px solid var(--line);text-align:left}
"""


def tie_li(t, other: str, arrow: str) -> str:
    body = f"{arrow} <b>{escape(other)}</b> · {escape(t.kind)} ({escape(t.strength)}): {escape(t.what)}"
    return (f'<li><details class="secret"><summary>Secret tie · tap to show</summary>{body}</details></li>' if t.secret
            else f"<li>{body}</li>")


def ledger(ties) -> str:
    by = defaultdict(list)
    for t in ties:
        by[t.source].append(tie_li(t, t.target, "→"))
        by[t.target].append(tie_li(t, t.source, "←"))
    names = sorted(by)
    opts = "".join(f'<option value="t{i}">{escape(n)} ({len(by[n])})</option>' for i, n in enumerate(names))
    lists = "".join(f'<ul class="ties" id="t{i}"{"" if i == 0 else " hidden"}>{"".join(by[n])}</ul>' for i, n in enumerate(names))
    return (f'<select id="who" aria-label="Person, house or place">{opts}</select>{lists}'
            '<script>document.getElementById("who").onchange=e=>{for(const u of document.querySelectorAll("ul.ties"))'
            'u.hidden=u.id!==e.target.value}</script>')


def card_html(text: str) -> str:
    """A world card with its Secret: sentence behind a tap."""
    parts = SECRET.split(text)
    return "".join(f'<details class="secret"><summary>Secret · tap to show</summary>{escape(p)}</details>' if p.startswith("Secret: ")
                   else escape(p) for p in parts if p)


def world_html(world) -> str:
    out = []
    for title, entries in (("Houses and factions", world.factions), ("People", world.npcs), ("Districts", world.districts), ("Places", world.places)):
        items = "".join(f'<details class="entry"><summary><b>{escape(e.name)}</b>{f" · {escape(e.home)}" if getattr(e, "home", None) else ""}'
                        f'</summary><p>{card_html(e.card)}</p></details>' for e in entries)
        out.append(f'<h3 class="dept">{escape(title)} ({len(entries)})</h3>{items}')
    return "".join(out)


def checks_html(rows: list[dict]) -> str:
    if not rows:
        return '<p class="lead">No check results on this machine yet (<code>python -m tools.ties_check</code> writes them).</p>'
    run = max(r["run"] for r in rows)
    score = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["run"] == run:
            for key in ((r["kind"], r["arm"]), ("All", r["arm"])):
                score[key][0] += bool(r["passed"]); score[key][1] += 1
    arms = sorted({a for _, a in score})
    kinds = sorted({k for k, _ in score} - {"All"}) + ["All"]
    head = "".join(f"<th>{escape(str(a))}</th>" for a in arms)
    body = "".join(f"<tr><td>{escape(k)}</td>" + "".join(f"<td>{score[k, a][0]}/{score[k, a][1]}</td>" if (k, a) in score else "<td></td>"
                                                         for a in arms) + "</tr>" for k in kinds)
    return f'<p class="lead">Latest run: {escape(str(run))}. Right answers, with and without the change.</p><table><tr><th></th>{head}</tr>{body}</table>'


LIVE_JS = """
const box=document.getElementById('live'), st=document.getElementById('state');
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const RUN={suggestions:'Preparing suggested moves; the next action waits',action:'Telling an action',roll:'Telling a roll',text:'Answering a phone text',join:'A player joining'};
function game(g){
  const run=g.running?`${esc(RUN[g.running.kind]||g.running.kind)} · ${g.running.seconds} s${g.stuck?' <b class="alarm">(stuck?)</b>':''}`:'Waiting for the player';
  const last=g.last_turn?`${g.last_turn.seconds} s${g.last_turn.usual_seconds?` (usual ${g.last_turn.usual_seconds} s)`:''}${g.last_turn.slow?' <b class="alarm">slow</b>':''}`:'none yet';
  const ties=g.ties.length?g.ties.map(t=>{const b=`${esc(t.from)} → ${esc(t.to)} · ${esc(t.kind)}: ${esc(t.what)}`;
    return t.secret?`<li><details class="secret"><summary>Secret tie · tap to show</summary>${b}</details></li>`:`<li>${b}</li>`}).join(''):'<li class="quiet">none this turn</li>';
  const prob=p=>`<li>${esc(p.text)}${p.detail?` <details><summary>detail</summary>${esc(p.detail)}</details>`:''}</li>`;
  const alarms=g.problems.filter(p=>p.level==='alarm'), handled=g.problems.filter(p=>p.level!=='alarm');
  return `<div class="game"><dl><dt>Where</dt><dd>${esc(g.place)} · night ${esc(g.night)} · ${esc(g.time)}</dd>
    <dt>Who is here</dt><dd>${g.here.map(esc).join(', ')||'nobody'}</dd><dt>Now</dt><dd>${run}</dd><dt>Last turn</dt><dd>${last}</dd></dl>
    <p><b>Ties the game master was told</b></p><ul class="ties">${ties}</ul>
    ${alarms.length?`<p class="alarm"><b>Problems</b></p><ul class="alarm">${alarms.map(prob).join('')}</ul>`:''}
    ${handled.length?`<details class="quiet"><summary>${handled.length} handled by the game itself</summary><ul>${handled.map(prob).join('')}</ul></details>`:''}</div>`}
async function poll(){
  let s=null; try{const r=await fetch('STATUS',{cache:'no-store',signal:AbortSignal.timeout(4000)}); if(r.ok) s=await r.json()}catch(e){}
  const open=[...box.querySelectorAll('details[open]')].length;  // never close what the owner just tapped open
  if(!s){st.className='state look';st.textContent='Needs a look: the game server is not answering';}
  else if(!s.games.length){st.className='state none';st.textContent='No game running';}
  else{st.className='state '+(s.status==='good'?'good':'look');st.textContent=s.status==='good'?'All good':'Needs a look';}
  if(!open) box.innerHTML=s?s.games.map(game).join(''):'';
}
poll(); setInterval(poll,5000);
""".replace("STATUS", STATUS)


def page(ties, world, rows: list[dict]) -> str:
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Game · Nightwire Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Inter:wght@400;500;600&display=swap">'
            f'<style>{CSS}</style></head><body><main><h1>Game</h1>'
            '<h2>Live game</h2><p class="lead">Updates every 5 seconds. Secrets stay hidden until you tap them.</p>'
            f'<div id="state" class="state none">Checking…</div><div id="live"></div>'
            f'<h2>Who owes whom</h2><p class="lead">Pick a person, house or place to see their ties both ways: → is a tie they hold toward someone, ← one held toward them.</p>{ledger(ties)}'
            f'<h2>World</h2>{world_html(world)}'
            f'<h2>Checks</h2>{checks_html(rows)}</main>'
            f'<script>{LIVE_JS}</script>'
            '<script type="module">import("/studio-ui/topbar.js").then(m => m.mountTopBar("game", {fixed: true})).catch(() => {});</script>'
            '</body></html>')


def build_game(ctx):
    from narrator.ties import kuroshio_ties
    from narrator.world import kuroshio
    rows = []
    for f in sorted((ctx["design_dir"] / "ties-check").glob("*.jsonl")):
        rows += [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    out = ctx["site"] / "game" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(kuroshio_ties(), kuroshio(), rows))
    return out
