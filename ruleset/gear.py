"""What each role carries at the start (spec 2026-12-27-is-it-possible-design.md)."""

EVERYONE = ("phone", "transit card", "a little cash")
ROLE_GEAR: dict[str, tuple[str, ...]] = {
    "solo": ("pistol", "spare magazine", "combat knife"),
    "netrunner": ("cyberdeck", "jack cable", "data shard"),
    "techie": ("toolkit", "flashlight", "roll of tape"),
    "fixer": ("burner phone", "folding knife", "pack of cigarettes"),
}


def starting_gear(role: str) -> list[str]:
    return [*EVERYONE, *ROLE_GEAR.get(role, ())]
