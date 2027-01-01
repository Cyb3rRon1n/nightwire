"""Pictures of a place a player opened themselves. Asked for by the owner 2027-01-01 (one player with a ramen stall, another eating
there): there is no painting of it, so six pictures showed an empty alley, and the customer cooked. Now the place is drawn once
from each side of its counter, out of the approved art of its street, and everybody is put where they belong in it."""

import re
from dataclasses import dataclass

from narrator import shot

# An empty stool on the far side got a second Bo on it, five times in five (tests, 2027-01-01): there is none.
GUEST, OWNER = "guest", "owner"  # whose side of the counter it is seen from


@dataclass(frozen=True)
class Kit:
    behind: str  # what the working side holds
    on_it: str  # what stands on the counter
    works: tuple[str, ...]  # the owner; then the guest
    enjoys: tuple[str, ...]
    tags: str


_COOKS = ("stirs the big steaming pot with a ladle and looks down at it", "fills a bowl with a ladle, eyes on the bowl", "sets a bowl down on the counter with both hands")
_KITS = (
    (r"ramen|noodles?|udon|soba|soup|curry|hot ?pot|oden|pho", Kit(
        "two big steel pots steaming, stacked bowls, ladles hanging, a shelf with bottles", "a steaming steel pot at the left end and stacked bowls", _COOKS,
        ("eats {food} from a bowl on the counter, chopsticks lifting food to the mouth, eyes down on the bowl", "holds a bowl of {food} in both hands, steam rising, eyes on it"),
        "food stall, steam, cooking pot, bowl")),
    (r"bar|izakaya|sake|whisky|beer|cocktails?", Kit(
        "shelves of bottles, rows of clean glasses, a small sink", "a row of bottles at the left end and clean glasses",
        ("pours a drink into a glass, eyes on the glass", "dries a glass with a cloth, looking down at it"),
        ("holds a glass on the counter with both hands, looking into it", "drinks from a glass"), "bar counter, bottles, glass")),
    (r"tea|coffee|caf[eé]", Kit(
        "kettles steaming, tins on shelves, stacked cups", "a steaming kettle at the left end and stacked cups",
        ("pours from a kettle into a cup, eyes on the cup", "sets a cup down on the counter with both hands"),
        ("holds a warm cup in both hands, looking into it", "drinks from a cup"), "kettle, cups, steam")),
    (r"bakery|bread|cakes?|sweets|dessert", Kit(
        "a small glowing oven, trays of fresh bread on shelves", "a tray of fresh bread at the left end",
        ("lays fresh bread on a tray, eyes on the tray", "dusts flour off a loaf, looking down at it"),
        ("bites into a piece of fresh bread held in both hands",), "bakery, bread, oven")),
    (r"repair|garage|workshop|chrome|tools?|parts", Kit(
        "a workbench, tools hanging in rows, drawers of small parts, a lamp on an arm", "a small open machine at the left end and a few tools",
        ("repairs a small machine on the counter with a screwdriver, eyes on the work",),
        ("leans on the counter with both elbows, watching the work",), "workbench, tools, desk lamp")),
    (r"book ?(?:shop|store|stall)|books", Kit(
        "crowded shelves of old books up to the roof, a reading lamp", "a stack of old books at the left end and a reading lamp",
        ("wraps a book in paper, looking down at it", "leafs through an old book, looking down at it"),
        ("reads an open book on the counter, looking down at it",), "bookshelf, books, lamp")),
    (r"food truck|diner|restaurant|(?:food|snack|eel|squid|fish|dumplings?|takoyaki|yakitori|sushi|okonomiyaki|gyoza|rice|onigiri) (?:stall|stand|shop|booth)|stall", Kit(
        "a hot iron grill smoking, stacked plates, a shelf with bottles and jars", "a small smoking grill at the left end and stacked plates",
        ("turns food on the hot grill with tongs, looking down at it", "sets a plate down on the counter with both hands"),
        ("eats {food} from a small plate on the counter with chopsticks, eyes down on the plate",), "food stall, grill, smoke, plates")),
)
_LAST = re.compile(r"\s*(?:food truck|stall|stand|shop|store|bar|booth|restaurant|diner|place|kiosk)$", re.I)


def kit(venue: dict | None) -> Kit | None:
    """None for a gym or an office: nobody stands behind a counter there. A player's own words for it must be fit to draw."""
    if not venue or not shot.fit(venue["kind"]):
        return None
    return next((k for words, k in _KITS if re.search(rf"\b(?:{words})\b", venue["kind"], re.I)), None)


def words(venue: dict, k: Kit) -> str:
    return f"{venue['kind']}, wooden counter, {k.tags}, paper lantern, alley, rain, night"


def empty(venue: dict, k: Kit, side: str) -> str:
    """Draws the place out of the street it stands in."""
    kind = venue["kind"]
    there = (f"we are now sitting at a tiny open-air {kind} in this same street, looking over its counter from the customer's stool. A worn wooden counter runs across the "
             f"whole lower part of the picture, close to us. Behind the counter is the narrow working side of the {kind}: {k.behind}, a short cloth curtain along the top edge, one "
             "warm paper lantern. At the left side the dark wet street of image 1 is still seen."
             if side == GUEST else
             f"we are now standing inside a tiny open-air {kind} in this same street, behind its counter, looking out. A worn wooden counter runs across the whole lower part of the "
             f"picture, close to us, with {k.on_it}. Right behind the counter begins the dark wet street of image 1, empty: no stools, no chairs, no tables. "
             "A short cloth curtain and one warm paper lantern hang along the top edge.")
    return f"Edit image 1: {there} Same night, same rain, same darkness, same colours and drawing as image 1. Nobody is in the picture. No text, no letters on anything."


def _as(person: list[str] | str, image: int | None) -> str:
    who = shot.looks(shot.above(person)) if isinstance(person, list) else str(person)
    return f"the {who}" + (f" from image {image}, exactly the same face, age, hairstyle, skin colour and clothes as there" if image else "")


def scene(venue: dict, k: Kit, turn: int, owner: tuple | None, guest: tuple | None, eyes: bool, eats: bool = False) -> str:
    """owner, guest: (tags or words, which image shows them or None). Through somebody's eyes only the other one is given."""
    food = _LAST.sub("", venue["kind"]).strip() or "food"
    works, enjoys = k.works[turn % len(k.works)], k.enjoys[0 if eats else turn % len(k.enjoys)].replace("{food}", food)
    text = [f"Edit image 1 and keep it: the same {venue['kind']}, counter, things, lantern, street, colours, darkness and light stay exactly where they are."]
    if eyes:
        text.append("This is what the viewer sees with their own eyes, no part of the viewer is in the picture.")
    if owner and guest:
        text.append(f"Add two people. Inside, behind the counter, stands {_as(*owner)}; this person {works}. On this side of the counter, at the left end, sits {_as(*guest)}, seen from "
                    f"the side in profile; this person {enjoys}. Both from the waist up. Nobody looks at the camera, nobody else is there.")
    elif owner:
        text.append(f"Add exactly one person, only once, standing inside behind the counter: {_as(*owner)}. This person {works}. Seen from the waist up across the counter. Nobody else is there.")
    elif guest:
        text.append(f"Add exactly one person, only once, right across the counter from us, leaning on it, facing us: {_as(*guest)}. This person {enjoys}. Seen from the chest up. "
                    "Nobody else is there, the street behind is empty.")
    text.append("Everybody stands in the same light and the same air, lit by the warm lantern. Anime film still, soft cel shading, thin lines, as in image 1. No text, no tattoos.")
    return " ".join(text)
