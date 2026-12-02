"""Counts how often each prompt tag appears on Danbooru (NoobAI's training tags), CPU only.

    python -m tools.tag_check cast|catalog|creator [--fetch] [--out PATH]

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
CATALOG_REPORT = ROOT / "design-data" / "tag_check" / "catalog.md"
CREATOR_REPORT = ROOT / "design-data" / "tag_check" / "creator.md"
DESIGNS = ROOT / "narrator" / "worlds" / "designs"
CSV_GLOB = str(Path.home() / ".cache/huggingface/hub/models--SmilingWolf--wd-swinv2-tagger-v3/snapshots/*/selected_tags.csv")
OK_MIN = 1000
PALETTE = ("black", "white", "grey", "red", "pink", "purple", "blue", "aqua", "green", "yellow", "orange", "brown")
# colour words a tag may start with, so a swap only ever replaces a colour
COLOURS = set(PALETTE) | {"magenta", "cyan", "teal", "navy", "crimson", "violet", "gold", "golden", "silver", "beige", "lavender",
                          "turquoise", "maroon", "scarlet", "indigo", "lime", "tan", "gray"}
BODY_WORDS = {"hair", "eyes", "skin", "lips", "eyebrows", "eyelashes", "nails"}  # suggestions are for garments only
USER_AGENT = "nightwire-tag-check"
BATCH = 100


def normalise(tag: str) -> str:
    tag = re.sub(r"^\((.*):[\d.]+\)$", r"\1", tag.strip())
    return re.sub(r"\s+", " ", tag.lower().replace("_", " ")).strip()


def _read_cache(cache_path: Path) -> tuple[dict[str, int], dict[str, str]]:
    raw = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    aliases = {normalise(k): normalise(v) for k, v in raw.pop("aliases", {}).items()}
    return {normalise(k): int(v) for k, v in raw.items()}, aliases


def load_aliases(cache_path: Path) -> dict[str, str]:
    return _read_cache(cache_path)[1]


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
    cached, aliases = _read_cache(cache_path)
    for k, v in cached.items():
        if v > 0 or counts.get(k, 0) == 0:  # a 0 from Danbooru never overrides a positive csv count
            counts[k] = v
    for alias, target in aliases.items():  # an aliased tag counts as its target
        if alias not in counts or counts[alias] == 0:
            if target in counts:
                counts[alias] = counts[target]
    return counts


def verdict(tag: str, counts: dict[str, int]) -> str:
    n = counts.get(normalise(tag))
    if n is None:
        return "unknown"
    return "ok" if n >= OK_MIN else "test" if n >= 1 else "reject"


def suggest(tag: str, counts: dict[str, int]) -> list[tuple[str, int]]:
    words = normalise(tag).split()
    if len(words) < 2 or words[0] not in COLOURS or words[-1] in BODY_WORDS:
        return []
    found = [(f"{c} {' '.join(words[1:])}", counts.get(f"{c} {' '.join(words[1:])}", 0)) for c in PALETTE if c != words[0]]
    return sorted((s for s in found if s[1] >= OK_MIN), key=lambda s: -s[1])[:3]


def _get(path: str, params: dict) -> list[dict]:
    req = urllib.request.Request(f"https://danbooru.donmai.us/{path}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    time.sleep(1)
    return data


def _names(tags) -> str:
    return ",".join(t.replace(" ", "_") for t in tags)


def fetch_missing(tags: list[str], cache_path: Path, known: dict[str, int] | None = None) -> None:
    """Look up tags in neither `known` (the csv counts) nor the cache; then resolve 0-count tags as aliases."""
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    aliases = cache.setdefault("aliases", {})
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    def save():
        cache_path.write_text(json.dumps(dict(sorted(cache.items())), indent=0) + "\n")

    def lookup(names: list[str]) -> None:
        for i in range(0, len(names), BATCH):
            batch = names[i:i + BATCH]
            found = {normalise(r["name"]): r["post_count"] for r in _get("tags.json", {"search[name_comma]": _names(batch), "limit": BATCH})}
            cache.update({t: found.get(t, 0) for t in batch})
            save()

    skip = set(cache) | set(known or {})
    missing = sorted({normalise(t) for t in tags} - skip)
    lookup(missing)
    zero = [t for t in missing if cache.get(t) == 0]
    for i in range(0, len(zero), BATCH):
        batch = zero[i:i + BATCH]
        rows = _get("tag_aliases.json", {"search[antecedent_name_comma]": _names(batch), "search[status]": "active", "limit": BATCH})
        aliases.update({normalise(r["antecedent_name"]): normalise(r["consequent_name"]) for r in rows})
    lookup(sorted({t for t in aliases.values() if t not in skip and t not in cache}))
    save()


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


def cast_report(counts: dict[str, int], aliases: dict[str, str] | None = None) -> str:
    aliases = aliases or {}
    cast = cast_tags()
    wear_all = {t for _, w in cast.values() for t in w}
    known = sum(verdict(t, counts) == "ok" for t in wear_all)
    lines = ["# Cast tag check", "", "Suggestions are known alternatives ranked by post count, not the closest colour.", "",
             f"{known} of {len(wear_all)} wardrobe tags are known (1,000+ Danbooru posts).", ""]
    for name, (appearance, wear) in cast.items():
        rows = []
        for kind, tags in (("appearance", appearance), ("wardrobe", wear)):
            for t in tags:
                v = verdict(t, counts)
                if v != "ok" or t in aliases:
                    sug = f"use {aliases[t]}" if t in aliases else ", ".join(f"{s} ({n})" for s, n in suggest(t, counts))
                    rows.append(f"| {t} ({kind}) | {counts.get(t, '?')} | {v} | {sug} |")
        if rows:
            lines += [f"## {name}", "", "| tag | count | verdict | suggestion |", "|---|---|---|---|", *rows, ""]
    return "\n".join(lines)


def catalog_report(counts: dict[str, int], aliases: dict[str, str] | None = None) -> str:
    from narrator.wardrobe import catalog_tags, load_catalog
    aliases = aliases or {}
    tags = catalog_tags(load_catalog())
    verdicts = {t: verdict(t, counts) for t in tags}
    tally = {v: sum(x == v for x in verdicts.values()) for v in ("ok", "test", "reject", "unknown")}
    lines = ["# Wardrobe catalog tag check", "", "Suggestions are known alternatives ranked by post count, not the closest colour.", "",
             f"{len(tags)} tags: " + ", ".join(f"{n} {v}" for v, n in tally.items()) + ".", ""]
    rows = []
    for t, v in verdicts.items():
        if v != "ok" or t in aliases:
            sug = f"use {aliases[t]}" if t in aliases else ", ".join(f"{s} ({n})" for s, n in suggest(t, counts))
            rows.append(f"| {t} | {counts.get(t, '?')} | {v} | {sug} |")
    return "\n".join(lines + (["| tag | count | verdict | suggestion |", "|---|---|---|---|", *rows, ""] if rows else []))


def creator_tags() -> list[str]:
    """The fixed tags the creator's choices produce: builds (and the feminine muscular extra), ages, lifepaths."""
    from tools.character_answers import _AGES, _LIFEPATH_TAGS, BUILD_TAGS
    values = [*BUILD_TAGS.values(), "muscular female", *_AGES.values(), *_LIFEPATH_TAGS.values()]
    return list(dict.fromkeys(normalise(t) for v in values for t in v.split(",") if normalise(t)))


def creator_report(counts: dict[str, int], aliases: dict[str, str] | None = None) -> str:
    aliases = aliases or {}
    tags = creator_tags()
    verdicts = {t: verdict(t, counts) for t in tags}
    tally = {v: sum(x == v for x in verdicts.values()) for v in ("ok", "test", "reject", "unknown")}
    lines = ["# Creator tag check", "", "Suggestions are known alternatives ranked by post count, not the closest colour.", "",
             f"{len(tags)} tags: " + ", ".join(f"{n} {v}" for v, n in tally.items()) + ".", ""]
    rows = []
    for t, v in verdicts.items():
        if v != "ok" or t in aliases:
            sug = f"use {aliases[t]}" if t in aliases else ", ".join(f"{s} ({n})" for s, n in suggest(t, counts))
            rows.append(f"| {t} | {counts.get(t, '?')} | {v} | {sug} |")
    return "\n".join(lines + (["| tag | count | verdict | suggestion |", "|---|---|---|---|", *rows, ""] if rows else []))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tag_check")
    ap.add_argument("mode", choices=["cast", "catalog", "creator"])
    ap.add_argument("--fetch", action="store_true", help="look up unknown tags on Danbooru (tag names only)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    if args.mode == "creator":
        if args.fetch:
            fetch_missing(creator_tags(), CACHE, load_counts(None, CACHE))
        report = creator_report(load_counts(None, CACHE), load_aliases(CACHE))
        out = args.out or CREATOR_REPORT
    elif args.mode == "catalog":
        from narrator.wardrobe import catalog_tags, load_catalog
        if args.fetch:
            fetch_missing(catalog_tags(load_catalog()), CACHE, load_counts(None, CACHE))
        report = catalog_report(load_counts(None, CACHE), load_aliases(CACHE))
        out = args.out or CATALOG_REPORT
    else:
        if args.fetch:
            fetch_missing([t for a, w in cast_tags().values() for t in a + w], CACHE, load_counts(None, CACHE))
        report = cast_report(load_counts(None, CACHE), load_aliases(CACHE))
        out = args.out or CAST_REPORT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report)
    print(report.splitlines()[4])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
