"""One function per kind of reviewable work. Each returns Items; registry.build_items collects them.
URLs point at pages already published on the AI Lab box (/designs, /world, /shorts) or at copies made with web_copy."""

import datetime as dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from narrator.design_sheets import CHARACTER_SHEETS
from tools.review import marks
from tools.review.registry import Item, web_copy

SHEETS = (("portrait", "Portrait"), ("expressions", "Expressions"), ("turnaround", "Turnaround"),
          ("colorguide", "Colour guide"), ("props", "Hands and props"))


PICK_FIRST = "Claude picks one candidate first; approve the chosen one"  # candidates are shown so the owner can see them, but only the chosen file is approvable


def sheet_id(slug: str, version: str) -> str:
    return f"sheet--{slug}--{version}"


def sheets(ctx) -> list[Item]:
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        folder = ctx["design_dir"] / slug
        now = [(s, t) for s, t in SHEETS if (folder / f"{s}.png").exists()]
        if d.kind != "character" or d.status != "approved" or not now or getattr(d, "wardrobe", None):
            continue  # characters with wardrobe states are reviewed on their character card instead
        judged = [folder / f"{s}.png" for s in CHARACTER_SHEETS if (folder / f"{s}.png").exists()]
        if not judged:
            continue
        version = str(max(f.stat().st_mtime_ns for f in judged))  # = design_studio._review_page (props not counted)
        files = [web_copy(folder / f"{s}.png", ctx["site"], f"sheets/{slug}/{s}.jpg") for s, _ in now]
        compare = [{"label": f"{t}: before", "url": web_copy(folder / f"{s}-old.png", ctx["site"], f"sheets/{slug}/{s}-old.jpg")}
                   for s, t in SHEETS if (folder / f"{s}-old.png").exists()]
        out.append(Item(sheet_id(slug, version), "sheet", "designs", slug, f"{d.name}: model sheets", files, compare))
    return out


def _bible_data(d) -> dict:
    return {"identity": list(d.identity), "appearance": d.appearance,
            "wardrobe": {k: {"text": w.text, "tags": w.tags, "props": list(w.props)} for k, w in sorted(d.wardrobe.items())}}


def bible_id(d, slug: str) -> str:
    """Changes whenever the bible text does, so a keep on old text never approves new text."""
    blob = json.dumps(_bible_data(d), sort_keys=True, ensure_ascii=False)
    return f"bible--{slug}--{hashlib.sha256(blob.encode()).hexdigest()[:10]}"


def bible_text(d) -> str:
    lines = ["Identity:", *[f"- {i}" for i in d.identity], f"Appearance: {d.appearance}"]
    for k, w in sorted(d.wardrobe.items()):
        lines += [f"State {k}: {w.text}", f"  tags: {w.tags}", f"  props: {', '.join(w.props)}"]
    return "\n".join(lines)


def bibles(ctx) -> list[Item]:
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        if d.kind != "character" or d.status == "draft" or not (getattr(d, "identity", None) or getattr(d, "wardrobe", None)):
            continue  # drafts (proposed characters) are reviewed whole on their canon card
        folder = ctx["design_dir"] / slug
        files = [web_copy(folder / f"{s}.png", ctx["site"], f"bibles/{slug}/{s}.jpg")
                 for s in ("turnaround", "portrait") if (folder / f"{s}.png").exists()]
        text = bible_text(d)
        dec = ctx["design_dir"] / "bibles" / f"{slug}-decisions.md"
        if dec.exists():
            text += "\n\nOpen decisions (answer in the Fix note):\n" + dec.read_text()
        out.append(Item(bible_id(d, slug), "bible", "designs", slug, f"{d.name}: bible TEXT to approve — pictures are the OLD sheets, for comparison; Keep to render new matching sheets", files, context=text))
    return out


def canon_text(d) -> str:
    facts = getattr(d, "canon", None) or []
    return "\n".join([*([f"Bio: {d.bio}"] if getattr(d, "bio", "") else []), *(["Canon:", *[f"- {c}" for c in facts]] if facts else [])])


def canon(ctx) -> list[Item]:
    """New character proposals (drafts): bio, canon facts and the whole bible on one card. Approved characters are
    reviewed whole on their character card instead (owner 2026-12-01: one card per character change)."""
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        if d.kind != "character" or d.status != "draft" or not getattr(d, "canon", None):
            continue
        text = canon_text(d) + f"\n\nHeight: {getattr(d, 'height_cm', 0)} cm\n" + bible_text(d)
        h = hashlib.sha256(text.encode()).hexdigest()[:10]
        folder = ctx["design_dir"] / slug
        files = [web_copy(folder / f"{s}.png", ctx["site"], f"bibles/{slug}/{s}.jpg")
                 for s in ("turnaround", "portrait") if (folder / f"{s}.png").exists()]
        out.append(Item(f"canon--{slug}--{h}", "bible", "designs", slug,
                        f"New character proposal: {d.name}. Keep = add to the cast and render candidates; Fix = say what to change",
                        files, context=text))
    return out


SET_ORDER = ("turnaround", "portrait", "expressions", "props")


def sheet_set_id(slug: str, state: str, folder: Path) -> str:
    h = hashlib.sha256()
    for s in SET_ORDER:
        h.update((folder / f"{s}.png").read_bytes())
    return f"sheet--{slug}--{state}--{h.hexdigest()[:10]}"


def checked(slug: str, state: str, folder: Path) -> str | None:
    """The state's sheet_set_id when its set is complete and Claude's full-size check passed for exactly these files
    (spec section 1: a `checked` file in the state folder holding that id), else None."""
    mark = folder / "checked"
    if not mark.exists() or not all((folder / f"{s}.png").exists() for s in SET_ORDER):
        return None
    sid = sheet_set_id(slug, state, folder)
    return sid if mark.read_text().strip() == sid else None


def kept_sheet(design_dir: Path, slug: str, name: str = "turnaround") -> Path:
    """The newest clean outfit reference: the checked signature set's sheet, else work's, else another checked state's,
    else the original 2026-11-03 sheet (owner 2026-12-02: replace references with the updated, cleaner ones; the
    originals were archived 2026-12-03, so that last path only exists for a design with no outfits)."""
    root = design_dir / slug / "wardrobe"
    states = sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    for state in sorted(states, key=lambda s: (s != "signature", s != "work")):
        if checked(slug, state, root / state):
            return root / state / f"{name}.png"
    return design_dir / slug / f"{name}.png"


def kept_turnaround(design_dir: Path, slug: str) -> Path:
    return kept_sheet(design_dir, slug, "turnaround")


def sheet_sets(ctx) -> list[Item]:
    """Per-state cards; superseded by `characters` (not in ALL), kept for one-off use."""
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        for state, w in sorted((getattr(d, "wardrobe", None) or {}).items()):
            folder = ctx["design_dir"] / slug / "wardrobe" / state
            sid = checked(slug, state, folder)
            if not sid:
                continue
            names = [*SET_ORDER, "headangles", "views", "colorguide"]
            files = [web_copy(folder / f"{s}.png", ctx["site"], f"sheets/{slug}/{state}/{s}.jpg")
                     for s in names if (folder / f"{s}.png").exists()]
            top = ctx["design_dir"] / slug
            compare = [{"label": f"{s.capitalize()}: original", "url": web_copy(top / f"{s}.png", ctx["site"], f"sheets/{slug}/{state}/orig-{s}.jpg")}
                       for s in ("turnaround", "portrait") if (top / f"{s}.png").exists()]
            if (folder / "portrait-grey.png").exists():  # the approved grey portrait the kept-look one replaces
                compare.append({"label": "Portrait before (grey studio look)",
                                "url": web_copy(folder / "portrait-grey.png", ctx["site"], f"sheets/{slug}/{state}/portrait-grey.jpg")})
            compare += [{"label": f"Kept still: {k.name.removesuffix('-full.jpg')}",
                         "url": web_copy(k, ctx["site"], f"sheets/{slug}/kept-{k.stem}.jpg")} for k in ctx.get("kept", {}).get(slug, [])[:3]]
            context = "\n".join(["Identity:", *[f"- {i}" for i in d.identity], f"State {state}: {w.text}"])
            out.append(Item(sid, "sheet-set", "designs", slug,
                            f"{d.name}: {state} sheet set", files, compare, context=context))
    return out


STATE_SHEETS = (("portrait", "Portrait"), ("turnaround", "Turnaround"), ("expressions", "Expressions"),
                ("headangles", "Head angles"), ("views", "Body views"), ("props", "Hands and props"), ("colorguide", "Colour guide"))


def states(d) -> list[str]:
    """Wardrobe states, the signature (original) look first."""
    return sorted(getattr(d, "wardrobe", None) or {}, key=lambda s: (s != "signature", s))


def new_states(d, wardrobe_dir: Path) -> list[str]:
    """Outfits written in the bible but never drawn; their text waits for the owner's keep (design_studio._bible_gate)."""
    return [s for s in states(d) if not (wardrobe_dir / s).is_dir()]


def new_outfits(ctx) -> list[Item]:
    """An outfit added to a character who already has drawn ones: one text card. Its id is the bible id, so a Keep opens
    the bible gate for exactly this text. Gone once drawing starts; the character card then shows the sheets."""
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        if d.kind != "character" or d.status != "approved":
            continue
        new = new_states(d, ctx["design_dir"] / slug / "wardrobe")
        if not new or len(new) == len(states(d)):
            continue
        ref = kept_sheet(ctx["design_dir"], slug)
        files = [web_copy(ref, ctx["site"], f"bibles/{slug}/turnaround.jpg")] if ref.exists() else []
        text = "\n\n".join([*(f"New outfit ({s}): {d.wardrobe[s].text}\n  tags: {d.wardrobe[s].tags}\n  props: {', '.join(d.wardrobe[s].props)}"
                              for s in new), "The whole bible:\n" + bible_text(d)])
        out.append(Item(bible_id(d, slug), "bible", "designs", slug,
                        f"{d.name}: new {' and '.join(new)} outfit, TEXT to approve. The picture is a current outfit, for comparison; Keep = draw it",
                        files, context=text))
    return out


def character_id(slug: str, d, folders: dict[str, Path], sids: dict[str, str]) -> str:
    """bible hash (so a keep approves exactly this bible text, see design_studio._bible_gate) + a hash of every
    state's sheets and the story text, so any change asks again. sids: each state's sheet_set_id."""
    h = hashlib.sha256(canon_text(d).encode())
    for state, folder in folders.items():
        h.update(sids[state].encode())  # = the bytes of the checked sheets
        for name in ("headangles", "views", "colorguide"):
            if (folder / f"{name}.png").exists():
                h.update(name.encode() + (folder / f"{name}.png").read_bytes())
    bh = bible_id(d, slug).rsplit("--", 1)[1]
    return f"character--{slug}--{bh}--{h.hexdigest()[:10]}"


def _installed(design_dir: Path, src: dict[str, Path], site: Path, rel: str) -> dict[str, str]:
    """{picture url: its before url} for sheets another session installed (review/installed.json, paths start
    "design-data/"); entries for files not on this card are skipped, and so is a bad entry, on its own."""
    try:
        entries = json.loads((design_dir / "review" / "installed.json").read_text())
        by_path = {p.resolve(): u for u, p in src.items()}
    except (OSError, ValueError):
        return {}
    out = {}
    for e in entries if isinstance(entries, list) else []:
        try:
            rest = lambda k: design_dir / str(e[k]).removeprefix("design-data/")
            url, before = by_path.get(rest("src").resolve()), rest("before")
            if url and before.exists():
                name = Path(url).stem
                out[url] = web_copy(before, site, f"{rel}/{Path(url).parent.name}/installed-before-{name}.jpg")
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return out


FRESH = "fresh.json"  # written when a character's fresh set (one-canvas sheet, own expressions) passed the reviewers and gate


def characters(ctx) -> list[Item]:
    """One card per approved character (owner 2026-12-01): every state's portrait to judge, its sheets and the main
    reference to compare, the bible text and canon to read. Shown once every state with a portrait is checked.
    Fresh start (owner 2026-12-22: "remove all the old stuff and just start fresh"): only characters whose fresh set
    passed the studio checks get a card, and old pictures (grey studio portraits, November stills) are not shown."""
    out = []
    for slug, d in sorted(ctx["designs"].items()):
        if d.kind != "character" or d.status != "approved" or not (ctx["design_dir"] / slug / FRESH).exists():
            continue
        wd = ctx["design_dir"] / slug / "wardrobe"
        folders = {s: wd / s for s in states(d) if (wd / s / "portrait.png").exists()}
        sids = {s: checked(slug, s, f) for s, f in folders.items()}
        if not folders or not all(sids.values()) or len(folders) < len(states(d)) - len(new_states(d, wd)):
            continue  # a state mid-batch or unchecked: not ready to judge (a never-drawn outfit waits on `new_outfits`)
        v = ctx.get("images", {})
        if v.get(bible_id(d, slug), {}).get("verdict") == "keep" and all(
                v.get(sids[s], {}).get("verdict") == "keep" or _portrait_redo(v, slug, f) for s, f in folders.items()):
            continue  # nothing new since the owner's last keeps, or only redrawn portraits, which `portraits` cards
        site, rel = ctx["site"], f"cast/{slug}"
        src = {}  # picture url -> its file, to carry keeps over (spec 2026-12-03-review-redo-loop)
        files = []
        for s, f in folders.items():
            files.append(web_copy(f / "portrait.png", site, f"{rel}/{s}/portrait.jpg"))
            src[files[-1]] = f / "portrait.png"
        compare = []
        for s, f in folders.items():
            for n, label in STATE_SHEETS[1:5]:
                if not (f / f"{n}.png").exists():
                    continue
                url = web_copy(f / f"{n}.png", site, f"{rel}/{s}/{n}.jpg")
                src[url] = f / f"{n}.png"
                last, before = last_part(v, url), f / "before" / f"{n}.png"
                if before.exists() and last and last[1]["verdict"] in marks.REDRAW and _changed_since(src[url], last[0]):
                    compare += [{"label": f"{s.capitalize()}: {label} (redrawn for: {_part_words(last[1])})", "url": url, "judge": True},
                                {"label": f"{s.capitalize()}: {label} before", "url": web_copy(before, site, f"{rel}/{s}/before-{n}.jpg")}]
                else:
                    compare.append({"label": f"{s.capitalize()}: {label}", "url": url, "judge": True})
        main = ctx["design_dir"] / slug / "main-reference.png"
        if main.exists():
            compare.append({"label": "Main reference (the truth)", "url": web_copy(main, site, f"{rel}/main-reference.jpg")})
        text = "\n\n".join(t for t in (canon_text(d), bible_text(d)) if t)
        dec = ctx["design_dir"] / "bibles" / f"{slug}-decisions.md"
        if dec.exists():
            text += "\n\nOpen decisions (answer in the Fix note):\n" + dec.read_text()
        out.append(Item(character_id(slug, d, folders, sids), "character", "designs", slug,
                        f"{d.name}: bible and sheets",  # Keep approves the bible, the canon and every state's sheets
                        files, compare, context=text, extra={"labels": [s.capitalize() for s in folders], "carried": _carried(v, src, f"character--{slug}--")}))
        if inst := _installed(ctx["design_dir"], src, site, rel):
            out[-1].extra["installed"] = inst
    return out


def _portrait_redo(images: dict, slug: str, folder: Path) -> bool:
    """A portrait redrawn since the owner last kept this character's card."""
    kept = max((r.get("at") or "" for i, r in images.items() if i.startswith(f"character--{slug}--") and r.get("verdict") == "keep"), default="")
    return (folder / "before" / "portrait.png").exists() and _changed_since(folder / "portrait.png", kept)


def portraits(ctx) -> list[Item]:
    """One card per redrawn portrait, the one before beside it (owner 2026-12-03: a portrait per outfit, one card per
    shot). The id is the outfit's sheet-set id, so a Keep here is the keep `characters` looks for and the owner is not
    asked about the same picture twice. Shown once my full-size check has passed.
    ponytail: assumes only the portrait changed in that outfit; other sheets redrawn with it are compared on this card
    only as the turnaround. Give them their own cards if that ever happens."""
    out, v = [], ctx.get("images", {})
    for slug, d in sorted(ctx["designs"].items()):
        if d.kind != "character" or d.status != "approved":
            continue
        for s in states(d):
            f = ctx["design_dir"] / slug / "wardrobe" / s
            sid = checked(slug, s, f)
            if not sid or not _portrait_redo(v, slug, f):
                continue
            site, rel = ctx["site"], f"cast/{slug}/{s}"
            compare = [{"label": "Portrait before", "url": web_copy(f / "before" / "portrait.png", site, f"{rel}/before-portrait.jpg")},
                       {"label": "Turnaround", "url": web_copy(f / "turnaround.png", site, f"{rel}/turnaround.jpg")}]
            out.append(Item(sid, "sheet-set", "designs", slug, f"{d.name}: {s} portrait, redrawn",
                            [web_copy(f / "portrait.png", site, f"{rel}/portrait.jpg")], compare,
                            context=f"State {s}: {d.wardrobe[s].text}"))
    return out


def still_checks(ctx) -> list[Item]:
    """Each kept library still beside the character's current sheets (cast refresh step 4, owner 2026-12-03: redo only
    the stills that clash). Keep = it still fits; Fix = redo it. The still's own keep in the gallery is untouched."""
    out = []
    for slug, stills in sorted(ctx.get("kept", {}).items()):
        d, site, rel = ctx["designs"][slug], ctx["site"], f"cast/{slug}"
        if getattr(d, "main_reference", ""):  # owner 2026-12-21: its stills are redrawn from the main reference, not checked one by one
            continue
        now = {n: kept_sheet(ctx["design_dir"], slug, n) for n in ("turnaround", "portrait")}
        if not now["turnaround"].exists():
            continue
        for k in {k.name: k for k in reversed(stills)}.values():  # one card per still, whichever folder holds it
            name = k.name.removesuffix("-full.jpg")
            h = hashlib.sha256(k.read_bytes() + now["turnaround"].read_bytes()).hexdigest()[:10]
            compare = [{"label": f"{n.capitalize()} now", "url": web_copy(f, site, f"{rel}/now-{n}.jpg")} for n, f in now.items() if f.exists()]
            # A still already marked redo, fix or reject gets redone whatever the sheets look like: keep that card (and
            # its answer) when the reference sheet changes, so the owner isn't asked twice. A kept still asks again.
            done = next((i for i, r in ctx.get("images", {}).items() if i.startswith(f"still-check--{name}--")
                         and r.get("verdict") in ("redo", "fix", "reject") and not _changed_since(k, r.get("at") or "")), None)
            out.append(Item(done or f"still-check--{name}--{h}", "render", "production", slug,
                            f"{d.name}: kept still beside the new sheets. Keep = it still fits; Redo = make it again",
                            [web_copy(k, site, f"{rel}/kept/{k.stem}.jpg")], compare,
                            context="\n".join(["Identity:", *[f"- {i}" for i in d.identity]])))
    return out


def last_part(images: dict, url: str) -> tuple[str, dict] | None:
    """(answered at, part) of the newest saved answer on this picture, on any card."""
    best = None
    for rec in images.values():
        p = (rec.get("parts") or {}).get(url)
        if p and rec.get("verdict") and (best is None or (rec.get("at") or "") > best[0]):
            best = (rec.get("at") or "", p)
    return best


def _changed_since(path: Path, at: str) -> bool:
    return not at or path.stat().st_mtime > dt.datetime.fromisoformat(at).timestamp()


def _part_words(p: dict) -> str:
    words = "; ".join(w for w in [p.get("note", ""), *(m.get("note", "") for m in p.get("marks", []))] if w)
    return words or ("your Redo" if p.get("verdict") == "redo" else "see the boxes")


def _carried(images: dict, src: dict, card: str = "") -> dict:
    """Pictures last answered Keep whose file hasn't changed since: the new card comes with them already answered.
    A whole-card Keep on an earlier card of the same character (ids starting with `card`; the owner's answers from before
    pictures could be answered one by one) counts for each of its pictures the same way."""
    whole = max((r.get("at") or "" for i, r in images.items()
                 if card and i.startswith(card) and r.get("verdict") == "keep" and not r.get("parts")), default="")
    out = {}
    for url, path in src.items():
        at, verdict = max([(whole, "keep")] + [(a, p["verdict"]) for a, p in [last_part(images, url) or ("", {"verdict": ""})]])
        if at and verdict == "keep" and not _changed_since(path, at):
            out[url] = "keep"
    return out


def carry_identical(items: list, images: dict, sources: dict) -> int:
    """A picture kept on any card is not asked again on a character card that shows the very same file (same sha256).
    Matches across all cards: identical bytes are the same picture, so a different person's picture can't be hidden."""
    hashes: dict[str, str | None] = {}

    def digest(url):
        if url not in hashes:
            try:
                hashes[url] = hashlib.sha256(Path(sources[url]).read_bytes()).hexdigest()
            except (KeyError, OSError):
                hashes[url] = None
        return hashes[url]

    def asked(it):
        return list(it.files) + [c["url"] for c in it.compare if c.get("judge") and c.get("url")]

    kept: dict[str, set] = {}  # sha -> ids of cards where it was kept
    for it in items:
        rec = images.get(it.id) or {}
        parts = rec.get("parts") or {}
        if not rec.get("verdict"):  # drafts are not decisions
            continue
        urls = [u for u, p in parts.items() if p.get("verdict") == "keep"] if parts else (
            asked(it) if rec["verdict"] == "keep" else [])
        for u in urls:
            try:  # the keep was on what the owner saw then: a file regenerated since doesn't count
                fresh = u in sources and not _changed_since(Path(sources[u]), rec.get("at") or "")
            except OSError:
                fresh = False
            if fresh and (h := digest(u)):
                kept.setdefault(h, set()).add(it.id)
    n = 0
    for it in items:
        if it.kind != "character":
            continue
        parts = (images.get(it.id) or {}).get("parts") or {}
        carried = it.extra.setdefault("carried", {})
        for u in asked(it):
            if u in carried or (parts.get(u) or {}).get("verdict") or last_part(images, u):
                continue
            if kept.get(digest(u) or "", set()) - {it.id}:
                carried[u] = "keep"
                n += 1
        # A carried picture is already kept: it is no longer "in use, waiting for you" (installed.json loses its entry
        # only on a Reject), so a rebuilt card does not go back to the In use tab.
        if inst := it.extra.get("installed"):
            for u in carried:
                inst.pop(u, None)
            if not inst:
                del it.extra["installed"]
    return n


def candidates(ctx) -> list[Item]:
    g = ctx["design_dir"] / "gallery"
    if not (g / "rounds.json").exists():
        return []
    out = []
    for slug, rnd in sorted(json.loads((g / "rounds.json").read_text()).items()):
        if getattr(ctx.get("designs", {}).get(slug), "main_reference", ""):  # the owner already picked the main reference
            continue
        ns = sorted(int(p.stem.split("-c")[1]) for p in (g / "img" / slug).glob(f"r{rnd}-c*.jpg")
                    if p.stem.split("-c")[1].isdigit())
        if ns:
            out.append(Item(f"pick--{slug}--r{rnd}", "pick", "designs", slug, f"{slug}: pick a design (round {rnd})",
                            [f"/designs/img/{slug}/r{rnd}-c{n}.jpg" for n in ns], choices=("pick", "reroll", "skip"),
                            extra={"slug": slug, "round": rnd, "n": ns}))
    return out


def world(ctx) -> list[Item]:
    path = ctx.get("world_ids")
    if not path or not Path(path).exists():
        return []
    return [Item(i, "render", "production", "world", i.replace("-", " "), [f"/world/{i}.jpg"],
                 compare=[{"label": "Full size", "url": f"/world/{i}-full.jpg"}])
            for i in json.loads(Path(path).read_text())]


def takes(ctx) -> list[Item]:
    path = ctx["shorts_site"] / "shorts.json"
    if not path.exists():
        return []
    out = []
    for e in json.loads(path.read_text()):
        for shot in e.get("shots", []):
            for t in shot.get("takes", []):
                out.append(Item(t["image_id"], "take", "production", e["slug"], f"{e.get('title', e['slug'])} {shot['id']} {t['id']}",
                                [f"/shorts/{t['src']}"], context=t.get("note", "")))
    return out


def wallpapers(ctx) -> list[Item]:
    path = ctx["shorts_site"] / "loops" / "loops.json"
    if not path.exists():
        return []
    return [Item(w["id"], "wallpaper", "finished", "wallpapers", w["title"], [f"/shorts/loops/{w['file']}"],
                 context=w.get("note", "")) for w in json.loads(path.read_text())["wallpapers"]]


def _shorts(ctx):
    from tools.shorts import SHORTS_DIR
    from tools.shorts.model import load_short
    root = Path(ctx.get("shorts_dir") or SHORTS_DIR)
    return [load_short(p.parent) for p in sorted(root.glob("*/short.toml"))]


def plates(ctx) -> list[Item]:
    from tools.shorts import plates as pl
    out, seen = [], set()
    for short in _shorts(ctx):
        catalogue = pl.load_plates(short.place, ctx.get("plates_root"))
        base = ctx["design_dir"] / short.place
        for shot in short.shots:
            plate = catalogue.get(shot.plate)
            if plate is None or (short.place, plate.name) in seen:
                continue
            seen.add((short.place, plate.name))
            chosen = pl.plate_path(ctx["design_dir"], short.place, plate)
            srcs = [chosen] if chosen.exists() else sorted((base / "plates").glob(f"{plate.name}-c*.png"))
            if not srcs:
                continue
            rel = f"plates/{short.place}"
            files = [web_copy(f, ctx["site"], f"{rel}/{f.stem}.jpg") for f in srcs]
            compare = ([{"label": "Approved room", "url": web_copy(base / "play.png", ctx["site"], f"{rel}/play.jpg")}]
                       if (base / "play.png").exists() else [])
            picked = chosen.exists()
            out.append(Item(pl.plate_id(short.place, plate.name, chosen), "plate", "pre-production", short.place,
                            f"{short.place}: plate {plate.name}", files, compare,
                            context=plate.view if picked else f"{PICK_FIRST}\n{plate.view}", **({} if picked else {"choices": ()})))
    return out


def scenes(ctx) -> list[Item]:
    from tools.shorts.approve import scene_fp
    from tools.shorts.model import scene_text
    out = []
    for s in _shorts(ctx):
        if s.scene is None:
            continue
        play = ctx["design_dir"] / s.place / "play.png"
        files = [web_copy(play, ctx["site"], f"plates/{s.place}/play.jpg")] if play.exists() else []
        context = "\n".join([scene_text(s)] + [f"Wardrobe {k}: {v}" for k, v in sorted(s.wardrobe.items())]
                            + [f"Blocking {k}: {v}" for k, v in sorted(s.blocking.items())])
        out.append(Item(f"plan--{s.slug}--scene--{scene_fp(s)}", "scene", "pre-production", s.slug,
                        f"{s.title}: scene", files, context=context))
    return out


def keyframes(ctx) -> list[Item]:
    from tools.shorts import approve
    from tools.shorts import keyframes as kf
    from tools.shorts import plates as pl
    out = []
    for short in _shorts(ctx):
        work = ctx["design_dir"] / "shorts" / short.slug
        catalogue = pl.load_plates(short.place, ctx.get("plates_root"))
        for shot in short.shots:
            for which in kf.needed(shot):
                chosen = kf.chosen_path(work, shot.id, which)
                srcs = [chosen] if chosen.exists() else sorted((work / "shots" / shot.id / "keyframes").glob(f"{which}-c*.png"))[:6]
                if not srcs:
                    continue
                rel = f"keyframes/{short.slug}/{shot.id.lower()}"
                files = [web_copy(f, ctx["site"], f"{rel}/{f.stem}.jpg") for f in srcs]
                compare = []
                for cid in shot.frame:
                    if cid not in short.cast:
                        continue
                    folder = ctx["design_dir"] / short.cast[cid]
                    turn = folder / "shorts" / "turnaround.png"
                    for label, f in ((f"{cid} turnaround", turn if turn.exists() else kept_sheet(ctx["design_dir"], short.cast[cid])),
                                     (f"{cid} portrait", kept_sheet(ctx["design_dir"], short.cast[cid], "portrait"))):
                        if f.exists():
                            compare.append({"label": label, "url": web_copy(f, ctx["site"], f"{rel}/{cid}-{f.stem}.jpg")})
                if shot.plate in catalogue:
                    plate = pl.plate_path(ctx["design_dir"], short.place, catalogue[shot.plate])
                    if plate.exists():
                        compare.append({"label": "Plate", "url": web_copy(plate, ctx["site"], f"{rel}/plate.jpg")})
                guide = work / "shots" / shot.id / "guide" / f"{which}.png"
                if guide.exists():
                    compare.append({"label": "Grey-box", "url": web_copy(guide, ctx["site"], f"{rel}/{which}-greybox.jpg")})
                moves = shot.at_start if which == "start" else shot.at_end
                context = "\n".join([f"Frame {k}: {v}" for k, v in sorted(shot.frame.items())]
                                    + [f"At {which} {k}: {v}" for k, v in sorted(moves.items())]
                                    + [f"Props {k}: {v}" for k, v in sorted(shot.props.items())]
                                    + [f"Wardrobe {k}: {v}" for k, v in sorted(short.wardrobe.items())])
                if not chosen.exists():
                    context = f"{PICK_FIRST}\n{context}"
                out.append(Item(approve.keyframe_id(short.slug, shot.id, which, chosen), "keyframe", "pre-production", short.slug,
                                f"{short.title}: {shot.id} {which} keyframe", files, compare, context=context,
                                **({} if chosen.exists() else {"choices": ()})))
    return out


def boards(ctx) -> list[Item]:
    """One approvable item per shot draft board (board-start.png, plus board-end.png when present); compare = the plate."""
    from tools.shorts import approve
    from tools.shorts import plates as pl
    out = []
    for short in _shorts(ctx):
        work = ctx["design_dir"] / "shorts" / short.slug
        catalogue = pl.load_plates(short.place, ctx.get("plates_root"))
        for shot in short.shots:
            start = work / "shots" / shot.id / "board-start.png"
            if not start.exists():
                continue
            rel = f"boards/{short.slug}/{shot.id.lower()}"
            files = [web_copy(f, ctx["site"], f"{rel}/{f.stem}.jpg") for f in (start, start.with_name("board-end.png")) if f.exists()]
            compare = []
            if shot.plate in catalogue:
                plate = pl.plate_path(ctx["design_dir"], short.place, catalogue[shot.plate])
                if plate.exists():
                    compare.append({"label": "Plate", "url": web_copy(plate, ctx["site"], f"{rel}/plate.jpg")})
            context = "\n".join([shot.summary] + [f"Frame {k}: {v}" for k, v in sorted(shot.frame.items())])
            out.append(Item(approve.board_id(short.slug, shot.id, start), "board", "pre-production", short.slug,
                            f"{short.title}: {shot.id} draft board", files, compare, context=context))
    return out


def _step(folder: Path) -> str | None:
    f = folder / "step"
    step = f.read_text().strip() if f.exists() else ""
    return step if step in ("rough", "finished") else None


def _versus(folder: Path, d: dict) -> str | None:
    """A `versus` file makes the card a side-by-side comparison: it names the compare shown beside the main picture
    by part of its label (empty = the first compare)."""
    f = folder / "versus"
    if not f.exists():
        return None
    want = f.read_text().strip().lower()
    return next((c["label"] for c in d.get("compare", []) if want in c["label"].lower()), None)


def _file_label(name: str) -> str:
    """What the owner sees on each take (2026-11-29: "i do not know which image is which seed"). anime-7 / anime-11-7 ->
    "Seed 7" (the anime seed; 11 is the photo it was painted over); anything else -> its name in words."""
    stem = Path(name).stem
    if m := re.fullmatch(r"anime-(?:\d+-)?(\d+)", stem):
        return f"Seed {m[1]}"
    return re.sub(r"[-_]+", " ", stem).capitalize()


def _panels(v) -> dict | None:
    """layout.json value for one picture -> {"dir": "rows"|"cols", "parts": [[age, size], ...]}, age old/new/ref, size a
    relative width or height. "old-top" and "old-left" are two equal halves. Anything else -> None (no tags)."""
    if v in ("old-top", "old-left"):
        return {"dir": "rows" if v == "old-top" else "cols", "parts": [["old", 1.0], ["new", 1.0]]}
    try:
        parts = [[a, float(s)] for a, s in v["parts"]]
        ok = v["dir"] in ("rows", "cols") and len(parts) >= 2 and all(a in ("old", "new", "ref") and s > 0 for a, s in parts)
        return {"dir": v["dir"], "parts": parts} if ok else None
    except (TypeError, KeyError, ValueError):
        return None


def _names(folder: Path) -> dict:
    """labels.json {file: words}: what each picture is, in plain words, for files and compare pictures alike (owner
    2026-12-08: "i want to clearly know what i am deciding"); outside the manifest so a clearer name keeps the card id."""
    try:
        d = json.loads((folder / "labels.json").read_text())
    except (OSError, ValueError):
        return {}
    return {k: v.strip() for k, v in d.items() if isinstance(v, str) and v.strip()} if isinstance(d, dict) else {}


SEVERE = ("identity", "learned")  # tools.review_panel.HOLDING


def reviewers(folder: Path, files: list[str]) -> list[dict]:
    """Every reviewer who looked at this card (owner 2026-12-22: "does it also show the other reviewers' opinions"): the
    blind panel (review/panel/<card>.json), the NUC folded into one "Second opinion", and the measuring tool (checks.json
    notes, checklist fails). [{id, name, verdict: pass|note|problem, issues: [{at: file index, what, where, severity}]}],
    in Staff order. Problem = an identity or learned issue; note = cosmetic only; pass = nothing found."""
    from tools.review.staff import STAFF
    stems = {Path(f).stem: i for i, f in enumerate(files)}
    names = {f: i for i, f in enumerate(Path(x).name for x in files)}
    found: dict[str, list[dict]] = {}
    panel = _json(folder.parent.parent / "panel" / f"{folder.name}.json")
    for who, e in (panel.items() if isinstance(panel, dict) else []):
        answer = e.get("answer", e) if isinstance(e, dict) else {}
        rows = found.setdefault("nuc" if who.startswith("nuc-") else who, [])
        for view, a in (answer.items() if isinstance(answer, dict) else []):
            for i in (a.get("issues") or []) if isinstance(a, dict) else []:
                rows.append({"at": stems.get(view, -1), "what": i.get("what", ""), "where": i.get("where", ""),
                             "severity": i.get("severity", "cosmetic")})
    ck = _json(folder / "checks.json")
    if isinstance(ck, dict) and any(isinstance(v, dict) and (v.get("notes") or v.get("parts")) for v in ck.values()):
        rows = found.setdefault("measure", [])
        for f, e in ck.items():
            for n in (e.get("notes") or []) + (e.get("parts") or []) if isinstance(e, dict) else []:
                rows.append({"at": names.get(Path(f).name, -1), "what": n, "where": "", "severity": "learned" if n in (e.get("parts") or []) else "cosmetic"})
    out = []
    for mid, name, *_ in STAFF:
        if mid in found:
            rows = found[mid]
            verdict = "problem" if any(r["severity"] in SEVERE for r in rows) else "note" if rows else "pass"
            out.append({"id": mid, "name": name if mid != "nuc" else "Second opinion", "verdict": verdict, "issues": rows})
    return out


def _extra(folder: Path, d: dict) -> dict:
    names = _names(folder)
    out = {"step": _step(folder), "versus": _versus(folder, d), "labels": [names.get(f) or _file_label(f) for f in d["files"]]}
    pick = (folder / "pick").read_text().strip() if (folder / "pick").exists() else ""
    lk = json.loads((folder / "likeness.json").read_text()) if (folder / "likeness.json").exists() else {}
    if any(Path(f).name in lk for f in d["files"]):  # face-match score per take, from tools.image_gate --card (owner 2026-11-30)
        out["likeness"] = [lk.get(Path(f).name) for f in d["files"]]
    ft = json.loads((folder / "features.json").read_text()) if (folder / "features.json").exists() else {}
    if any(Path(f).name in ft for f in d["files"]):  # identity marks yes/no per take, from tools.feature_check (hero_card --features)
        out["features"] = [ft.get(Path(f).name, {}).get("checks") for f in d["files"]]
    lay = json.loads((folder / "layout.json").read_text()) if (folder / "layout.json").exists() else {}
    if any(Path(f).name in lay for f in d["files"]):  # old and new in one picture: which panel is which (owner 2026-12-06)
        out["layout"] = [_panels(lay.get(Path(f).name)) for f in d["files"]]
    if lay.get("choice") is True:  # one or the other: Keep on my pick alone is the answer I suggested (agreement.py)
        out["choice"] = True
    if lay.get("swap") in ("done", "on-keep"):  # the new one is already in use (Reject puts the old back), or Keep puts it in use
        out["swap"] = lay["swap"]
    ck = json.loads((folder / "checks.json").read_text()) if (folder / "checks.json").exists() else {}
    if any(Path(f).name in ck for f in d["files"]):  # automatic clip checks per picture, from tools.review.clip_check
        out["checks"] = [list(dict.fromkeys(ck[Path(f).name].get("notes", []) + ck[Path(f).name].get("panel", [])))
                         if Path(f).name in ck else None for f in d["files"]]  # measured checks, then the review panel's notes
    if rv := reviewers(folder, d["files"]):  # who checked this card and what each found (the card's Reviewers row)
        out["reviewers"] = rv
    cl = _json(folder / "checklist.json")
    if isinstance(cl, dict) and cl.get("rows"):  # item-by-item part checks, rows x views (tools.part_check)
        out["checklist"] = cl
    if (folder / "select").exists():  # choose the ones you like: an untouched picture counts as Reject (owner 2026-12-19)
        out["select"] = True
    if (folder / "judge").exists():  # one plain sentence: what this card asks (owner 2026-12-08: "what exactly am i judging")
        out["judge"] = (folder / "judge").read_text().strip()
    nx = json.loads((folder / "next.json").read_text()) if (folder / "next.json").exists() else {}
    if isinstance(nx, dict):  # {"keep", "fix", "redo", "reject"}: what happens after each answer, shown at the buttons
        out["next"] = {k: v.strip() for k, v in nx.items() if k in ("keep", "fix", "redo", "reject") and isinstance(v, str) and v.strip()}
    if pick in d["files"]:  # the take I think is best (owner 2026-11-29: "include a tag that states what seed you think is best")
        out["pick"] = d["files"].index(pick)
    return {k: v for k, v in out.items() if v or k == "pick"}


GATE_FAILS = ("wrong side", "missing", "colour off", "extra")  # tools.part_check.FAILS: kept here so the build needs no cv2


def held(folder: Path) -> list[str]:
    """Why this card must not reach the owner yet (spec 2026-12-22-studio-departments): a failing measured part check
    (checklist.json) or an open identity/learned panel note (checks.json "panel", which holds only those). A `question`
    file beside the manifest releases it: the card then asks the owner about that flag on purpose."""
    if (folder / "question").exists():
        return []
    out = []
    cl = _json(folder / "checklist.json")
    for row in cl.get("rows", []) if isinstance(cl, dict) else []:
        out += [f"{v}: {row.get('item')}: {c}" for v, c in zip(cl.get("views", []), row.get("cells", [])) if c in GATE_FAILS]
    ck = _json(folder / "checks.json")
    for f, e in (ck.items() if isinstance(ck, dict) else []):
        out += [f"{Path(f).stem}: {n}" for n in (e.get("panel") or []) if isinstance(e, dict)]
    return out


def _json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def experiments(ctx) -> list[Item]:
    """Method tests the owner decides on: design-data/review/experiments/<name>/manifest.json
    {"title", "context", "files": [png...], "compare": [{"label", "file"}]}, file paths relative to that folder.
    Optional `judge` (one sentence: what the owner is judging) and `next.json` ({"keep"|"fix"|"redo"|"reject": what happens next})
    beside it, shown at the answer buttons; like `step`, outside the manifest so the card id stays.
    Optional `step`, `versus` and `layout.json` (a picture holding old and new: {file: panels, "swap": ...}, see _panels) beside it.
    Optional `checks.json` ({file: {"notes": [...]}}, from python -m tools.review.clip_check) puts automatic clip checks on the card.
    Optional `checklist.json` (tools.part_check) shows the part grid. An unanswered card is held back while `held` finds
    a problem; build lists those in ctx["held"].
    The `step` file ("rough" or "finished") labels stills so the owner sees which is which
    (2026-11-29); it lives outside the manifest because the card id hashes the manifest and a new id drops the verdict."""
    out = []
    for m in sorted((ctx["design_dir"] / "review" / "experiments").glob("*/manifest.json")):
        d, folder = json.loads(m.read_text()), m.parent
        rel = f"experiments/{folder.name}"
        files = [web_copy(folder / f, ctx["site"], f"{rel}/{Path(f).stem}.jpg") for f in d["files"]]
        names = _names(folder)
        compare = [{"label": names.get(c["file"]) or c["label"], "url": web_copy(folder / c["file"], ctx["site"], f"{rel}/cmp-{Path(c['file']).stem}.jpg")}
                   for c in d.get("compare", [])]
        digest = hashlib.sha1(m.read_bytes()).hexdigest()[:10]
        cid = f"test--{folder.name}--{digest}"
        if cid not in (ctx.get("images") or {}) and (why := held(folder)):  # an answered card always stays
            ctx.setdefault("held", {})[folder.name] = why
            continue
        out.append(Item(cid, "test", "pre-production", folder.name, d["title"], files, compare,
                        context=d.get("context", ""),
                        extra=_extra(folder, d)))
    return out


def plans(ctx) -> list[Item]:
    """One item per shot plan that is ready to approve: its only pre-flight problems are approvals still pending."""
    from tools.shorts import __main__ as cli
    from tools.shorts import sheet
    from tools.shorts.backends import fal
    out = []
    images = ctx.get("images") or {}
    for short in _shorts(ctx):
        if not short.model or short.model not in fal.MODELS:
            continue
        work = ctx["design_dir"] / "shorts" / short.slug
        pre = {shot.id: cli._preflight(short, shot, fal.shot_model(shot, short.model), ctx["designs"], images,
                                           ctx["design_dir"], ctx.get("plates_root")) for shot in short.shots}
        data = sheet.collect(short, ctx["designs"], ctx["design_dir"], work, short.model, pre, cli._approvals(work, images),
                              ctx.get("plates_root"))
        for row in data["shots"]:
            if any("not approved" not in p for p in row["problems"]):
                continue
            sd = work / "shots" / row["id"]
            src = next((f for f in (sd / "keyframe-start.png", sd / "preview" / "start.png") if f.exists()), None)
            files = [web_copy(src, ctx["site"], f"plans/{short.slug}/{row['id'].lower()}.jpg")] if src else []
            end = sd / "board-end.png"
            if end.exists():
                files.append(web_copy(end, ctx["site"], f"plans/{short.slug}/{row['id'].lower()}-end.jpg"))
            context = "\n".join([f"Model: {row['model']}", f"Cost: about ${row['cost']:.2f}", *[f"Waiting on: {p}" for p in row["problems"]],
                                 "Prompt:", row["prompt"]])
            out.append(Item(row["image_id"], "plan", "pre-production", short.slug, f"{short.title}: {row['id']} plan", files, context=context))
    return out


def cuts(ctx) -> list[Item]:
    from tools.shorts import sheet
    out = []
    for short in _shorts(ctx):
        f = sheet.cut_file(ctx["design_dir"] / "shorts" / short.slug)
        if f:
            dst = ctx["site"] / "media" / "cuts" / short.slug / f.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or (dst.stat().st_size, dst.stat().st_mtime_ns) != (f.stat().st_size, f.stat().st_mtime_ns):
                shutil.copy2(f, dst)  # a video: web_copy makes JPEGs; copy2 keeps mtime so the next run skips it
            out.append(Item(sheet.cut_id(short.slug, f), "cut", "finished", short.slug, f"{short.title}: cut",
                            [f"/review/media/cuts/{short.slug}/{f.name}"]))
    return out


def films(ctx) -> list[Item]:
    """One wall item per film; the id hashes the film TOML, every scene's shot TOMLs and the board pngs."""
    import hashlib

    from tools.shorts import SHORTS_DIR
    from tools.shorts import film as film_mod
    from tools.shorts.model import load_short
    root = Path(ctx.get("shorts_dir") or SHORTS_DIR)
    fdir = Path(ctx.get("films_dir") or film_mod.default_dir())
    out = []
    for path in sorted(fdir.glob("*.toml")):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", path.stem):
            print(f"films: skipping {path.name}: bad slug", file=sys.stderr)
            continue
        try:
            f = film_mod.load_film(path.stem, fdir, root)
            h = hashlib.sha256(path.read_bytes())
            pngs, lines = [], []
            for scene in f.scenes:
                short = load_short(root / scene)
                lines.append(f"Scene {scene}: {short.title} ({short.scene.time if short.scene else ''}, {short.place})")
                for tf in sorted((root / scene / "shots").glob("*.toml")):
                    h.update(tf.read_bytes())
                for sh in short.shots:
                    lines.append(f"  {sh.id} {sh.size} {sh.move or 'static'} {sh.duration:g} s: {sh.action or sh.summary}")
                    for which in ("start", "end"):
                        png = ctx["design_dir"] / "shorts" / scene / "shots" / sh.id / f"board-{which}.png"
                        if png.exists():
                            h.update(png.read_bytes())
                            pngs.append((f"{scene}-{sh.id}-{which}", png))
            files = [web_copy(png, ctx["site"], f"films/{f.slug}/{name}.jpg", 800) for name, png in pngs[:12]]
            out.append(Item(f"film--{f.slug}--{h.hexdigest()[:10]}", "wall", "pre-production", f.slug, f"{f.title}: film wall", files,
                            context="\n".join([f.logline, f"Mood: {f.mood}", *lines])))
        except (ValueError, KeyError, OSError) as e:  # TOMLDecodeError is a ValueError
            print(f"films: skipping {path.stem}: {e}", file=sys.stderr)
    return out


# bibles and sheet_sets are superseded by characters (one card per character change, owner 2026-12-01)
def lore_id(name: str, fact: str) -> str:
    return "lore--" + hashlib.sha1(f"{name.lower()}\n{fact}".encode()).hexdigest()[:10]


def lore(ctx) -> list[Item]:
    """One card per thing the table made up in play (narrator/lore.py; spec 2026-12-01-proposed-canon-lorebook).
    Keep: tools/apply_lore.py adds it to the world bible for every game. Reject: it stays in its own session."""
    from narrator.world import _normalize, kuroshio
    folder = ctx.get("sessions_dir")
    if not folder or not Path(folder).is_dir():
        return []
    w = kuroshio()
    known = {_normalize(k) for e in w.districts + w.places + w.factions + w.npcs + w.lore for k in (e.name, *e.aliases)}
    out, seen = [], set()
    for path in sorted(Path(folder).glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        for f in data.get("proposed_facts", []):
            name = f.get("name", "")
            if not name or _normalize(name) in known or _normalize(name) in seen:
                continue
            seen.add(_normalize(name))
            line = f'\n\nWhere it came from: "{f["source_line"]}"' if f.get("source_line") else ""
            out.append(Item(lore_id(name, f["fact"]), "lore", "pre-production", "world", f"New lore: {name}", [],
                            context=f"{name}: {f['fact']}\n\nMade up in play: session {data.get('session_id', path.stem)}, "
                                    f"turn {f.get('turn', '?')}.{line}\n\nKeep: it becomes part of the world for every game. "
                                    "Reject: it stays in that session only. Fix: say what to change in the note."))
    return out


def train_id(run: str, f: dict) -> str:
    return "train--" + hashlib.sha1(f"{run}\n{f['unit']['id']}\n{f.get('before', '')}".encode()).hexdigest()[:10]


def train_signature(f: dict) -> str:
    """What makes two findings 'the same problem' across runs: the shot and the proposed words for pictures, the
    kind and the first problem for games (session turn ids change from run to run)."""
    if f["kind"] in ("outfit", "hands"):
        return f"{f['unit']['id']}|{','.join(f.get('proposal') or f['flags'])}"
    return f"{f['kind']}|{f['flags'][0][:200]}|{f.get('action', '')[:80]}"


def train_findings(design_dir: Path) -> list[tuple[str, dict, Path]]:
    """(card id, finding, run folder) for every Train finding on disk."""
    out: dict[str, tuple[str, dict, Path]] = {}
    for log in sorted((design_dir / "train").glob("*/log.jsonl")):
        for r in map(json.loads, log.read_text().splitlines()):
            if r.get("finding"):  # a unit rerun after a crash logs twice: the last one wins
                fid = train_id(log.parent.name, r["finding"])
                out[fid] = (fid, r["finding"], log.parent)
    return list(out.values())


def train(ctx) -> list[Item]:
    """Train findings (tools/train, spec 2026-12-01-train-practice-runs): at most 10 per run, worst first.
    Keep: the proposed negative words go into the character's design (applied by Claude for now). Reject: the run
    remembers it and stops proposing it. Fix: say what's really wrong."""
    out = []
    suppressed = ctx["design_dir"] / "train" / "suppress.json"
    skip = set(json.loads(suppressed.read_text())) if suppressed.exists() else set()
    by_run: dict[Path, list] = {}
    for fid, f, run in train_findings(ctx["design_dir"]):
        by_run.setdefault(run, []).append((fid, f))
    for run, found in by_run.items():
        found = [(fid, f) for fid, f in found if train_signature(f) not in skip]
        for fid, f in sorted(found, key=lambda x: -len(x[1]["flags"]))[:10]:
            u = f["unit"]
            rel = f"train/{run.name}"
            name = getattr(ctx.get("designs", {}).get(u.get("character")), "name", u.get("character"))
            shot = f"{name}, {u.get('state')}, {u.get('label', '').lower()}"
            if f["kind"] in ("game", "contradiction"):
                what = "a crash or an impossible state" if f["kind"] == "game" else "a contradiction"
                steps = "\n".join(f"{n}. {a}" for n, a in enumerate(f.get("actions", []), 1))
                said = f"\n\nLast narration: {f['narration']}" if f.get("narration") else ""
                out.append(Item(fid, "train", "pre-production", "game", f"From Train: {u['persona']} found {what}", [],
                                context=f"Practice game, area: {f['area']}, persona: {u['persona']}.\n\nProblem: "
                                        f"{'; '.join(f['flags'])}{said}\n\nThe player's moves:\n{steps}\n\n"
                                        "Keep: it needs fixing (it goes to the Train fixes queue for a Claude session). "
                                        "Reject: false alarm, the run stops raising it. Fix: say what's really wrong."))
                continue
            if f["kind"] == "hands":
                files = [web_copy(run / f["before"], ctx["site"], f"{rel}/{Path(f['before']).stem}.jpg")]
                out.append(Item(fid, "train", "pre-production", u["character"], f"From Train: {shot}: extra hands", files,
                                context=f"Practice render of {shot} drew too many hands ({'; '.join(f['flags'])}). "
                                        "Keep: noted as a known weak shot. Reject: false alarm."))
                continue
            files = [web_copy(run / f["after"], ctx["site"], f"{rel}/{Path(f['after']).stem}.jpg")]
            compare = [{"label": "Before (as the design renders now)",
                        "url": web_copy(run / f["before"], ctx["site"], f"{rel}/{Path(f['before']).stem}.jpg")}]
            result = "the check is clean after it" if f["fixed"] else f"still flagged after it: {'; '.join(f['after_flags'])}"
            out.append(Item(fid, "train", "pre-production", u["character"], f"From Train: {shot}: outfit drift", files,
                            compare, context=f"Practice render of {shot}. The outfit check found: {'; '.join(f['flags'])}. "
                                             f"Tried adding to the negative: {', '.join(f['proposal'])} (same seed); "
                                             f"{result}.\n\nKeep: add those words to the design. Reject: leave the design "
                                             "as it is. Fix: say what's really off."))
    return out


PROPOSED_NPCS = Path("narrator/worlds/proposed_npcs.toml")


def npc_id(name: str, card: str) -> str:
    return "npc--" + hashlib.sha1(f"{name}\n{card}".encode()).hexdigest()[:10]


def npc_proposals(ctx) -> list[Item]:
    """Cast members proposed as world NPCs (asset audit 2026-12-01: designed and drawn, but the narrator never met
    them). Keep: tools/apply_npcs.py adds the entry to kuroshio.toml so they turn up in play. Reject: they stay studio
    only. Fix: say what to change. Entries already in the world are not carded again."""
    import tomllib
    from narrator.world import _normalize, kuroshio
    path = Path(ctx.get("proposed_npcs") or PROPOSED_NPCS)
    if not path.exists():
        return []
    known = {_normalize(n.name) for n in kuroshio().npcs}
    out = []
    for e in tomllib.loads(path.read_text()).get("npc", []):
        if _normalize(e["name"]) in known:
            continue
        slug = _normalize(e["name"]).replace(" ", "-")
        portraits = sorted((ctx["design_dir"] / slug / "wardrobe").glob("*/portrait.png"))
        if not portraits:  # only cast members drawn in this design folder
            continue
        files = [web_copy(portraits[0], ctx["site"], f"npc/{slug}.jpg")]
        aka = f" (also: {', '.join(e.get('aliases', []))})" if e.get("aliases") else ""
        out.append(Item(npc_id(e["name"], e["card"]), "lore", "pre-production", "world", f"New in the game: {e['name']}",
                        files, context=f"{e['card']}\n\nLives in: {e.get('home', '?')}{aka}.\n\nKeep: the narrator can "
                                       "bring them into play from now on. Reject: they stay in the studio only. Fix: say "
                                       "what to change in the note."))
    return out


def music(ctx) -> list[Item]:
    """Music takes (plan 2026-12-02-music-first-run.md): one card per mastered take. The preview is the loop body
    played twice, so the seam sits in the middle; a gap or click there is the thing to listen for."""
    out = []
    for info_path in sorted((ctx["design_dir"] / "music" / "master").glob("*/*.json")):
        take, folder = info_path.stem, info_path.parent
        info = json.loads(info_path.read_text())
        raw = ctx["design_dir"] / "music" / "raw" / f"{take}.json"
        s = json.loads(raw.read_text()) if raw.exists() else {}
        cid = "music--" + take + "--" + hashlib.sha1(info_path.read_bytes()).hexdigest()[:10]
        seam = info["seam"]
        text = (f"{s.get('caption', '')}\n\n{s.get('bpm')} BPM, {s.get('key')}, seed {s.get('seed')}, shift {s.get('shift')}, "
                f"planner {'on' if s.get('plan') else 'off'}, took {s.get('seconds_taken')} s with the 45 s GPU rest.\n"
                f"Loop {info['loop_seconds']} s at {info['lufs']} LUFS. Seam: {seam['db']} dB step, jump {seam['jump']} vs "
                f"slope {seam['local']} ({'clean' if seam['ok'] else 'NOT clean'}{', crossfaded' if info['crossfaded'] else ''}).")
        out.append(Item(cid, "music", "pre-production", "music", f"Music: {s.get('mood', take)} ({take})",
                        [web_copy(folder / "preview.mp3", ctx["site"], f"music/{take}/preview.mp3")], context=text))
    return out


ALL = [sheets, characters, portraits, still_checks, new_outfits, canon, candidates, lore, world, takes, wallpapers, plates, scenes, keyframes, boards, experiments, plans, cuts, films, train, npc_proposals, music]
