"""python -m tools.review build [--world-ids PATH] | migrate | marks [--card ID] | where SLUG DEPT WHO [WHAT]"""

import json
import argparse
import os
import sys
from pathlib import Path

from narrator.designs import load_designs
from tools.shorts import SHORTS_DIR
from tools.review.board import build_board
from tools.review.cast import build_cast
from tools.review import migrate, producers, where
from tools.review import marks
from tools.review.registry import SOURCES, attach_opinions, build_items, write_items, write_sources

PAGE = Path(__file__).with_name("inbox.html")
REMOTE = "192.168.10.41:anvil-deploy/stack/dashboard/review/"


def design_dir() -> Path:
    return Path(os.environ.get("NIGHTWIRE_DESIGN_DIR", "design-data"))


def _fetch_images() -> dict:
    from tools.shorts.__main__ import _images_or_warn
    return _images_or_warn()


def _pull_sessions(dest: Path) -> Path:
    """A copy of the live game's sessions (gpu-box container) for the lore cards; best effort, the last copy otherwise."""
    import subprocess
    dest.mkdir(parents=True, exist_ok=True)
    try:
        tar = subprocess.run(["ssh", "-o", "ConnectTimeout=5", "192.168.10.41",
                              "docker exec nightwire-server-1 tar -C /data/sessions -cf - ."],
                             capture_output=True, timeout=30, check=True).stdout
        subprocess.run(["tar", "-C", str(dest), "-xf", "-"], input=tar, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"lore: live sessions not pulled ({e}); using the last copy")
    return dest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tools.review")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--world-ids", type=Path, help="world-page/ids.json (default: the lab archive's, when present)")
    b.add_argument("--retire", nargs="+", default=[], metavar="KIND", help="set aside every current item of these kinds (superseded)")
    sub.add_parser("migrate")
    w = sub.add_parser("where", help="where a character is right now (the Cast page tag)")
    w.add_argument("slug")
    w.add_argument("dept", choices=where.DEPTS)
    w.add_argument("who")
    w.add_argument("what", nargs="?", default="")
    m = sub.add_parser("marks", help="the owner's per-picture fixes, with boxes in source pixels for fix_area --shape")
    m.add_argument("--card", help="just this card id (or id prefix)")
    g = sub.add_parser("agreement", help="how often my lean matched the owner's answer, and the misses to learn from")
    g.add_argument("--recent", type=int, default=20)
    g.add_argument("--panel", action="store_true", help="score each panel reviewer against your verdicts instead")
    a = ap.parse_args(argv)
    if a.cmd == "migrate":
        return migrate.run()
    dd = design_dir()
    if a.cmd == "where":
        try:
            print(where.write(a.slug, a.dept, a.who, a.what, dd))
        except ValueError as e:
            sys.exit(str(e))
        return 0
    if a.cmd == "agreement":
        from tools.review import agreement
        ops = dd / "review" / "opinions.json"
        if a.panel:
            pd = dd / "review" / "panel"
            panels = {f.stem: json.loads(f.read_text()) for f in sorted(pd.glob("*.json"))} if pd.exists() else {}
            print(agreement.panel_report(agreement.panel_summary(agreement.panel_rows(
                panels, _fetch_images(), json.loads(ops.read_text()) if ops.exists() else {}))))
            return 0
        lf = dd / "review" / "_site" / "leans.json"
        picks = json.loads(lf.read_text()).get("picks", {}) if lf.exists() else {}
        rows = agreement.pairs(json.loads(ops.read_text()) if ops.exists() else {}, _fetch_images(), picks)
        print(agreement.report(agreement.summary(rows, a.recent)))
        return 0
    if a.cmd == "marks":
        src = dd / "review" / "_site" / "sources.json"
        store = {k: v for k, v in _fetch_images().items() if not a.card or k.startswith(a.card)}
        print(marks.report(marks.fix_marks(store, json.loads(src.read_text()) if src.exists() else {})))
        return 0
    site = dd / "review" / "_site"
    archives = sorted(dd.glob("lab-archive/*/world-page/ids.json"))  # dated names: last is newest
    world_ids = a.world_ids or (archives[-1] if archives else None)
    ctx = {"design_dir": dd, "site": site, "world_ids": world_ids, "shorts_site": dd / "shorts" / "_site",
           "designs": load_designs(), "images": _fetch_images(),
           "shorts_dir": Path(os.environ.get("NIGHTWIRE_SHORTS_DIR", SHORTS_DIR))}
    ctx["sessions_dir"] = Path(os.environ.get("NIGHTWIRE_SESSIONS_DIR") or _pull_sessions(dd / "sessions"))
    from tools.train import sync  # Train's findings live on gpu-box; best effort, the last copy otherwise
    sync.pull(dd)
    retired = dd / "review" / "retired.txt"  # one id per line; retire with: build --retire KIND
    ctx["retired"] = set(retired.read_text().split()) if retired.exists() else set()
    items, errors = build_items(producers.ALL, ctx)
    if a.retire:
        gone = [i.id for i in items if i.kind in a.retire]
        retired.parent.mkdir(parents=True, exist_ok=True)
        with retired.open("a") as f:
            f.writelines(i + "\n" for i in gone)
        items = [i for i in items if i.kind not in a.retire]
        print(f"retired {len(gone)} item(s) of kind {', '.join(a.retire)}")
    opinions = dd / "review" / "opinions.json"  # my suggestion per card: {id or id prefix: {"lean", "why"}}
    if n := producers.carry_identical(items, ctx["images"] or {}, SOURCES):
        print(f"carried {n} identical picture(s)")
    ops = json.loads(opinions.read_text()) if opinions.exists() else {}
    attach_opinions(items, ops)
    write_items(items, site)
    from tools.review.agreement import ANSWER  # my lean per card, retired cards included, for the Done tab's agreement line
    lf = site / "leans.json"
    try:  # picks build up over time: a redone card leaves the build, and its pick must still count
        picks = json.loads(lf.read_text()).get("picks", {})
    except (OSError, ValueError, AttributeError):
        picks = {}
    for it in items:
        if it.extra.get("choice") and isinstance(it.extra.get("pick"), int) and 0 <= it.extra["pick"] < len(it.files) + len(it.compare):
            picks[it.id] = (it.files + [c["url"] for c in it.compare])[it.extra["pick"]]
    lf.write_text(json.dumps({"leans": {k: v["lean"] for k, v in ops.items() if isinstance(v, dict) and v.get("lean") in ANSWER},
                              "picks": picks}))
    sources = json.loads(write_sources(site).read_text())
    sf = dd / "review" / "settled.json"  # {card with a fix: card where the owner kept the corrected picture}
    settled = json.loads(sf.read_text()) if sf.exists() else {}
    fixes, retired = marks.split_fresh(marks.fix_list(ctx["images"] or {}, sources, {i.id: i.title for i in items},
                                                      {i.id: i.project for i in items}, settled))
    (site / "fixes.json").write_text(json.dumps(fixes, indent=1))  # the studio home's Fixes panel (spec 2026-12-03-review-redo-loop)
    (site / "fixes-archive.json").write_text(json.dumps(retired, indent=1))  # asked before the fresh start: kept, not shown
    (site / "board.json").write_text(json.dumps(build_board(items), indent=1))
    (site / "index.html").write_text(PAGE.read_text())
    try:
        build_cast(ctx)  # /review/cast/: the cast as it stands now
        from tools.studio_status import status  # the Producer's report, for the Studio home's status box
        (ctx["site"] / "status.json").write_text(json.dumps(status(ctx["design_dir"]), indent=1))
    except Exception as e:  # never lose the Dailies build over the cast page
        errors.append(f"cast page: {e}")
    try:
        from tools.review.staff import build_staff
        build_staff(ctx, ops, picks)  # /review/staff/: who checks what, and how often you agree with them
    except Exception as e:  # never lose the Dailies build over the staff page
        errors.append(f"staff page: {e}")
    try:
        from tools.review.game import build_game
        build_game(ctx)  # /review/game/: the live game, who owes whom, the world, the ties check
    except Exception as e:  # never lose the Dailies build over the game page
        errors.append(f"game page: {e}")
    for e in errors:
        print(f"warning: {e}", file=sys.stderr)
    for name, why in (ctx.get("held") or {}).items():  # cards the gate keeps from the owner until fixed (or a `question` file)
        print(f"held: {name}: {len(why)} open problem(s), first: {why[0]}")
    print(f"{len(items)} item(s); publish with:\nrsync -a {site}/ {REMOTE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
