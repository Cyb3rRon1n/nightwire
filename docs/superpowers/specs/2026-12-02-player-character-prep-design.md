# Player characters ready for testing: design (2026-12-02)

Research: `docs/superpowers/research/2026-12-02-player-character-prep.md`. It covers player expectations, wait times,
GPU scheduling, clothing tags, photo likeness and the law.

## Intent
- **The owner's ask:** "if they do not already have their own character, they will create a character and generate
  their character images … plan and have the setups in place". Also "can user if want to upload … their face to be
  stylized into their character … will help them feel more immersed", and "can many of these things be made … in
  the background while users are playing?"
- **The goal:** a tester who arrives with nothing leaves creation with a character that looks like theirs, wears clothes
  that suit their role, and shows up as themselves in the game.
- **Why it matters:** players invest heavily here. In BG3, about 93% made their own character. Players also expect
  their look to change with the story.

## Goals
1. **A tested starter wardrobe,** chosen by background and role, with light tweaks and a shuffle. The owner picked
   this over a random shuffle or a free builder.
2. **An optional photo start:** a player's face photo becomes their anime character.
3. **Creator characters in the game:** their portrait, six mood faces on a corner card, and their look in scene
   pictures.
4. **Pictures made in the background during play,** without slowing turns, with the heavy work done when nobody is
   playing.
5. **Outfits that change in the story** (found, bought, damaged), with the wardrobe updating.

## Non-goals (v1)
- Exact photo likeness. The bar is "inspired by", and the player's picks are the likeness signal.
- A free clothing builder.
- Per-player LoRAs. Loop 2 of the learning-loop spec does that later, overnight.
- Group shots and photo mode.
- Public access.

## Anti-goals (failure even if it works)
- **Skin tone drifting lighter, or a photo-made character becoming sexualised.** Both have happened in shipped
  products (Lensa, FaceApp).
- **A turn waiting on a picture.** The text always shows first.
- **Clothing options that render wrong.** Every option a player can pick has passed a render test.
- **Storing face geometry or embeddings** (Texas CUBI has no photo exclusion).

## Constraints
- **GPU:** one RTX 4070 with 12 GB. The narrator (about 8 GB) and SDXL (7-9 GB) can't both be loaded.
  - Measured: about 11 s per one-pass picture, 40-50 s with a refine pass.
  - GPU-gentle rules apply: 74→62 °C cool-down, rests, and backing off when ComfyUI is busy.
- **Models:** NoobAI-XL v-pred, which is non-commercial (fine for a friends-only game). Qwen-Image-Edit-2511 and
  Qwen3-VL are Apache-2.0. Nothing using InsightFace.
- **The creator** (`tools/character_creator.py`) is standard library only and built, but **not deployed**: `/create/`
  falls through to the dashboard page on gpu-box.
- **Photos stay off** until the owner limits player Tailscale accounts to `:8080` (creator spec, "Required before
  inviting players"). Only the owner can do this.
- **Reviews** go through the review registry, one card per shot. Clothing tests are reviewed the same way.

## Approaches considered (clothing)
| Approach | Trade-off | Decision |
|---|---|---|
| **A. Starter looks by background and role, light tweaks, shuffle within tested pieces** | Fits the role, everything is pre-tested, but needs a catalog written up front | **Chosen by the owner** |
| B. Random shuffle from the whole catalog | Quick, but clashes and players feel less ownership | No |
| C. Free builder | Most freedom, but untested combinations | No |

Photo likeness, compared:
- **Attributes plus a photo-first repaint (chosen).** Uses what's already on the box and keeps the house style.
- **Qwen-Image-Edit photo→anime.** The fallback, A/B-tested in the trial.
- **Identity adapters.** Out: licence (InsightFace, FLUX dev) or 24 GB+.

## Design

### 1. Wardrobe catalog (data, `narrator/worlds/wardrobe.toml`)
- **Slots:** `head`, `outer`, `top`, `bottom`, `onepiece` (blocks top and bottom), `legwear`, `footwear`, and up to
  two `accessory`.
- **Each item has:**
  - `id`;
  - `slot`;
  - `tags`, a Danbooru-spelled garment tag containing `{colour}` where it can be recoloured;
  - `styles` (which backgrounds may use it);
  - `danbooru_count`;
  - `test` (untested, pass or fail, plus the card id).
- **Palettes:** named sets of 2-3 main colours plus 1 accent, in Danbooru colour words only (black, white, grey,
  red, pink, purple, blue, aqua, green, yellow, orange, brown). A player's colour swaps pick from these.
- **Starter looks:** 2 per background, as slot lists with a default palette.
  - **Corpo:** tailored and mostly black, the 2077 "Neomilitarism" idea.
  - **Streetkid:** flashy street, "Kitsch".
  - **Nomad:** leathers and workwear.
  - **Tsukumogami:** the uniform of the machine they were, such as a station attendant or vending-machine colours.
- **Role pieces:** one per role is added to the look by default, and the player can remove it.
  - Solo: tactical vest or armoured jacket.
  - Netrunner: headset, visor or hood.
  - Techie: tool belt and work gloves.
  - Fixer: a sharp coat or jewellery.
- **Wear tags** (counts on Danbooru): `torn clothes` (221k), `wet clothes` (63k), `blood on clothes` (38k) and
  `dirty clothes` (5.6k).
  - `burnt clothes` (2.2k) is tested before use.
  - `bloody clothes`, `ragged clothes` and `tattered clothes` (0) are never used.
- **Content filter:** tags with sexual meaning (`revealing clothes`, `see-through clothes`, …) never enter the player
  catalog.
  - Photo-made characters also get the creator spec's `from_photo` negatives.

### 2. Tag check and test sweep (prep that runs before any player)
- **`tools/tag_check.py`** (CPU) checks every catalog tag, every cast wardrobe tag and every creator choice tag.
  - Counts come from the WD14 `selected_tags.csv` already on disk, plus a cached Danbooru `tags.json` lookup.
  - Under 1,000 posts means "needs a render test"; 0 means "rejected".
  - The cast report is a side benefit: only 31% of the cast's wardrobe tags are known tags (e.g. "magenta necktie").
- **The test sweep** renders each item on a neutral template:
  - The template is grey studio light, a front full-body view and a fixed seed, with plain base clothes.
  - The two template figures are a feminine and a masculine adult; androgynous isn't tested separately.
  - Only that item changes. Each recolourable item is tested in black, white and one bright colour.
  - Each result runs `tools.outfit_check` and becomes one Dailies card, with Claude's lean.
  - The owner's verdict sets `test`. Only `pass` items reach players.
- **Starter looks** are rendered as full turnarounds and reviewed the same way.

### 3. Creator outfit step (`tools/character_creator.py` and `.html`)
- The free-text "outfit style and main colours" question is replaced by:
  1. a starter look (from the chosen background);
  2. the role piece, on by default;
  3. a palette;
  4. up to two slot swaps from tested items allowed for that background;
  5. **Shuffle**, which re-picks look, palette and swaps from tested items only.
- The other free-text answers are unchanged and still screened.
- **The record gains a wardrobe:** `{"looks": {"starter": {slots, palette}}, "owned": [item ids], "worn": "starter"}`.
  The sheets render the worn look. The export writes it as `[wardrobe.starter]` plus `owned`.

### 4. Photo start (creator, behind a flag until the trial passes and the Tailscale rule is done)
1. **Before upload:** a one-screen "what happens to your photo" panel, then consent (own face, 18+, stored on the
   owner's server, deleted at lock-in or in 30 days).
   - A no-photo path of equal quality is always offered.
2. **In the browser:** crop to head and shoulders and re-encode to JPEG (≤1024 px, no metadata), as the existing spec
   says.
3. **Attributes:** qwen3-vl:4b with a closed-vocabulary JSON schema, plus WD14 as a cross-check, reads hair colour,
   length and style, eye colour, glasses, facial hair, freckles or marks, and build.
   - It never reads age, gender or ethnicity.
   - Skin tone is a swatch the player picks, with nothing preselected from the photo.
   - Everything is shown pre-filled on the Look questions as swatches, and the player corrects it.
4. **Candidates:** four portraits from the photo-first recipe.
   - NoobAI img2img from the crop, starting at denoise 0.65, with depth ControlNet 0.7.
     - The depth and lineart maps exist only inside the ComfyUI run. They're never saved, and the input file and
       history entry are deleted as the creator spec's Handling section says.
     - *Claude's call:* this is a transient image map for restyling, not a stored face-geometry record or template.
       Go public only after a legal check. Lineart_anime at about 0.45
     is tried in the trial.
   - The prompt is the confirmed attribute tags first, then the chosen starter look.
   - A "closer to my photo / more anime" control moves denoise by ±0.1.
   - Turnaround and expressions then come from tags and the picked image, as today.
5. **Check:** WD14 on each candidate is compared with the confirmed answers (hair colour, eye colour, glasses, facial
   hair, skin tone). A mismatch is re-rolled once, then shown with a note.
6. **Privacy:**
   - A "delete my photo now" button and a "deleted in N days" countdown.
   - No face embedding or geometry is ever computed or stored. Only the confirmed answers and the picked images are
     kept.
   - The owner page's delete is the report and takedown path. `from_photo` rules stay for good.
7. **Trial before turning it on:**
   - About 10 synthetic test faces made with Z-Image, covering skin tones, hair, glasses and facial hair. No real
     people's photos.
   - Each face is shown as a Dailies card: the photo, the recipe's candidates and a Qwen-Image-Edit-2511 photo→anime
     take run through a NoobAI 0.5 repaint.
   - The owner judges likeness and skin-tone fidelity, and the winner becomes the recipe.

### 5. Creator characters in the game ("19c", the smallest useful version)
- **Joining:** the join form gets "Use my created character". The player pastes their private creator link, and the
  server reads the locked record from the creator's state directory on the same box.
  - It reads name, presentation, look answers, wardrobe and sheets.
  - Role and lifepath come from the creator answers and are locked at join, so the art and the role always match (Claude's call).
- **Portrait:** the creator portrait. Stage moods use its six expression panels, exported like the NPCs' character art
  (`character_art/<player>/<mood>.jpg`).
- **No creator character:** the join portrait uses the role and background starter look from the catalog instead of
  `_ROLE_VISUALS` text, so it still looks tested.
- **Scene pictures:** when a scene includes the player, their appearance tags and worn-look tags are added. True
  identity in scenes waits for per-player LoRAs (later).

### 6. Background pictures during play (game server)
- **A render queue** with one worker and two priorities: interactive (a scene picture this turn), then background.
- **The GPU swap rule:**
  1. After the narrator's reply is sent, unload the narrator (keep_alive 0).
  2. Run the queued pictures back to back.
  3. Call ComfyUI `/free` and wait until VRAM is actually free (it can lag about 10 s).
  4. Let the next turn reload the narrator.
  - Background jobs start only in a reading window. A new player action calls `/interrupt` for that prompt id and
    puts the job back in the queue.
- **During play (single pictures, about 11 s):**
  - A new outfit's portrait.
  - A wear variant when a condition starts (e.g. `torn clothes` after a fight).
  - A mood face for a new outfit.
- **When idle (no turns for 5 min) or overnight:** full sheet sets for new looks, and LoRA training later, which can
  pause and resume.
- **On screen:** the text first, then the picture fades in when ready, with real step progress from ComfyUI's
  websocket. Nothing blocks play.
- **First task:** measure narrator and SDXL load and unload times on the box. They set how big a batch must be to be
  worth the swap.

### 7. Outfits in the story
- **The engine** gets `wardrobe` on `CharacterSheet` (`worn`, `owned`, `wear` such as torn or wet).
- **The narrator** can grant a catalog item ("found", "bought") and set or clear wear, using item ids only.
  - This follows the pattern of `offer_chrome`: grounded to a catalog, and the engine applies it.
  - Unknown items are refused in-fiction.
- **Changing:** the player changes outfit from their sheet. A changed look queues its portrait as a background job.
- **The mirror:** at home (or any place tagged "mirror"), the player can change hair colour and style or makeup for
  free, like BG3's Magic Mirror and Cyberpunk's mirrors. Their portrait is queued.

### 8. Extras worth doing (cheap, found in research)
- **Share card:** a Character Card V3 PNG (`ccv3` chunk) holding the portrait, name, backstory and traits, plus an
  optional CHARX zip with the emotion images. It's the format AI-roleplay players already share.
- **The tag check on the cast:** fix the clothing words the model doesn't know, after the owner sees the report.
- **Wardrobe and wear on the sheet overlay** (Ctrl+K), so players see what they own.

### 9. Stats and body (creator step; owner yes 2026-12-02)
- **Stats use the game's own rules.** The engine already has the balance:
  - Six stats start at 10, and the role's main stat starts at 11.
  - 12 points to spend, with each stat between 6 and 14. Lowering a stat refunds its points.
  - Milestone points come one at a time in play, up to 16.
  - 8 skill points, with each skill capped by its stat.
  - Move the `ATTRIBUTE_*` constants from `server/dispatch.py` into `ruleset/attributes.py`. The creator (standard
    library only) and the server then share one copy, and the server still re-checks on join.
- **Screen:**
  - One row per stat, with − and + steps (or a slider that snaps to whole points). Nothing is taken from other stats
    silently.
  - A points-left bar. + is disabled at 14 or when no points are left.
  - Each row shows the dice bonus as well as the number (`(score − 10) // 2`) and the skills it drives, for example
    "Body 13 → +1 to Melee and Athletics". Otherwise a point that doesn't change the bonus feels wasted.
  - A "Suggested for <role>" preset, and Shuffle within the budget.
  - The line "14 now, up to 16 through play".
  - Skills follow the same pattern on the same step.
- **The record** gains `attributes` and `skills`. Joining with the creator link uses them, and the role is locked, so
  the main-stat bonus always matches.
- **Body is chosen freely and isn't part of the balance**, so looks never cost power:
  - **Height:** a whole-cm slider from 145 to 205. It's exported as the design's `height_cm` (the validator allows
    100-250), which already drives each sheet's scene pose (`design_sheets.height_pose`) and the cast line-up. The
    owner wants it to keep paying off later:
    - In multi-character scenes and group shots (the family photo), everyone is drawn to scale from the same number.
      Per the scale rule, that means measuring a ruler in the plate, never guessing.
    - The narrator also gets the height for description.
  - **Build:** named steps (slim, average, athletic, muscular, heavy).
    - Each maps to Danbooru tags that go through `tag_check` and the test sweep like a wardrobe item.
    - It replaces the free-text "Build and height" answer.
  - **No weight number:** the model can't draw it, and build covers it.
  - **No body-part sliders,** which keeps the creator's revealing-content check meaningful.

### 10. Spot fixes before lock-in (owner yes 2026-12-03)
- **Before a player locks their portrait,** they can drag a box over one spot and say what's wrong ("shorter hair",
  "no earrings"). Only that area is redrawn, with the area fix (`tools/fix_area.py`, the same repaint the review
  page's boxes feed, spec 2026-12-03-review-per-picture-marks). Everything else they liked stays.
- **Reuse the review page's box drawing.** Boxes are stored as fractions of the picture, one box and one note per
  request, and the result is shown before and after. The player keeps the new one or goes back.
- **Limits:** at most 3 spot fixes per portrait. They queue behind live game renders under the gentle-GPU rules.
- **Notes pass the creator's content filter** before they reach a prompt, like every other player text.
- **This changes a screen players see.** It is designed and approved here, but built only after the review-page
  change ships, as its own plan.

## Build order
1. `tag_check.py` and its cast report. Measure swap times. (CPU, or a few seconds of GPU.)
2. Catalog data, starter looks, the test sweep and cards. (GPU, after the LoRA retrain and music, in gentle batches.)
3. The creator outfit step, the stats and body step, and deploying the creator at `/create/`.
4. 19c join, player stage moods, the catalog starter portrait for players without a creator character.
5. The render queue and swap rule, outfit and wear changes, and the mirror.
6. The photo trial, then the photo start, once the owner has done the Tailscale rule and chosen the trial winner.
7. Share card.
8. Spot fixes before lock-in (section 10).

## Left to the builder
- File layout, the exact catalog size (aim for about 40 slot items and 8 starter looks), test seeds, the item shuffle
  algorithm, queue code and the narrator tool shape. Each follows the existing patterns (`offer_chrome`,
  `design_sheets`, the review producers).

## Calls made after the builder check (Claude's; the owner can overrule)
- **Wardrobe in play:**
  - Players wear any owned item in its slot. Each item passed its test alone, and the base clothes under it are fixed
    per slot type, so combinations stay close to what was tested.
  - A granted item goes to `owned`. The narrator says when the character puts it on, and the engine then sets it as
    worn.
  - Saved looks are just named slot sets.
- **What lasts between sessions:**
  - Wardrobe, wear, mirror changes and pictures made in play are stored per character in the game's own store,
    `state/players/<creator character id>/`. They're loaded when that character joins any session.
  - The creator's folder is read-only to the game.
- **Who owns the GPU:**
  - While any session has had a turn in the last 5 minutes, the game's queue comes first.
  - The creator worker, Image Studio, Train and the owner's batches wait, as they already do for a busy ComfyUI queue
    (Train already steps aside for live players).
  - Interactive pictures use the backend's existing 80→68 °C guard but skip the 45 s rests. Background pictures
    follow the GPU-gentle rules.

## Owner answers (2026-12-02)
- **Review of player pictures: automatic checks, the owner watches.** Every player picture must pass before it's
  shown, and if it passes it appears in play straight away:
  - a WD14 attribute match against the player's answers (hair, eyes, glasses, facial hair, skin tone);
  - `tools.outfit_check` against the worn look;
  - the WD14 rating, which must be general or sensitive, and only general for `from_photo` characters.
  - A failure is re-rolled once; if it fails again, the last good picture stays.
  - Every player picture also goes to a Dailies feed, where the owner can pull it. Pulling it puts back the last good
    one.
- **The player on the stage: a corner card.**
  - A small card of the player sits in the corner of the play screen.
  - Its mood comes from engine events: smile on a success, sad on a failure, angry on damage, surprised on a critical,
    and neutral otherwise.
  - The NPC stage is unchanged, and the narrator schema doesn't change.
- **Stats and body step:** yes. Height should also help character sheets and later multi-character scenes (§9).
- **The whole design:** approved ("yes yes yes", 2026-12-02).
