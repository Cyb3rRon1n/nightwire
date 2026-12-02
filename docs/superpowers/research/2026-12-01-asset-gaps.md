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

## Follow-up research (2026-12-02, one researcher pass)
[V] = source read; [I] = inference. All local, 12 GB.
1. **Music is the biggest gap** (no music, ambience or SFX today; text-first games lean on sound).
   - ACE-Step 1.5 base: MIT on the model card, runs in under 4 GB ([paper](https://arxiv.org/abs/2602.00744),
     [card](https://huggingface.co/ACE-Step/acestep-v15-base)) [V].
   - The weights repo's licence files are inconsistent ([discussion](https://huggingface.co/ACE-Step/Ace-Step1.5/discussions/27)) [V].
   - Plan: 6-8 instrumental loops (menu, calm, tense, chase, per district). It is already the roadmap's "Phase 1 music".
2. **Ambient beds** (rain, neon hum, train, wind, crowd), per place and weather.
   - A CC0 library (Freesound CC0) avoids model licence risk [I].
   - MMAudio's weights are CC-BY-NC ([repo](https://github.com/hkchengrex/MMAudio)) and TangoFlux is non-commercial [V].
     Both are fine only while Nightwire stays private.
3. **Mood portraits in conversation:** the six expressions per state already exist, so this is wiring (the referee
   or narrator gives a mood, and the panel swaps the portrait), not generation [I]. Cheapest high-value item.
   - No study isolates VN expression sprites; the case is genre convention (VA-11 Hall-A, Disco Elysium) [I].
4. **Cutouts** (transparent portraits and props):
   - BiRefNet code is MIT; check the weights card ([repo](https://github.com/ZhengPeng7/BiRefNet)) [V].
   - RMBG-2.0 is CC BY-NC ([card](https://huggingface.co/briaai/rmbg-2.0)) [V]: skip it.
5. **In-game scene images on the approved place recipe** (open roadmap item), with weather and late-night variants
   by low-denoise img2img from the designed places. No new model [I].
6. **Chrome and item icons:**
   - LayerDiffuse is Apache-2.0 ([repo](https://github.com/lllyasviel/LayerDiffuse)) [V]; its SDXL VRAM is unchecked.
   - Fallback: SDXL on flat grey plus a BiRefNet cutout [I].
7. **UI sounds:** a CC0 pack (click, clock tick, alert). Not worth generating [I].
8. **Group photo:** after the LoRA retrain; marketing, not gameplay [I].

**Evidence:**
- Sound raises immersion: [Applied Sciences 2024](https://doaj.org/article/ddde88ba732a4177853dd2f4b4cbd6a6) found
  character and ambient sounds affect immersion and fun [V, summary].
- One 2020 study found no effect from dissonant music, so the evidence is mixed [V, summary].

**Skip:** generated vocals, per-expression video, per-line SFX generation.
