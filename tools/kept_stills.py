"""The owner's kept library stills of a character: the source of truth for their look (owner 2026-12-01: "stay true to
the original kept images"). Kept = the gallery verdict "keep" in the shared store; files live in the lab archive."""
import json
import urllib.request
from functools import lru_cache
from pathlib import Path

STORE = "http://192.168.10.41:8080/designs/api/images"
ARCHIVE = Path("design-data/lab-archive")
NOT_PORTRAITS = ("establishing", "alternate", "plate", "room", "wall")  # places, not the character


@lru_cache(maxsize=1)
def kept_ids() -> frozenset:
    v = json.load(urllib.request.urlopen(STORE, timeout=10))
    return frozenset(k for k, r in v.items() if r.get("verdict") == "keep")


def kept_stills(slug: str) -> list[Path]:
    """Newest first (the later rounds are the closer to the owner's taste)."""
    keep = kept_ids()
    return [f for f in sorted(ARCHIVE.glob(f"*/world-page/*{slug}*-full.jpg"), reverse=True)
            if f.name.removesuffix("-full.jpg") in keep and not any(w in f.name for w in NOT_PORTRAITS)]
