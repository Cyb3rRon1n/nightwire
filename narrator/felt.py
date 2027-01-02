"""What a turn did to the player, said in plain words under the story: a wound, a lesson, someone's trust. Four test games
2026-12-29: 35 health went without a word, the doctor healed nobody, and no kindness ever showed. Players prefer "this is
how it affects your relationship with this person" to hidden meters (eprints.whiterose.ac.uk 3278268)."""
import json
import re

from engine import phone
from engine.session import Session

HEALER = "Old Hara"
_DOWN = "[fight: over]"
OVER = "The blow lands and the fight is over:"
DOWN_NOW = re.compile(r"\b(?:falls?|fell|drops?|collapses?|crumples?|slumps?|sinks?|sprawls?|kneels?|knees?|goes down|on the ground|gives? up|surrenders?|hits? the (?:ground|concrete|floor|deck)|unconscious|out cold)\b(?! back\b)", re.I)
_CARE = re.compile(r"\b(?:patch|stitch|fix|sew|clean)\w*\s+(?:me|my|this|it|the wounds?)\b|\b(?:heal|treat|bandage|doctor)\b|"
                   r"\b(?:look at|see to|help with|take care of) my (?:\w+ )?(?:wounds?|cuts?|injur\w+|arm|leg|ribs|side|head|hand)\b", re.I)
_NOT = re.compile(r"\b(?:don't|do not|won't|never|no need to)\b", re.I)


def you(session: Session, player_id: str) -> str:
    return "you" if len(session.characters) == 1 else session.characters[player_id].name


def names(people: list[str]) -> str:
    return " and ".join([", ".join(people[:-1]), people[-1]] if len(people) > 1 else people)


def say(session: Session, text: str) -> None:
    session.log.append(f"[felt: {text}]")


def trust(session: Session, player_id: str, contact: dict, delta: float, why: str) -> None:
    """Changes someone's trust and says so, only when it really moved."""
    before = contact["trust"]
    phone.change_trust(contact, delta)
    if contact["trust"] != before:
        way = "more" if contact["trust"] > before else "less"
        say(session, f"{contact['name']} trusts {you(session, player_id)} {way}: {why}.")


def body(session: Session, player_id: str, health_before: int, points_before: int) -> None:
    c = session.characters.get(player_id)
    if c is None:
        return
    who = you(session, player_id)
    are = "You are" if who == "you" else f"{who} is"
    if DOWN < c.health < health_before and c.health <= 30:
        say(session, f"{are} badly hurt: health {c.health} of {c.max_health}. One more like that and {'you go' if who == 'you' else who + ' goes'} down.")
    elif DOWN < c.health < health_before:
        say(session, f"{are} hurt: health {c.health} of {c.max_health}." + (f" {HEALER} can treat it, and so can a night's sleep." if c.health <= 70 else ""))
    elif c.health > health_before:
        say(session, f"{are} feeling better: health {c.health} of {c.max_health}.")
    if c.unspent_skill_points > points_before:
        say(session, f"{are} learning: {c.unspent_skill_points} skill point{'s' if c.unspent_skill_points > 1 else ''} to spend, on your character sheet.")


# Mei Lan's songs, written here: asked to sing, the storyteller only ever named a price. Her set list is the message.
SONGS = ("There's a box on the pier that hums in its sleep, and nobody signed for the dream.",
         "The last train went under and never came home. It is still calling somebody's name.",
         "I taught her my voice and she sold me the silence. Now the whole city sings her to me.",
         "Every lamp on this street has a price on its glow. Leave one burning for me when you go.")


def sing(session: Session) -> None:
    sung = sum(line.startswith("Mei Lan: ♪") for line in session.log)
    session.log.append(f"Mei Lan: ♪ {SONGS[sung % len(SONGS)]} ♪")


def fight_lost(session: Session, player_id: str, rolled: dict, health_before: int) -> None:
    """A lost fight hurts even when the storyteller forgets it: three rounds with a guard cost nothing (live, 2026-12-29).
    Too many and they go down (beaten)."""
    c = session.characters[player_id]
    if rolled.get("skill") not in ("melee", "ranged_combat") or rolled.get("outcome") != "failure" or c.health < health_before:
        return
    before, c.health = c.health, max(0, c.health - 20)
    body(session, player_id, before, c.unspent_skill_points)


DOWN = 10  # at or under this, the player is out
CLINIC = "Old Hara's clinic"
_WAKING = (
    ("The last thing you feel is the wet ground. Then hands, a cart with a bad wheel, rain on your face, and nothing.",
     "You wake on a narrow bed that smells of antiseptic. An old enka record is turning. Everything aches, but it is all still there.",
     "Lie still. Somebody left you at my door and ran. No bill tonight. You owe me one favor, and I will ask for it."),
    ("The street tips sideways and goes dark. Someone says your name, or something close to it.",
     "The same narrow bed. The same crackling record. Old Hara is washing his hands and does not turn around.",
     "Again. I can mend a body. I cannot mend whatever keeps sending it here. We add it to what you owe me."),
)


def beaten(session: Session, player_id: str) -> bool:
    """Out of the fight: they wake at Old Hara's, mended halfway and owing him. Losing goes on with the story, never ends it.
    Written here, so it always happens the same way whatever the storyteller made of the last blow."""
    c = session.characters.get(player_id)
    if c is None or c.health > DOWN:
        return False
    from engine.turns import end_combat
    from narrator import memory, promises  # lazy: promises reads the cast, the cast the clock
    if session.in_combat:
        end_combat(session)
    session.pending_rolls.pop(player_id, None)
    times = sum(line == f"[beaten: {player_id}]" for line in session.log)
    fall, wake, says = _WAKING[min(times, len(_WAKING) - 1)]
    session.log += [f"[beaten: {player_id}]", fall]
    session.location = session.cast_location = CLINIC
    session.present = [HEALER]
    session.log += [f"[moved: {CLINIC} (beaten)]", wake, f"{HEALER}: {says}"]
    c.health = c.max_health // 2
    phone.add_contact(session, player_id, HEALER)
    promises.record(session, HEALER, f"a favor for mending {c.name}")
    memory.remember(session, HEALER, f"{c.name} was carried in beaten, and he mended them", memory.ENGINE)
    who = you(session, player_id)
    say(session, f"{'You were' if who == 'you' else who + ' was'} beaten. Health {c.health} of {c.max_health}. {'You owe' if who == 'you' else who + ' owes'} {HEALER} a favor.")
    return True


def wants_care(session: Session, player_id: str, action: str, place: str | None) -> bool:
    c = session.characters.get(player_id)
    return bool(c and c.health < c.max_health and (HEALER in session.present or "hara" in (place or "").lower())
                and _CARE.search(action) and not _NOT.search(action))


def care_note(name: str) -> str:
    return (f"Engine: {HEALER} treats {name}'s wounds now and it works. Show his hands doing it. He takes cash or a favor, and asks "
            "for nothing else first.")


def heal(session: Session, player_id: str) -> None:
    c = session.characters[player_id]
    before, c.health = c.health, c.max_health
    if session.log and session.log[-1].startswith("[felt: ") and "feeling better" in session.log[-1]:
        session.log.pop()  # the storyteller healed part of it: say it once
        before = 0
    body(session, player_id, before, c.unspent_skill_points)


_BLOWS = 2  # that land before somebody is down


def fight_won(session: Session, player_id: str, rolled: dict) -> tuple[str, str]:
    """(what the storyteller is told, what the engine says if they only repeat themselves) when a blow lands. Three won rolls
    against one man at the docks, and each time his grin lingered (live, 2026-12-31)."""
    fight = ("melee", "ranged_combat")
    if session.in_combat or rolled.get("skill") not in fight:
        return "", ""
    if rolled.get("outcome") == "failure":  # a lost punch was told as "the red light fades to amber" (live, 2026-12-31)
        one = len(session.characters) == 1
        name = session.characters[player_id].name
        you, your, s = ("You", "Your", "") if one else (name, f"{name}'s", "s")
        lines = (f"{you} swing{s} and hit{s} air. The answer comes fast and hard, and it takes {you if s else 'you'} a moment to breathe again.",
                 f"{your} fist glances off a shoulder. An elbow comes back the other way, and for a second the lights are upside down.",
                 f"Too slow. {you} see{s} the next one coming and still can't get out of its way.")
        told = "\n".join(session.log[-40:])  # the same line twice would be cut as a repeat
        return "", next((x for x in lines if x not in told), lines[0])
    landed = turns = 0
    for line in reversed(session.log):  # this roll is in the log already
        turns += line.startswith(f"{player_id}: > ")
        if turns > 3 or line == _DOWN:
            break
        if line.startswith("[roll: "):
            r = json.loads(line[len("[roll: "):-1])
            landed += r.get("player_id") == player_id and r.get("skill") in fight and r.get("outcome") != "failure"
    whose = "Your" if len(session.characters) == 1 else f"{session.characters[player_id].name}'s"
    if landed < _BLOWS:
        return (" The blow lands: show where it hits and what it does to them, a split lip, a stagger, a hand to the ribs.",
                f"{whose} blow lands. They stagger back with a hand to their mouth, more surprised than hurt.")
    session.log.append(_DOWN)
    return (f" {OVER} they go down, or hold up a hand and give up. They are alive, and show it. Nobody fights on.",
            f"{whose} blow puts them down. They sit on the ground, breathing hard, one hand up: enough.")


def over(session: Session) -> bool:
    """Somebody was just beaten, and stays beaten: Tetsu hit back a turn after he had gone down (live, 2026-12-31)."""
    turns = 0
    for line in reversed(session.log):
        if line == _DOWN:
            return True
        turns += bool(re.match(r"[\w-]+: > ", line))
        if turns > 2:
            return False
    return False


OVER_NOW = ("Engine: that fight is over. Whoever was beaten is on the ground, sore and done, and does not hit back, grab or threaten. If the player strikes again, "
            "nothing is won: show what it looks like to hit somebody who has stopped.")
