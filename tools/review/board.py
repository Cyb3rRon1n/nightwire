"""The AI Lab production board (homelab-ops plans/2026-11-28-ai-lab-redesign-design.md): review items grouped into
rows of production work (an asset, a still, a loop, a short), one cell per stage. The page applies live verdicts."""

import datetime as dt

STAGES = ["story", "design", "stage", "render", "animate", "deliver"]
TRACKS = {
    "still": ["story", "design", "stage", "render", "deliver"],
    "loop": STAGES, "short": STAGES,
    "asset": ["design"],
    "game": ["stage", "render", "deliver"],
    "test": ["stage", "render"],
}
# kind -> (track, stage, what keys the row: the item's project or its own id)
KINDS = {
    **{k: ("asset", "design", "project") for k in ("sheet", "bible", "sheet-set", "character", "pick", "plate", "music")},
    "scene": ("short", "story", "project"), "wall": ("short", "story", "project"),
    **{k: ("short", "stage", "project") for k in ("plan", "keyframe", "board")},
    "take": ("short", "animate", "project"), "cut": ("short", "deliver", "project"),
    "render": ("still", "render", "id"), "wallpaper": ("loop", "deliver", "id"),
    "test": ("test", "render", "project"),
}


def build_board(items) -> dict:
    rows: dict[tuple, dict] = {}
    for i in items:
        track, stage, key = KINDS.get(i.kind, ("still", "render", None))
        rk = (track, i.id if key == "id" else i.project if key else "other")
        if rk not in rows:
            link = f"/review/?kind=test&project={i.project}" if track == "test" else f"/review/?project={i.project}"
            rows[rk] = {"id": f"{track}--{rk[1]}", "title": i.title if key == "id" else "Other" if key is None else i.project,
                        "track": track, "project": i.project, "source": "owner", "link": link, "cells": {}}
        rows[rk]["cells"].setdefault(stage, []).append({"id": i.id, "choices": list(i.choices)})
    return {"built": dt.datetime.now().isoformat(timespec="seconds"), "stages": STAGES, "tracks": TRACKS,
            "rows": list(rows.values())}
