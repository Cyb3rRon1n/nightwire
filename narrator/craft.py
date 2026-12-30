"""How somebody good at a thing sees the moment. The owner, playing 2026-12-29: a character who is great at fighting should
read the fight, and be offered the choices a fighter would see. Used by the story and by the suggestions."""

from engine.character import CharacterSheet

GOOD = 2  # points in a skill before it shows in how they see things
EYE = {
    "melee": "reads stance, weight and reach, and sees a blow start in the shoulder before it lands",
    "ranged_combat": "counts hands, exits, cover and lines of fire without thinking about it",
    "athletics": "sees ledges, distances and what will hold a person's weight",
    "stealth": "knows where the light stops, who is looking where, and how loud each step will be",
    "hacking": "notices which locks, cameras and screens talk to each other, and which one was set up lazily",
    "engineering": "hears what is wrong with a machine and sees how it was put together",
    "demolitions": "sees which wall, joint or tank would go first",
    "piloting": "feels speed, grip and the gap in the traffic",
    "intimidation": "knows who is afraid, who is pretending not to be, and when to say nothing",
    "streetwise": "can tell who runs a corner, who owes whom, and what a thing really costs",
    "perception": "catches the small thing that is out of place: a hand, a stain, a wrong shadow",
    "deduction": "puts two small facts together and sees what does not add up",
    "persuasion": "hears what a person wants underneath what they say, and answers that",
    "performance": "feels a room's attention and knows how to turn it",
}


def best(character: CharacterSheet, most: int = 2) -> list[str]:
    ranked = sorted((s for s in character.skills if s in EYE), key=character.skills.get, reverse=True)
    return [s for s in ranked if character.skills[s] >= GOOD][:most]


def line(character: CharacterSheet) -> str:
    """For the storyteller; "" for somebody without a trained skill."""
    seen = [f"{s.replace('_', ' ')}: {EYE[s]}" for s in best(character)]
    if not seen:
        return ""
    return (f"{character.name}'s trained eye ({'; '.join(seen)}). When one of these matters now, tell the moment through it in one "
            "concrete detail an untrained person would miss. Never name the skill.")
