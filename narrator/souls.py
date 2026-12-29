"""The inner life of who is here (designs/<slug>.toml, soul_play), for the storyteller to show in what they do. The
Studio wrote them on the owner's wish, 2026-12-28: "you can feel who she is"; she hides what she is, with a hint of shame.
soul_secret stays out of the prompt: a small model told a secret not to say tends to say it."""

from functools import cache

from narrator.designs import load_designs, slugify

_AT_ONCE = 2


@cache
def _plays() -> dict[str, str]:
    return {slug: d.soul_play for slug, d in load_designs().items() if d.soul_play}


def play(name: str) -> str:
    return _plays().get(slugify(name), "")


def souls_line(present: list[str]) -> str:
    """"" when nobody with a written inner life is here."""
    found = [(n, play(n)) for n in present if play(n)][:_AT_ONCE]
    if not found:
        return ""
    return ("Inner lives (let one small gesture or a pause show it when it fits; never name it, never have them say it):\n"
            + "\n".join(f"- {n}: {p}" for n, p in found))
