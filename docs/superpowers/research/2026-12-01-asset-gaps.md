# Asset gaps audit (2026-12-01)

Owner question: is anything else needed for the characters, locations, environments, or images in general? These are
findings from the code and data. Nothing here is built yet: ask first.

## Characters
1. **Nine cast members aren't in the game's world.** The world bible has 12 NPCs. Akira, Ayame, Daichi, Goro, Kaede,
   Mei-lan, Shinji, Yuki and (as an NPC) Rin have designs, sheets and kept stills but no `[[npcs]]` entry. The narrator
   can't bring them into play; they exist only in the studio. Fix: a world card each (where, when, ties, voice), drawn
   from their bibles, which the owner keeps or rejects.
2. **The new cast:** Asuka, Ryo and Tomo are queued (candidates, then the gallery pick, then sheets), and they need
   world cards as well.
3. **Character LoRAs** were trained on the old sheets, with tattoos and mechanical eyes. Retrain them from the new
   house-style sheets (on the post-refresh checklist).
4. **Expression portraits for play:** the game shows one portrait per NPC (`character_art`). The sheets already hold
   six moods per character. Exporting a few (neutral, angry, smile) would let the conversation panel react.
5. **The cast group photo** (an old owner goal): one still with everyone, once the sheets settle.

## Locations and environments
6. **Thirteen of sixteen places have art but no design.** Security command, courier depot, junkyard workshop, torite
   office, shrine, bike shop, stacked block, gang office, pachinko back room, streaming studio, club stage, off-ramp
   garage and capsule tower have only a picture. They have no establishing, alternate or mood keys, and no empty
   plates, so they can't be staged for scene stills or shorts. A design pass would give each plates and a
   furniture/scale reference.
7. ~~Two places have no exported art~~ Correction, same day: "Hoshikawa house" and "Harbor danchi" already resolve
   to old-family-house.jpg and danchi-block.jpg through their aliases. The audit matched only on file names.
8. **Night only:** the owner rejected daytime. Weather and late-night variants (rain, fog, 3 am empty streets) would
   suit the night-only rule and the loops.

## Images in general
9. **Menu and loop backgrounds:** four are kept. More districts would follow the same recipe (Wan 2.2 loops, local).
10. **Item and chrome icons:** the chrome catalog (11 items) and inventory have no pictures. Small icons in the house
    style would help the sheet and the offer card.
11. **A Train mode for scenes:** "practice and make" waits for the hero-still pipeline. Once it exists, Train can make
    finished stills overnight, for the owner to pick from.
