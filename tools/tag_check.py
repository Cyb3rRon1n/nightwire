"""Counts how often each prompt tag appears on Danbooru (NoobAI's training tags), CPU only.

    python -m tools.tag_check cast [--fetch] [--out PATH]

Counts come from the WD14 tagger's selected_tags.csv (offline) plus design-data/tag_check/counts.json,
a cache filled by --fetch. The Danbooru lookup sends tag names only. Standard library only.
"""

import argparse
import csv
import glob
import json
import re
import time
import tomllib
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "design-data" / "tag_check" / "counts.json"
CAST_REPORT = ROOT / "design-data" / "tag_check" / "cast.md"
DESIGNS = ROOT / "narrator" / "worlds" / "designs"
CSV_GLOB = str(Path.home() / ".cache/huggingface/hub/models--SmilingWolf--wd-swinv2-tagger-v3/snapshots/*/selected_tags.csv")
OK_MIN = 1000
PALETTE = ("black", "white", "grey", "red", "pink", "purple", "blue", "aqua", "green", "yellow", "orange", "brown")
# colour words a tag may start with, so a swap only ever replaces a colour
COLOURS = set(PALETTE) | {"magenta", "cyan", "teal", "navy", "crimson", "violet", "gold", "golden", "silver", "beige", "lavender",
                          "turquoise", "maroon", "scarlet", "indigo", "lime", "tan", "gray"}
USER_AGENT = "nightwire-tag-check"
BATCH = 100


def normalise(tag: str) -> str:
    tag = re.sub(r"^\((.*):[\d.]+\)$", r"\1", tag.strip())
    return re.sub(r"\s+", " ", tag.lower().replace("_", " ")).strip()


def load_counts(csv_path: Path | None, cache_path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    if csv_path is None:
        found = sorted(glob.glob(CSV_GLOB))
        csv_path = Path(found[0]) if found else None
    if csv_path and csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    counts[normalise(row["name"])] = int(row["count"])
                except (KeyError, ValueError):
                    pass
    if cache_path.exists():
        counts.update({normalise(k): int(v) for k, v in json.loads(cache_path.read_text()).items()})
    return counts


def verdict(tag: str, counts: dict[str, int]) -> str:
    n = counts.get(normalise(tag))
    if n is None:
        return "unknown"
    return "ok" if n >= OK_MIN else "test" if n >= 1 else "reject"


def suggest(tag: str, counts: dict[str, int]) -> list[tuple[str, int]]:
    words = normalise(tag).split()
    if len(words) < 2 or words[0] not in COLOURS:
        return []
    found = [(f"{c} {' '.join(words[1:])}", counts.get(f"{c} {' '.join(words[1:])}", 0)) for c in PALETTE if c != words[0]]
    return sorted((s for s in found if s[1] >= OK_MIN), key=lambda s: -s[1])[:3]


def fetch_missing(tags: list[str], cache_path: Path) -> None:
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    missing = sorted({normalise(t) for t in tags} - set(cache))
    for i in range(0, len(missing), BATCH):
        batch = missing[i:i + BATCH]
        query = urllib.parse.urlencode({"search[name_comma]": ",".join(t.replace(" ", "_") for t in batch), "limit": BATCH})
        req = urllib.request.Request(f"https://danbooru.donmai.us/tags.json?{query}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            found = {normalise(r["name"]): r["post_count"] for r in json.loads(resp.read())}
        cache.update({t: found.get(t, 0) for t in batch})
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(dict(sorted(cache.items())), indent=0) + "\n")
        time.sleep(1)


def cast_tags() -> dict[str, tuple[list[str], list[str]]]:
    """character name -> (appearance tags, wardrobe tags), weights stripped, de-duplicated in order."""
    out = {}
    for path in sorted(DESIGNS.glob("*.toml")):
        d = tomllib.loads(path.read_text())
        if d.get("kind") != "character":
            continue
        split = lambda s: [normalise(t) for t in s.split(",") if normalise(t)]
        wear = [t for w in d.get("wardrobe", {}).values() for t in split(w.get("tags", ""))]
        out[d["name"]] = (list(dict.fromkeys(split(d.get("appearance", "")))), list(dict.fromkeys(wear)))
    return out


def cast_report(counts: dict[str, int]) -> str:
    cast = cast_tags()
    wear_all = {t for _, w in cast.values() for t in w}
    known = sum(verdict(t, counts) == "ok" for t in wear_all)
    lines = ["# Cast tag check", "", f"{known} of {len(wear_all)} wardrobe tags are known (1,000+ Danbooru posts).", ""]
    for name, (appearance, wear) in cast.items():
        rows = []
        for kind, tags in (("appearance", appearance), ("wardrobe", wear)):
            for t in tags:
                v = verdict(t, counts)
                if v != "ok":
                    sug = ", ".join(f"{s} ({n})" for s, n in suggest(t, counts))
                    rows.append(f"| {t} ({kind}) | {counts.get(t, '?')} | {v} | {sug} |")
        if rows:
            lines += [f"## {name}", "", "| tag | count | verdict | suggestion |", "|---|---|---|---|", *rows, ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tag_check")
    ap.add_argument("mode", choices=["cast", "catalog", "creator"])
    ap.add_argument("--fetch", action="store_true", help="look up unknown tags on Danbooru (tag names only)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    if args.mode != "cast":
        print(f"{args.mode}: not yet wired")
        return 1
    if args.fetch:
        fetch_missing([t for a, w in cast_tags().values() for t in a + w], CACHE)
    report = cast_report(load_counts(None, CACHE))
    out = args.out or CAST_REPORT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report)
    print(report.splitlines()[2])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
