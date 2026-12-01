"""Picture practice's test shots: per approved character and wardrobe state, the two head angles and the body view
the face model and the owner look at most. Least recently tested first, so every run moves the coverage on."""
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
                units.append({"id": f"{slug}/{state}/{kind}-{label.lower().replace(' ', '-')}", "character": slug,
                              "state": state, "kind": kind, "label": label})
    return sorted(units, key=lambda u: history.get(f"{u['character']}/{u['state']}", 0.0))  # stable: keeps the shot order
