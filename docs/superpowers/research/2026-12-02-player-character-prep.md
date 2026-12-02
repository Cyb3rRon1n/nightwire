# Research: what player characters need, and what can be prepared (2026-12-02)

The owner asked: "plan for testing … if they do not already have their own character, they will create a character and
generate their character images … knowing what is needed can you plan and have the setups in place … clothing … starter
clothing or just shuffled random choice … research into these things as well as … things that users will likely want
… can many of these things be made or processed in the background while users are playing? research heavy".

Three researcher passes (two rounds each), plus measurements on our own box. [V] means seen in a source or measured;
[I] means inference.

## Where we are today (read from the code)
- **The character creator** (`tools/character_creator.py`, spec 2026-11-01) is built and live at `/create/`. It asks the
  player questions and shows four candidates, which they can redo without limit. On lock-in it renders a turnaround, six
  expressions (Neutral, Smile, Angry, Surprised, Sad, Smirk) and a colour guide.
  - It records one outfit: the "outfit style and main colours" answer becomes a single tag bundle.
- **The game doesn't use creator characters yet.**
  - At join, `server/portrait.py` makes its own portrait from role and lifepath only.
  - Scene pictures pass the portrait as a "reference", but the ComfyUI backend ignores references (IPAdapter failed on
    v-pred), so the player is not themselves in scenes.
  - The ROADMAP calls this link "19c designs in play". It isn't built.
- **The character sheet** (`engine/character.py`) has `inventory`, `chrome`, `conditions`, `humanity` and
  `presentation`, but no outfit or wardrobe.
  - NPC designs already have wardrobe states (`[wardrobe.signature|work|offduty]`), each with its own sheets.
- **The GPU is shared by switching.** The narrator and TTS are unloaded before every picture (`server/narration.py`),
  so pictures and narration never run at the same time.

## Measured on our 4070 (ComfyUI history, last 600 jobs) [V]
| Job | Count | Median | Fastest |
|---|---|---|---|
| One pass, 28 steps, 1024×1024 | 416 | 10.8 s | 10.6 s |
| One pass, 28 steps, 832×1216 portrait | 76 | 11.6 s | 10.5 s |
| Two passes (refine), 48 steps, 1216×832 | 67 | 50.2 s | 35.4 s |
| Two passes, 48 steps, 1024×1024 | 29 | 42.0 s | 39.0 s |
- These are warm times with the model already loaded; a swap adds model load time.
- So a single mood portrait or outfit view fits in a player's reading time. A full sheet set (turnaround, expressions,
  colour guide, close-ups) is minutes and belongs to creation time or idle time.

## Clothing words the model knows [V, measured]
- The WD14 v3 tag list on disk (`selected_tags.csv`, 8,106 general tags, each on at least 611 Danbooru posts) is a
  cheap stand-in for "the model learned this tag".
- **Only 167 of the 529 wardrobe tags in our cast's designs (31%) are on that list.**
  - "magenta necktie" isn't a tag, while "pink necktie" (5,800) and "purple necktie" (6,504) are. That may be part of
    Hachi's tie trouble.
  - "black boots", "black cargo pants" and "black tights" are also missing; Danbooru words most of these differently
    (e.g. "black footwear", "black pantyhose") [I].
- Live Danbooru counts (`tags.json`, second pass) for wear states [V]:
  - `torn_clothes` 221,016, `wet_clothes` 63,261, `blood_on_clothes` 37,679, `dirty_clothes` 5,607, `torn_jacket`
    2,671, `burnt_clothes` 2,253 and `stained_clothes` 1,449.
  - `bloody_clothes`, `ragged_clothes` and `tattered_clothes` have 0 posts.
  - Some clothing tags carry sexual meaning (`revealing_clothes`, `see-through_clothes`), so the player catalog
    filters them.
- WD14-list counts (older snapshot): "torn clothes" 120,399, "wet clothes" 43,081, "dirty clothes" 2,537, "burnt clothes" 1,436, "hoodie"
  106,750, "track jacket" 31,226, "cropped jacket" 35,199, "pencil skirt" 31,468, "tactical clothes" 2,427,
  "mouth mask" 21,658, "goggles" 49,836.
- Missing: "bloody clothes", "techwear", "labcoat", "visor".
- A missing tag can still work, because the text encoder reads plain words. It is a flag to test, not a ban [I].
- The NoobAI card and community notes say concepts with about 100+ images train reliably; there's no official minimum
  for clothing tags [V, weak: civarchive NoobAI page].

## What players expect for their own character
- **Creation matters to players.** In BG3, about 93-94% of players made their own character instead of an Origin, and
  players spent 71.6 million hours in the creator [V: PC Gamer, GamesRadar anniversary stats].
- **Their look changes with the story.**
  - BG3's free Magic Mirror (patch 3) lets players change their look after major acts [V: GamesRadar, GamerGuides].
  - Mods that unlock every camp outfit and dye from the start show people want outfit choice early [V: Nexus 6175].
  - Cyberpunk 2077 has free mirrors for hair, makeup and piercings, and a 6-outfit wardrobe that doesn't change stats
    (patch 1.6, not 1.5) [V: PushSquare, GamesRadar].
- **Starting clothes come from background.** In Cyberpunk 2077 each lifepath has its own clothes: Corpo a blazer and
  slacks, Street Kid a tattered crop top and tank top, Nomad a vest [V: Game8].
  - D&D and Cyberpunk RED use kits by role [I].
  - Cyberpunk RED has 10 fashion styles. Fan summaries name Bag Lady Chic, Gang Colors, Generic Chic, Urban Flash,
    High Fashion, Nomad Leathers and Businesswear [V, secondhand]. 2077 has Kitsch, Neokitsch, Neomilitarism and
    Entropism [V: Shacknews].
- **Sprite sets** (visual novel packs): 3 to 20 expressions, commonly 6-15, and 1 to 4 outfits. Every expression keeps
  the same framing so a swap doesn't jump. Full sprites are about 1080 px tall [V: itch.io packs].
- **Expression labels.** SillyTavern's classifier defaults to 28 labels but can use a 6-label set, and it has a
  fallback image for missing ones [V: SillyTavern docs].
- **Sharing.** Character Card V3 is the shared format of AI-roleplay communities.
  - It is a PNG holding the card JSON in a `ccv3` chunk, or a CHARX zip whose `assets` include `icon` (main) and
    `emotion` images named by emotion, with `neutral` as the default [V: V3 spec].
  - chub.ai has 60,000+ cards [V, weak].
- **Photo mode is heavily used where it exists:** Ghost of Tsushima players took 15.5 million photo-mode shots in 10
  days [V: DualShockers].
- **Companion apps.**
  - Nomi's "selfies" match the current scene and clothing; Kindroid's take a typed prompt [V, weak].
  - Inconsistent likeness is a top complaint in these apps [V, review blogs].
- **Other AI RPGs.** Friends & Fables makes a portrait with an editable sheet. AI Roguelite illustrates every entity
  [V: their pages]. No product documents how it schedules images.
- **VTT sizes.** Tokens are 280 px (Roll20) or 200-400 px (Foundry) [V: their guides].

## Waiting
- Nielsen's limits are 0.1 s, 1 s and 10 s. Past 10 s, show percent done and allow cancel; image generators often miss
  even sub-minute targets [V: NN/g 2023].
- **Game loading:** quality of experience falls clearly as loading grows, with prior work putting the line near 10 s
  [V: Claypool et al., FDG 2024]. In an 84,324-player experiment, longer loading cut daily play by up to 30.8%
  [V: Kyushu, EurekAlert].
- **Skeleton screens** didn't beat spinners in Viget's test (n=136) [V]. What helps is real progress and useful content
  meanwhile [I].
  - Progress bars that speed up toward the end feel faster [V: Harrison et al. UIST 2007].
- So waiting is fine at creation, where players expect it. In play, never block a turn on a picture: show the text
  first, then the picture when it's ready [I].

## Running pictures while people play
- **Ollama, read from source** [V]:
  - `OLLAMA_MAX_LOADED_MODELS` defaults to 0 (auto); `OLLAMA_KEEP_ALIVE` defaults to 5m.
  - A model that doesn't fit is queued and something is evicted for it. That blocks all other requests, waits up to
    5 s for GPU memory to report free, and on an out-of-memory load evicts everything and retries once.
  - So keep unloading on purpose (keep_alive 0) rather than trusting auto-eviction.
- **ComfyUI, read from source** [V]:
  - `/interrupt` sets a flag; the sampler stops at its next step, and it can target one prompt_id. It doesn't free
    VRAM.
  - `/free` is handled by the worker loop. Memory may take up to about 10 s to come back, so check before loading the
    narrator.
- **Load times** [I]: about 5-12 s for a 12B model and 2-6 s for SDXL from page cache. Measure ours before relying on
  them.
- **LoRA training can pause** [V: sd-scripts docs].
  - kohya `--save_state`/`--resume` restore optimizer state and step.
  - Newer releases list run-time `pause`/`resume` "to free the VRAM for a while" (check our version).
  - A guide claims 30 min for a NoobAI v-pred LoRA on a 4070 Super with 12 GB via OneTrainer [V title, details
    unverified].
- **Others don't overlap work.** SillyTavern's interactive image mode stops the text reply and draws instead, so it
  blocks [V, DeepWiki summary].
- **The policy that follows** [I]:
  1. The GPU has one owner at a time.
  2. The narrator stays loaded by default.
  3. Pictures run in batches during a player's reading time, interactive ones first. Each batch costs two swaps, so
     never one swap per picture.
  4. A new player action interrupts background work at the next step; the job goes back in the queue.
  5. Long work (full sheet sets, LoRA training, outfit sets) runs when no one has played for 5 minutes, or overnight.
     It saves state often so it can pause.

## Clothing data
- **Slots beat whole presets for change over time** [I, from wildcard practice]: head, outer, top, bottom or one-piece,
  legwear, footwear, and up to 2 accessories, plus a palette.
  - A one-piece blocks top and bottom.
  - A preset is just a saved set of slot items.
  - Dynamic Prompts wildcards use one item per line per file [V: sd-dynamic-prompts SYNTAX.md].
- **Colour.** Put the colour inside the garment tag ("black cropped jacket"), use the Danbooru spelling, and keep 2-3
  main colours plus one accent [V: Illustrious guide on colour compounds; rest I].
- **Pre-testing.** Render each catalog item on a fixed seed and template with only that item changed (XYZ-plot style)
  [V: SD.Next and RunDiffusion docs], then review it. Only items that pass reach players.

## Second-pass additions
- **Licence (a known blocker, now confirmed).** The NoobAI-XL 1.0 card prohibits "any form of commercialization",
  including model-generated products, and asks that derivatives be shared [V]
  (https://huggingface.co/Laxhar/noobai-XL-1.0). The v-pred card lists `fair-ai-public-license-1.0-sd`.
  - A friends-only game on the tailnet is fine.
  - Anything paid or public needs the full licence read, or another model.
- **Tag order** on the NoobAI card: subject (1girl), character, series, artist, special, general tags, other [V].
  Outfit tags go in the general block, and the quality prefix stays the same so only the outfit changes [I].
- **BREAK chunks against colour bleed are contested.** One guide calls it a myth outside regional prompting [V:
  rentry fluffscaler-duos]. Treat it as an A/B test only.
- **Default outfit plus alternates on one character.**
  - Genshin keeps the default outfit and switches alternates on the character's own outfit screen [V: Game8].
  - Picrew links colours across parts so one palette recolours several slots [V: Picrew support].
  - Both match "wardrobe states on one character, with a palette" [I].
- **Cyberpunk 2077 styles** are Kitsch, Entropism (the poorest, whatever they find), Neomilitarism (wealthy, mostly
  black, tailored) and Neokitsch (kitsch plus luxury) [V: Shacknews].
  - RED's full 10-style list wasn't confirmed from a reliable source.
- **D&D 5e** backgrounds each grant one clothing tier (common, traveler's, fine or costume) [V: SRD prices; fan
  background lists]. That suggests mapping each role and lifepath to a starting tier and style [I].

## Photo to character (owner asked 2026-12-02: "can user if want to upload portrait or image of their face to be stylized")
- **Methods, licence first:**
  - InfiniteYou is out: its weights are CC BY-NC 4.0 and it pulls InsightFace AntelopeV2 [V].
  - FLUX Kontext dev, InstantCharacter and DreamO are out: they're on FLUX.1-dev, which is non-commercial, and
    InstantCharacter needs about 24-45 GB [V].
  - OmniGen2 is Apache-2.0 but about 17 GB and not our style [V].
  - USO, EasyRef and Arc2Face are unchecked or likely ArcFace-based, so they're excluded [I].
- **What we have, checked on the box [V]:**
  - Qwen-Image-Edit-2511 (`license:apache-2.0`, Q4_K_M GGUF installed).
  - qwen3-vl:4b in Ollama (Qwen3-VL is Apache-2.0).
  - NoobAI ControlNets: depth, lineart_anime (`license:other`), tile, openpose, union promax.
  - noobIPAMARK1 gave no visible change in the hero face pass (2026-11-30).
  - The community "Transform into anime" LoRA for 2511 is gated (401), so it isn't usable.
- **Mainstream recipe:** photo img2img with depth ControlNet. One community report says depth beats lineart and
  softedge for restyling [V, anecdote, civitai 2244001]. That matches our photo-first recipe, which repaints at 0.70
  with depth 0.7.
- **Likeness:**
  - Recognition falls as stylization rises [V: "The impact of stylization on face recognition"].
  - Identity metrics for stylized faces don't match people's judgement [V: StyleID, arXiv 2604.21689], so there's no
    automatic likeness score.
  - What carries "it's me" in anime is mostly hair (colour, length, style), glasses, facial hair, skin tone, face shape
    and marks [I].
- **Checking attributes:** run WD14 on each output and compare hair, eyes, glasses and facial hair with the confirmed
  answers. That catches wrong eye colour, which was Qwen's failure on our box [I].
- **Bias:**
  - VLMs carry skin-tone bias [V: GRAS, arXiv 2410.13146].
  - Lensa users reported lightened skin, and one said it can be "very damaging to the self-esteem of Black women and
    girls" [V: AFP via Yahoo].
  - FaceApp apologised for its 2017 "hot" filter [V: TechCrunch].
  - So skin tone is a swatch the player picks, and the photo never overrides it [I].
- **Sexualisation:** the MIT Technology Review reporter got 16 topless and 14 "extremely skimpy" avatars out of 100
  from clothed selfies in Lensa [V: Business Insider, PetaPixel]. Our `from_photo` rule (always clothed, safe rating)
  is right.
- **Products:**
  - Meta Avatars offers "Create from selfie" or "Create manually", then customising; the selfie data is deleted after
    the final pick, fully within 14 days [V: Meta help and AutoGen notice].
  - Zepeto and Bitmoji start from a selfie, then let you edit face parts, hair and skin tone [V, secondary].
  - AgileAvatar's study found selfie-made avatars "close to" manual ones on identity, with manual creation "laborious"
    [V: arXiv 2211.07818].
  - Ready Player Me shut down on 31 Jan 2026 after Netflix bought it [V: TechCrunch], so don't build on a third-party
    avatar API.
- **Law (research, not legal advice):**
  - GDPR Recital 51: a photo is biometric data only when processed by technical means for unique identification [V].
    Stylization is ordinary personal data: consent, minimisation, a retention limit, erasure [I].
  - Illinois BIPA excludes "photographs or information derived from photographs", but courts are split, and Lensa was
    sued [V].
  - Texas CUBI §503.001(a) covers a "record of hand or face geometry" with no photo exclusion, and requires
    destruction within a year [V].
  - So never compute or store a face embedding or face geometry [I].
  - TAKE IT DOWN Act duties started 19 May 2026: a notice-and-removal path with 48-hour removal of non-consensual
    intimate images [V: FTC]. The clothed-only rule and a report and delete path cover it [I].
