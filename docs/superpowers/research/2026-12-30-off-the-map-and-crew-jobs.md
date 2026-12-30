# Off the map, and jobs for a crew (2026-12-30)

Owner: does the map change per place, what happens when a player leaves the set places, and does a team objective work?

## What others do
- Dungeon World lists "draw maps, leave blanks" as a GM principle, and says any newly described place gets added to the map:
  https://roll20.net/compendium/dw/Rules:The%20GM (search summary; page not read in full)
- Blades in the Dark: setting up a friend improves their roll; in a group action everybody rolls and the best result counts:
  https://roll20.net/compendium/BITD/Rules:Teamwork (search summary)
- Heist play has to give characters reasons to split up: https://aonprd.com/Rules.aspx?ID=2154 (search summary)
- Not checked: Ironsworn/Starforged waypoints, The Sprawl's legwork.

## What we built
- `narrator/found.py`: a place the player's own words go to, and the referee reports, is kept with its district and first description
  (at most 24). It can be returned to and is on the map. Not during a written night or a fight.
- The map: the city diagram stays; the chosen district opens its own street with known, own and found places, and blanks.
- `umeko` in `nights.toml`: three jobs any player can take, a friend's success eases the next, everybody crosses the yard and the best
  roll counts, nobody can sell the others out alone, an absent friend holds nobody up.

## The table seen from above (owner's idea, same day)
- Fate uses zones, blocks of space, in place of squares; fans call it halfway between a battle map and imagination:
  https://slyflourish.com/fate_style_zones_in_5e.html , https://fate-srd.com/fate-system-toolkit/zones (search summaries)
- Investigation: a needed clue is found by whoever looks in the right way (https://pelgranepress.com/2017/09/29/gumshoe-rules-summary/), and
  every conclusion wants three clues (https://thealexandrian.net/creations/misc/three-clue-rule.html) (search summaries).
- No source found for a clue map template; that part is our own design.
- Built: `[night.plan]` + `FloorPlan.tsx`, first at the Ōgane precinct. Next: a crime scene with at least three clues in the room.
