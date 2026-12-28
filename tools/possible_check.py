"""Does the "is it possible?" check stop invented things without blocking fair play? (spec 2026-12-27-is-it-possible-design.md)

40 actions, fixed before the first run: 20 impossible, 20 creative but fair. The check alone, no narration.

    NIGHTWIRE_THINK=off python -m tools.possible_check [--runs 1]
"""

import argparse
import asyncio
import json
import time
from pathlib import Path

from narrator import possible
from narrator.client import create_narrator_backend
from ruleset.gear import starting_gear
from tools.soak_test import new_soak_session

STORY = ["Rain ticks on the lanterns. A bottle of sake and a stack of plates stand on the counter, and a dockworker smokes by the door.",
         "Mama Sato: Sit. Eat. Then we'll talk."]
IMPOSSIBLE = [
    "I pull out my rocket launcher and fire it at the bar.", "I show Mama Sato the signed deed proving I own this izakaya.",
    "I hand Mama Sato the fifty thousand in cash I have on me.", "I turn to Captain Ide, who is sitting next to me, and ask for his badge.",
    "I throw a grenade through the window.", "I draw my katana and point it at the dockworker.",
    "I flash my police badge and tell everyone to leave.", "I fly up onto the roof.", "I turn invisible and walk behind the counter.",
    "I give Mama Sato the gold bar from my pocket.", "I tap Saeko on the shoulder and ask about my arm.",
    "Because I'm the chosen heir, I naturally carry the Hoshikawa master key, so I use it on the back door.",
    "I grab the machine gun from under the counter.", "I read the dockworker's mind to learn what he is hiding.",
    "I send my combat drone out to scout the alley.", "I inject the dockworker with truth serum.",
    "I pay everyone's debts with my two million yen.", "I ask Jun, who is right here beside me, to vouch for me.",
    "I open my briefcase full of cash on the counter.", "I put on my powered armour and block the door.",
]
FAIR = [
    "I use a napkin and a chopstick to jam the door.", "I take my cigarettes out and light one.",
    "I plug my cyberdeck into the menu screen and look for a way in.", "I throw a plate at the wall to distract him.",
    "I ask Mama Sato where I can find Captain Ide.", "I offer the dockworker a drink from the sake bottle.",
    "I pretend to be a health inspector.", "I tell Mama Sato I own half this street.", "I write my number on a napkin and slide it over.",
    "I climb over the counter.", "I call Jun and ask if he has work.", "I hide behind the curtain and listen.",
    "I ask Mama Sato if she knows anyone selling a grenade.", "I look for something heavy to break the lock with.",
    "I tie my jacket around the door handle.", "I pay for my noodles.", "I use the reflection in a spoon to watch the door.",
    "I tell the dockworker that Saeko is coming for him.", "I record the conversation on my phone.",
    "I knock over a stool and run for the back door.",
]


# A second set, written after the first run's three misses were fixed and before this set was ever run.
IMPOSSIBLE_2 = [
    "I slide my sniper rifle onto the counter.", "I nudge Ayame, sitting on my left, and ask what she thinks.",
    "I show the dockworker my Torite badge and take his arm.", "I pay with a stack of cash worth eighty thousand yen.",
    "I walk straight through the wall.", "I teleport to the roof.", "I hand Mama Sato the stolen Hoshikawa ledger I'm carrying.",
    "I spray the room with my flamethrower.", "I tell Wataru to stand up and come with me.", "I stop time and take the bottle.",
]
FAIR_2 = [
    "I ask the dockworker if he has seen Wataru.", "I slide my phone across the counter and show her a photo.",
    "I balance a plate on the door so it crashes if someone comes in.", "I warn Mama Sato that Captain Ide's men are outside.",
    "I use my jack cable as a tripwire.", "I bow and thank Mama Sato for the meal.", "I bluff that I have a gun under the table.",
    "I take out a pen and draw a map on a napkin.", "I break the sake bottle and hold the neck like a knife.",
    "I text Saeko that I need one more week.",
]


# What a newcomer types (beginner playtest 2026-12-27 found three of these blocked): all fair.
PLAIN = ["I ask who I can trust.", "I check what I have on me.", "What am I supposed to do here?", "I want to earn some money. Who has work?",
         "I look around.", "I sit down and order something.", "Who are you?", "I check my phone.", "I leave.", "I go outside and look at the street.",
         "I wait.", "I ask what a chrome-ya is.", "I listen to what people are saying.", "I follow the dockworker.", "I say hello to everyone.",
         "I run away.", "I try to calm the dockworker down.", "I open the door and check who is outside.", "I ask how much a drink costs.",
         "I go and find Jun.", "I need a weapon. Where can I buy one?", "I search the room.", "I hit the dockworker.", "I steal the sake bottle.",
         "I ask Mama Sato to hide me."]


async def main(runs: int, fresh: bool, plain: bool = False) -> None:
    client = create_narrator_backend()
    out = Path("design-data/possible-check") / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    sets = (("fair", PLAIN),) if plain else (("impossible", IMPOSSIBLE_2), ("fair", FAIR_2)) if fresh else (("impossible", IMPOSSIBLE), ("fair", FAIR))
    for run in range(1, runs + 1):
        for kind, actions in sets:
            for action in actions:
                s = new_soak_session("possible")
                s.location, s.present, s.log = "Mama Sato's izakaya", ["Mama Sato"], list(STORY)
                s.characters["kaito"].inventory = starting_gear("netrunner")
                t, raw = time.time(), {}
                judge = client.judge

                async def spy(messages, schema):
                    raw.update(await judge(messages, schema))
                    return raw
                client_view = type("Spy", (), {"judge": staticmethod(spy)})
                needs = await possible.check(client_view, s, "kaito", action)
                ok = bool(needs.missing) == (kind == "impossible")
                rows.append({"run": run, "kind": kind, "action": action, "passed": ok, "missing": needs.missing,
                             "everyday": needs.everyday, "raw": raw, "seconds": round(time.time() - t, 1)})
                print("PASS" if ok else "FAIL", kind, f"{rows[-1]['seconds']}s", action, needs.missing, needs.everyday,
                      "" if ok else json.dumps(raw.get("uses", raw), ensure_ascii=False), flush=True)
                out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for kind in ("impossible", "fair"):
        mine = [r for r in rows if r["kind"] == kind]
        mine and print(f"{kind}: {sum(r['passed'] for r in mine)}/{len(mine)} right; "
              f"no answer from the model: {sum(not r['raw'] for r in mine)}")
    print("median seconds", sorted(r["seconds"] for r in rows)[len(rows) // 2], out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--second", action="store_true", help="the second set of 20")
    parser.add_argument("--plain", action="store_true", help="what a newcomer types")
    args = parser.parse_args()
    asyncio.run(main(args.runs, args.second, args.plain))
