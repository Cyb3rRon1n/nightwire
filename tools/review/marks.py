"""The owner's per-picture fixes (spec 2026-12-03-review-per-picture-marks) as boxes in source pixels: what
`tools/fix_area.py --shape` repaints and what `lora_data.py` leaves out. A fix or reject with no box marks the whole picture.

    python -m tools.review marks [--card ID]
"""
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


REDRAW = ("fix", "redo", "reject")  # picture answers that ask for new work (redo = draw it again from scratch)


@dataclass
class Mark:
    card: str
    url: str
    source: Path | None             # the PNG the page copy came from; None when sources.json doesn't know the URL
    verdict: str                    # fix | redo | reject
    note: str                       # the picture's own note
    box: tuple[int, int, int, int] | None  # x0, y0, x1, y1 in source pixels; None without a source
    box_note: str = ""


def fix_marks(store: dict, sources: dict) -> list[Mark]:
    out = []
    for card, rec in sorted(store.items()):
        if not rec.get("verdict"):  # a draft: the owner is still answering
            continue
        for url, p in (rec.get("parts") or {}).items():
            if p.get("verdict") not in REDRAW:
                continue
            src = Path(sources[url]) if url in sources else None
            if src and src.exists() and _redrawn_since(src, rec.get("at")):
                continue  # the sheet was redrawn after the answer: the box points at a picture that's gone
            size = _size(src)
            boxes = p.get("marks") or [{"x": 0, "y": 0, "w": 1, "h": 1, "note": ""}]
            for b in boxes:
                px = None
                if size:
                    w, h = size
                    px = (round(b["x"] * w), round(b["y"] * h), round((b["x"] + b["w"]) * w), round((b["y"] + b["h"]) * h))
                out.append(Mark(card, url, src, p["verdict"], p.get("note", ""), px, b.get("note", "")))
    return out


def _size(src: Path | None) -> tuple[int, int] | None:
    """Pixel size of an image source; None for a video or music take (answers, no boxes) or a missing file."""
    try:
        with Image.open(src) as im:
            return im.size
    except (OSError, TypeError, AttributeError):  # PIL's UnidentifiedImageError is an OSError
        return None


def _redrawn_since(src: Path, at: str | None) -> bool:
    if not at:
        return False
    return src.stat().st_mtime > dt.datetime.fromisoformat(at).timestamp()


def boxes_by_source(ms: list[Mark]) -> dict[Path, list[tuple]]:
    """{source PNG: [(x0, y0, x1, y1, note), ...]} for every mark that found its file."""
    out: dict[Path, list[tuple]] = {}
    for m in ms:
        if m.source and m.box:
            out.setdefault(m.source, []).append((*m.box, m.box_note or m.note))
    return out


def shape(box: tuple) -> str:
    x0, y0, x1, y1 = box[:4]
    return f"{x0},{y0} {x1},{y0} {x1},{y1} {x0},{y1}"


def report(ms: list[Mark]) -> str:
    lines, last = [], None
    for m in ms:
        if (m.card, m.url) != last:
            last = (m.card, m.url)
            lines += ["", f"{m.card}", f"  {m.source or m.url + '  (source unknown: card built before sources.json)'}",
                      f"  {m.verdict}" + (f": {m.note}" if m.note else "")]
        if m.box:
            lines.append(f"    [{m.box_note or '-'}] --shape {shape(m.box)}")
        elif m.box_note:
            lines.append(f"    [{m.box_note}]")
    return "\n".join(lines).strip() or "no fixes marked"


def fix_list(store: dict, sources: dict, titles: dict, projects: dict[str, str] | None = None,
             settled: dict[str, str] | None = None) -> list[dict]:
    """Every per-picture fix or reject on a saved card, newest first, for the studio home's Fixes panel (spec
    2026-12-03-review-redo-loop). The page compares `changed` (the source file's time) and newer answers with `at`.
    settled (review/settled.json): {card with the fix: card where the owner kept the corrected picture}, for a correction
    shown as a new file on a new card. It counts only while that card holds a saved keep no older than the fix."""
    def current(url):  # the outfit's file a picture stands for: a "before" copy counts as the file it was copied from
        return sources[url].replace("/before/", "/") if url in sources else None
    kept = {}  # current file -> times it was kept as a picture on a saved card
    for rec in store.values():
        for url, p in (rec.get("parts") or {}).items():
            if rec.get("verdict") and p.get("verdict") == "keep" and current(url):
                kept.setdefault(current(url), []).append(rec.get("at") or "")
    out = []
    for card, rec in store.items():
        if not rec.get("verdict"):
            continue
        for url, p in (rec.get("parts") or {}).items():
            if p.get("verdict") not in REDRAW:
                continue
            # Superseded (owner 2026-12-07): the same picture was kept on a later card, so there is nothing left to check.
            # ponytail: any later keep counts, even of a version the file has since replaced; per-version needs file hashes.
            later = [t for t in kept.get(current(url), []) if t > (rec.get("at") or "")]
            end = store.get((settled or {}).get(card)) or {}
            if end.get("verdict") and (end.get("at") or "") >= (rec.get("at") or "") and (
                    end["verdict"] == "keep" or any(q.get("verdict") == "keep" for q in (end.get("parts") or {}).values())):
                later.append(end.get("at") or "")
            src = Path(sources[url]) if url in sources else None
            changed = dt.datetime.fromtimestamp(src.stat().st_mtime, dt.timezone.utc).isoformat(timespec="seconds") \
                if src and src.exists() else None
            words = "; ".join(w for w in [p.get("note", ""), *(m.get("note", "") for m in p.get("marks", []))] if w)
            out.append({"card": card, "title": titles.get(card) or card.split("--")[1].replace("-", " ").title(), "url": url,
                        "label": _label(url), "verdict": p["verdict"], "note": words, "at": rec.get("at"), "changed": changed,
                        "project": (projects or {}).get(card),  # None once the card is no longer built
                        "superseded": max(later) if later else None})
    return sorted(out, key=lambda f: f["at"] or "", reverse=True)


FRESH_START = "2026-12-22T00:00:00+00:00"  # owner 2026-12-22 "start fresh": fixes asked before it are on retired pictures


def split_fresh(fixes: list[dict]) -> tuple[list[dict], list[dict]]:
    """(open, archived): fixes asked since the fresh start stay open; older ones go to fixes-archive.json (owner 2026-12-27)."""
    old = [f for f in fixes if (f["at"] or "") < FRESH_START]
    return [f for f in fixes if f not in old], old


def _label(url: str) -> str:
    *_, folder, name = url.split("/")
    return f"{folder.replace('-', ' ').capitalize()}: {Path(name).stem.replace('-', ' ').capitalize()}"
