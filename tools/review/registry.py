"""Everything the owner reviews in AI Lab, as one list. Producers (producers.py) each return Items for one kind of
work; the inbox page reads the list plus the shared verdict store (/designs/api/images). A new kind of work needs a
producer, never a new review page."""

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

STAGES = ("designs", "pre-production", "production", "finished")
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")  # same rule as the verdict store (tools/design_picks.py _IMAGE_ID)
SOURCES: dict[str, str] = {}  # page URL -> the file it was copied from, so a box on a picture finds its PNG (sources.json)


def valid_id(s: str) -> bool:
    return bool(_ID.fullmatch(s))


@dataclass
class Item:
    id: str
    kind: str
    stage: str
    project: str
    title: str
    files: list[str]                                  # URLs of what is judged (image or video)
    compare: list[dict] = field(default_factory=list)  # [{"label": ..., "url": ...}] shown beside it
    context: str = ""                                  # prompt, bible, notes
    choices: tuple = ("keep", "fix", "reject")
    extra: dict = field(default_factory=dict)         # kind-specific data the page understands (e.g. pick rounds)

    def __post_init__(self):
        if not valid_id(self.id):
            raise ValueError(f"review id {self.id!r} must match {_ID.pattern}")
        if self.stage not in STAGES:
            raise ValueError(f"stage {self.stage!r} not in {STAGES}")


def web_copy(src: Path, site: Path, rel: str, max_side: int = 2048) -> str:
    """A JPEG no longer than max_side under site/media/rel; returns its URL. Skips work when the copy is newer.
    A video or audio file is copied as it is (rel takes its extension), so cards can show videos and play music."""
    import shutil
    from PIL import Image
    out = site / "media" / rel
    if (ext := src.suffix.lower()) in (".mp4", ".ogg", ".opus", ".mp3", ".wav", ".flac"):
        out, rel = out.with_suffix(ext), str(Path(rel).with_suffix(ext))
        if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out)
        SOURCES[f"/review/media/{rel}"] = str(src)
        return f"/review/media/{rel}"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(src).convert("RGB")
        im.thumbnail((max_side, max_side))
        im.save(out, "JPEG", quality=88)
    SOURCES[f"/review/media/{rel}"] = str(src)
    return f"/review/media/{rel}"


def build_items(producers, ctx: dict) -> tuple[list[Item], list[str]]:
    """ctx["retired"]: ids the owner set aside (superseded work); new work gets new ids, so it still shows."""
    items, errors, seen = [], [], set()
    for p in producers:
        try:
            got = p(ctx)
        except Exception as e:  # one broken producer must not hide every other review
            errors.append(f"{p.__name__}: {e}")
            continue
        for it in got:
            if it.id in ctx.get("retired", ()):
                continue
            if it.id in seen:
                errors.append(f"{p.__name__}: duplicate id {it.id}")
                continue
            seen.add(it.id)
            items.append(it)
    return items, errors


def opinion_key(item_id: str, opinions: dict) -> str | None:
    """The opinions.json key for a card: its exact id, else the longest id prefix."""
    return item_id if item_id in opinions else max((k for k in opinions if item_id.startswith(k)), key=len, default=None)


def attach_opinions(items: list[Item], opinions: dict) -> None:
    """My suggestion per card ({id or id prefix: {"lean": keep|fix|redo|reject, "why": ..., "parts": {picture url: why}}}), shown as a labelled tag that
    never pre-selects a button (spec 2026-12-02-review-cards). An exact id wins over the longest matching prefix."""
    for it in items:
        key = opinion_key(it.id, opinions)
        if key:
            it.extra["opinion"] = opinions[key]
            if opinions[key].get("lean") == "pick":  # a pick card also stars that take ("★ Take 2 · my pick")
                it.extra.setdefault("pick", opinions[key]["pick"] - 1)


def write_items(items: list[Item], site: Path) -> Path:
    site.mkdir(parents=True, exist_ok=True)
    path = site / "items.json"
    rows = [{**asdict(i), "choices": list(i.choices)} for i in items]
    path.write_text(json.dumps({"built": dt.datetime.now().isoformat(timespec="seconds"), "items": rows}, indent=1))
    return path


def write_sources(site: Path) -> Path:
    """sources.json: every picture this build put on the page -> its source file, merged over earlier builds so a card
    still waiting from before keeps its map."""
    path = site / "sources.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    site.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**old, **SOURCES}, indent=0, sort_keys=True))
    return path
