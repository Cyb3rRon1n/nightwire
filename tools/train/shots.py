"""Picture practice's test shots: per approved character and wardrobe state, the two head angles and the body view
the face model and the owner look at most. Least recently tested first, so every run moves the coverage on."""
import hashlib

from narrator.design_sheets import BODY_VIEWS, HEAD_ANGLES

SHOTS = [("headangle", label) for label, _ in HEAD_ANGLES[:2]] + [("view", BODY_VIEWS[0][0])]


def practice_shots(designs: dict, history: dict[str, float], focus: str | None = None) -> list[dict]:
    """`history` maps "slug/state" to when it was last tested; `focus` is a comma list of slugs."""
    wanted = {s.strip() for s in focus.split(",")} if focus else None
    units = []
    for slug, d in sorted(designs.items()):
        if d.kind != "character" or d.status != "approved" or (wanted and slug not in wanted):
            continue
        for state in d.wardrobe:
            for kind, label in SHOTS:
                uid = f"{slug}/{state}/{kind}-{label.lower().replace(' ', '-')}"
                units.append({"id": uid, "character": slug, "state": state, "kind": kind, "label": label,
                              "heldout": heldout(uid)})
    return sorted(units, key=lambda u: history.get(f"{u['character']}/{u['state']}", 0.0))  # stable: keeps the shot order


def heldout(unit_id: str) -> bool:
    """A fixed tenth of the shots is only measured, never tuned (no proposals), so the pass rate can't be gamed."""
    return int(hashlib.sha1(unit_id.encode()).hexdigest(), 16) % 10 == 0


def with_regressions(units: list[dict], regressions: list[dict], kind: str) -> list[dict]:
    """Kept findings rerun first in every run (kind "shot" for pictures, "replay" for game)."""
    first = []
    for n, r in enumerate(x for x in regressions if x["kind"] == kind):
        unit = dict(r["unit"]) if kind == "shot" else {"id": f"r{n}", "kind": "replay", "session": f"r{n}",
                                                       "persona": r.get("persona") or "new-player", "actions": r["actions"]}
        first.append({**unit, "id": f"regression-{unit['id']}", "regression": r["card"]})
    return first + units
