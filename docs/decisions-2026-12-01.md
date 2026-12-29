# Decisions made on 2026-12-01, and why

This is a running list for the owner's honest review at the end ("do what you think is right or better"). Each line
gives the call and the reason. Where a character note sits on its review card, the card has the detail
(`design-data/bibles/<who>-decisions.md`).

## Owner calls (for the record)
- **Kept library stills are the source of truth.** Sheets and details follow them.
- **No tattoos on any character.**
- **The house drawing style is the Hachi/Kaede look,** and the owner said to go with my picks.
- **Re-roll Rin in the house style.**
- **Train:** a spec after the cast refresh. Runs are local, and the owner approves every change.

## Character details changed to match the kept stills
- **Yuki and Kenji:** mechanical eyes removed. They came out on a different side or in a different colour each
  render. Both kept stills show two plain eyes. Kenji's "Static" canon line still names the eye, so it now reads as a
  hidden implant.
- **Kenji:** "shirtless" added to the negative. His close-ups came out shirtless.
- **Daichi:** brown, olive, khaki and green jackets are in the negative. The close-ups drew brown; the kept stills show
  a black bomber.
- **Jun:** "spiked hair" replaced with a slicked-back low ponytail, which matches his kept stills and portraits.
- **Old Hara:** the signature apron is green, with yellow gloves, and glasses are in the negative so only the monocle
  shows. The apron had no colour, so the sheets drew it white.
- **Rei:** "pale skin" became tan skin, to match the kept still and all three portraits.
- **Saeko:** the arm is black chrome with a red wrist light, as in her kept stills and new portraits, and her canon
  line was updated to match. I'd asked about this on her card; the kept-still rule settled it.
- **Jun:** gold toned down.

## Left as is, noted on the cards (say if you want a re-roll)
- **Nagi:** a brown coat in the old turnaround. She is being re-rolled anyway.
- **Shinji:** warmer skin on two head angles, and the body views look younger.
- **Wataru:** heavier bangs in the portraits. His body views have red hands and a purple earpiece.
- **Akira:** the night light tints his silver hair teal in the portraits.
- **Tadamori:** a topknot in the turnaround, swept back in the portraits. He is being re-rolled in the house style.
- **Kenji:** the back lettering on his work vest is gibberish. His off-duty hoodie became a T-shirt in the body views,
  and the magenta piping came out blue.
- **Mama Sato:** paler in the close-ups than in the warm portraits.
- **Mei-lan:** her signature and work dresses are nearly the same. Her three portraits are near twins.
- **Mitsu:** the body views push the pink to hot pink, and the stage collar trim is yellow vs cyan.
- **Ayame:** the scar reads faintly.
- **Hachi:** one head angle draws the necktie purple, not pink.
- **Yuki:** the turnaround hair is slightly cream.

## Re-rolls queued (bad sheets, not taste)
- **Mama Sato:** a stray gold ring prop. One turnaround had a fourth figure, then two came out with a single figure;
  new seeds.
- **Ayame:** the signature turnaround (new seed) and its colour guide.
- **Rin, Saeko and Yuki:** kept-look portraits.

## Drawing style
- **Cause found:** Nagi's flat look came from her own description, not the settings. Tadamori, Old Hara, Daichi and
  Jun drifted flat too.
- **Fix:** a style-only reference image, which is how the portraits already keep their look. A colour reference leaked
  its hair colour (Kaede's turned Nagi orange, and Hachi's turned her blue), and "precise" mode still leaked. So the
  house style is Kaede's head angle in greyscale at weight 0.4, the default for all sheets.
- **Check:** Kenji's blue vest kept its colour.
- **Queue held:** I held the fix queue so its re-rolls would come out in the new style rather than be wasted.

## Systems
- **Proposed canon and the lorebook** (owner-approved earlier; built today):
  - Approved canon only uses spare prompt budget, so it never pushes a world card out.
  - The referee's `new_fact` is kept only when the name really appears in the scene and is new.
  - Session lore is used at once. Review cards come from live sessions, and kept facts are written by a tool, never by
    the model.
- **Character cards** appear only when every wardrobe state is checked, so a half-done character never shows.
- **The outfit check** (`tools/outfit_check.py`):
  - Clothing tags vs the turnaround caught every outfit slip from today.
  - A torso-colour comparison was tried and dropped, because hair over the chest fooled it.
- **Image checks calibrated on 336 of your verdicts:** none is good enough to throw renders away. Only the extra-hands
  check auto-drops; the rest rank. That's why Train keeps you as the filter.
- **The GPU rules,** for Train: a lock and a temperature guard instead of fixed rests. The rests were for two
  sessions sharing the GPU.
- **Train game practice** never writes to the real sessions folder, so practice games can't become lore cards.

## Research done (notes in `docs/superpowers/research/`)
- Train: simulated players, judges, pause and stop, coverage, and the calibration.
- Style-transfer colour leak and the outfit-drift check.
- Progress clocks: pressure clocks already exist (built 2026-11-24). The research confirms their design; per-scene
  danger and mission clocks would be the next step, if wanted.

## Corrections
- "Suggested actions with skill chips" was listed as unbuilt. It already exists (`session.suggestions`, soak turns
  use the chips).
- "Progress clocks" was offered as new research. Pressure clocks were built on 2026-11-24, and the roadmap's
  candidate list hadn't been updated.

## Review cleanup and new cast (owner, 2026-12-01)
- **Review cleanup:** 70 finished cards were retired (`design-data/review/retired.txt`; delete a line to bring a card back):
  - all 57 rejected cards (50 storyboards, 4 tests, 3 film walls)
  - the decided Nagi style test
  - 12 kept method tests whose decisions are in use (Z-Image photo step, photo-first and house look, the Wan 2.2 full video test)

  Kept art, in-progress boards and the cast cards stay.
- **New cast:** Asuka Mibu, Ryo Hanazawa and Tomo Kashiwagi (kept proposals) are queued after the cast refresh. Four
  candidate looks each go to the Character gallery for the owner's pick, then sheet sets in the house style.

## After the cast refresh: the checklist (in order)
1. **Finish the render queue.**
   - It's in `design-data/../scratchpad/fixes2.txt` (session scratch); watch `cast.log` for "fixes2 finished".
   - Check each character against its kept stills plus `tools.outfit_check`, then mark checked and publish.
   - Still to pass:
     - Old Hara, Rei, Saeko, Rin
     - Daichi's close-ups
     - Mama Sato's turnarounds (seed 1002)
     - Tadamori's work views
     - Jun's off-duty head angles
2. **New cast:** the candidates for Asuka, Ryo and Tomo render automatically afterwards and the gallery is
   published.
   - The owner picks at `/designs/`.
   - Then `design_studio approve`, and `sheets --state all --force` in the house style.
3. **Live soak on gpu-box:** `OLLAMA_HOST=http://192.168.10.41:11434 NIGHTWIRE_THINK=off python -m tools.soak_test`.
   - Compare with the last run in `design-data/soak/`.
   - Check the lore probes (`invented_place_proposed`, `invented_place_recalled`, `kettle_recalled`).
4. **Only then, deploy the game server:** `cd ~/nightwire && docker compose up -d --build server` on gpu-box. The
   checkout is already current. This brings live canon and lore, plus `GET /api/live`, which lets Train see players.
5. **First Train runs:**
   - A 15-minute Pictures run and a 15-minute Game run, each paused, resumed and stopped once.
   - Check the GPU frees to about 0.5 GB, and that the cards arrive (the review build pulls them).
   - Measure seconds per game turn and how varied the player model is.
   - The NLI model downloads on its first judge (about 1.7 GB, MIT).
6. **Retrain the character LoRAs** from the new sheets (they still carry tattoos and mechanical eyes). Time one run on
   the 4070; that time decides Train's LoRA mode.
7. **Free the GPU** (about 0.5 GB used) and give the owner the final decisions list (this file).

## Later on 2026-12-01
- **Cast world entries:** nine cast members are proposed as world NPCs (`narrator/worlds/proposed_npcs.toml`):
  Akira, Ayame, Daichi, Goro, Kaede, Mei Lan, Shinji, Yuki and Rin. They are on "New in the game" review cards. After
  the owner's verdicts:
  1. `python -m tools.apply_npcs`
  2. commit
  3. the game server redeploy (after the soak)

  Wants and Secret lines were worded from bios and canon where the bibles had none. Ayame works at the jazz-bar booth
  (canon over the older spec); Kaede and Goro got their homes from their bios.
- **The soak player is now Kaito** (was Rin), so Rin Kageyama can be an NPC. The first soak after this is a new
  baseline for player-name-sensitive lines.
- **House-style re-rolls queued** for everyone not yet redone, except Hachi and Kaede (the reference style). Their
  missing work and off-duty head angles and body views are queued too. Captain Ide's portraits use Kenji's look, Goro's
  use Akira's.
- **Old Hara:** a black shirt under the apron was caught by the outfit check. Black shirt is now in the negative, and
  signature and work are queued again.
- **LoRA retraining** for all 21 approved characters is chained after the last render. The old LoRAs move to
  `loras/old-2026-12-01/`. A 1200-step run takes about 15 minutes on the 4070 (log of 2026-11-30). Train's idle
  check doesn't see LoRA training yet, so don't start a Train run while `cast.log` shows the retrain running.
- **To do after the retrain:**
  - hero stills for Goro (he has no kept stills, so his kept look and signature outfit wait for a kept still)
  - world entries and game portraits for Asuka, Ryo and Tomo, after their sheets

## 2026-12-02
- **Owner verdicts:** kept every card except Goro's off-duty portrait ("kinda looking realistic"). It was redone,
  styled from his own work portrait. Goro's game entry was kept in chat, so it's recorded in the verdict store.
- **Nine cast NPCs are in the world** (`apply_npcs`). Their designs moved from `new:` to `npc:`, so the game uses
  them. They go live at the server redeploy.
- **Stage portraits** (owner: the VN stage and narrator moods). Spec: `specs/2026-12-02-stage-portraits-design.md`.
  - **Before the redeploy:** run `python -m tools.export_character_art` once the last sheets pass. It only exports
    characters whose sheets are checked.
  - **In the soak:** watch how often the narrator sets a mood.
- **Re-rolls queued after the checks:**
  - Ayame: all three turnarounds (mixed jackets, a checked shirt, patterned sleeves).
  - Mama Sato: work and off-duty turnarounds (a fourth figure again, seed 1002) and her signature views (a halo
    ring).
  - Shinji: off-duty views (a yellow tie).
  - Rin: work close-ups (black hoodie) and off-duty sheets (black sweater).
  - Saeko: off-duty turnaround (two chrome arms).
  - Rei: signature and evening turnarounds (no fur coat).
- **Checked:** Mei Lan passes (card up). Mitsu, Hachi and Kaede pass except one sheet each:
  - Mitsu signature close-ups wore the stage collar.
  - Hachi work close-ups had a blue tie.
  - Kaede work body views had a black suit.
  These are re-queued with negatives.
- **Prompt bug fixed:** weights written inside a wardrobe's tags were flattened (Rei's fur coat weight never took).
  Each outfit tag is now weighted on its own. Rei's re-roll hadn't run yet, so it gets the fix.
- **Old Hara, third round:** black shirt, glasses and bodybuilder arms again. Now weighted green scrubs plus stronger
  negatives; signature redone whole.
- **Second batch checked:**
  - Cards up: Mama Sato, Shinji, Daichi, Jun and Tadamori.
  - Rei's fur coat now shows. Her evening body views drew a low neckline, so they're re-queued.
  - Re-queued with stronger tags:
    - Rin's black hoodie and sweater close-ups
    - Saeko's off-duty turnaround (an inset face, two chrome arms)
    - Ayame's signature turnaround (a stray fourth figure)
- **Review cards** (owner ask; spec `specs/2026-12-02-review-cards-design.md`):
  - Same-size cards with a 4-line preview; "Read the bible" opens the viewer with the text in a side panel (T
    toggles it).
  - Shorter character titles.
  - "Claude suggests" tags on each card, with the reason behind a click; they never pre-select a button. Kept in
    `design-data/review/opinions.json`, and written at each check.
  - Dailies went from 8,040 to 2,306 px tall on desktop.
- **Owner yes to the page fixes:**
  - The Cast page folds each character (40,000 to 2,000 px).
  - Lab tests, How it's made and Blender stages are always dark.
- **New cast candidates** are in Dailies as pick cards, with my picks: Asuka #1, Ryo #1, Tomo #3 (the only one with
  the burn scar; #4 is the most androgynous). Their sheets render after the LoRA retrain.
- **GPU paused for the owner** at 15:40. The render chain is frozen with SIGSTOP (pids in the scratch `paused.pids`);
  resume with SIGCONT.
- **Colour-bleed research** (`research/2026-12-02-colour-bleed.md`): try a modest weight on the item's own colour
  tag first, then `fix_area` on that item, before more re-rolls. Hachi's (magenta necktie:1.4) fixed her head angles.
- **Music research** (`research/2026-12-02-music-ace-step.md`):
  - ComfyUI on gpu-box already has the ACE-Step 1.5 nodes. The 10 GB turbo all-in-one checkpoint (MIT model,
    Apache-2.0 repack) is downloading; this is a download, not GPU work.
  - Dailies can now play audio takes.
- **Next, owner yes:** music with ACE-Step 1.5 (MIT model card) once the GPU is free after the LoRA retrain.
- **Music plan** (`plans/2026-12-02-music-first-run.md`, second research pass in the music doc):
  - Done while the GPU was paused; nothing has run yet. The download finished (10,025,478,736 bytes).
  - Settings come from the template on gpu-box: turbo, 8 steps, euler, shift 3.
  - Three moods (menu, calm district, tense), 3 seeds each, plus one take with the planner off, for 10 renders.
  - Mastering: loop points from PyMusicLooper (MIT) and a seam check. Then -16 LUFS and three formats (WebM-Opus,
    Ogg Vorbis, M4A).
  - Review: one Dailies card per take, playing the loop twice so the seam can be heard.
  - In-game playback (Web Audio, crossfade on mood change) is a UI change, so it waits for the owner's yes.
- **Player characters ready for testing** (spec `specs/2026-12-02-player-character-prep-design.md`, research
  `research/2026-12-02-player-character-prep.md`):
  - **Owner choices:**
    - Clothing is starter looks by background and role, with light tweaks and a shuffle of tested pieces only.
    - Players can start from a photo of their face.
    - Player pictures are checked automatically and the owner watches a feed.
    - The player shows as a corner card with mood faces.
  - **Found:**
    - The creator is built but not deployed (`/create/` shows the dashboard).
    - Only 31% of the cast's clothing tags are known Danbooru tags.
    - A one-pass picture takes about 11 s on the 4070.
    - NoobAI's licence is non-commercial.
    - Texas CUBI has no photo exclusion, so no face geometry is ever stored.
  - Waiting for the owner to approve the spec.

## 2026-12-02: stats and body step; the player character design is approved
- **The owner said yes** to stat sliders with a balance, plus height and body choices in the creator. The owner also
  approved the whole player character design.
- **Stats:** the game already had the balance (12 points, 6-14 at creation, milestone growth to 16), so the creator
  reuses those rules. Each stat shows its dice bonus, and there's a preset for each role.
- **Height and build are free choices**, not part of the balance.
  - Height in cm becomes `height_cm`, which already sizes sheet scene poses and the line-up. Later it will scale
    multi-character scenes.
  - Build is a set of named steps. There's no weight number.
- **Next:** the step-by-step build plan.

## Small fixes from the audit (2026-12-02, owner: "go")
- **CI green again:** the loop drift maps stay float32, so OpenCV accepts them under numpy 2. CI had failed every
  run since 2026-11-27.
- **Image backend default is now `comfyui`.** `flux_worker` (MLX, Apple Silicon only) is opt-in. The live server still runs
  the old default (flux_worker), so it makes no scene pictures today; after its next redeploy it uses ComfyUI on the
  4070. Set `IMAGE_BACKEND=flux_worker` in its environment to keep pictures off.
- **Crash-safe saves:** sessions are written to a temp file and swapped in. A damaged save, or a message that isn't a
  JSON object, now sends an error instead of dropping the connection. The damaged file is left alone.
- **CI now runs the frontend tests** (26 tests).

## References and turnarounds (2026-12-02, owner: "go ahead")
- **Outfit references now use the kept house-style sheets.** Scene renders, the height line-up and the pose library
  read the checked signature turnaround (else work), not the 2026-11-03 originals. A set edited after its check falls
  back until it is checked again.
- **Six small turnaround fixes are queued for after the retrain** (area fixes only): Hachi's work jacket (white to
  black), Tadamori's topknot, Yuki's cream hair, a smudge on Rin's off-duty sheet, Daichi's trouser colour and Ayame's
  hair colour.
- **Music:** the moods follow the owner's synthwave reference (chill retro synthwave, no vocals).
- **Character creator live check (2026-12-03):** 14 of 16 checks passed at phone width on the first run. The miss: the
  sheets never landed, because the container had no Pillow and the optional head close-up's import crashed the batch.
  Fixed in code (6a1a196) and in the container (Pillow 13.0.0, homelab-ops acd235d); the test character's turnaround,
  6 expressions and colour guide then landed, with no console errors. The colour guide has no head close-up there.
  The other miss was a deliberate 400 from the refused-word test, which the check counted wrongly.

## Turnaround fixes, new cast, music tools (2026-12-03)
- **Small fixes on flat grey sheets: plain colour passes work, AI redraws don't.** Ayame's hair, Daichi's trousers and
  the smudge on Rin's off-duty sheet were fixed with CPU colour passes; the line art is untouched and the sets are
  checked again (cards up). The AI area fix (`tools/fix_area.py` at 0.6 and 0.85) left smears and ghost shapes on
  Tadamori's hair, Hachi's jacket, Old Hara's masks and Rei's neckline, so none of those were applied. Waiting on the
  owner: redraw those sheets, or leave them.
- **New cast (Asuka, Ryo, Tomo) first sheets failed the check.** Asuka had no mechanical arms, light skin and a bare
  midriff; Ryo's off-duty build came out heavy; Tomo's work jacket came out black and the faces young. The prop names
  were drawn literally (pry bar as blobs, overlay chips as crisp bags, van keys as a van). The design text is fixed
  (a0c851c) and the failing sheets are being redrawn; the first set is kept in `before-20261203/`.
- **Music tools built (plan steps 1-5):** ComfyUI returns audio outputs, `tools/music/generate.py` renders ACE-Step
  takes, `tools/music/master.py` makes gapless loops (-16 LUFS, PyMusicLooper 3.8.0, MIT, in its own venv), and each
  mastered take gets one review card with a seam-in-the-middle preview. The ten test renders run after the sheet redraws.
- **New cast after three rounds (2026-12-03, later):** the second wording pass plus two seeds per failing sheet gave
  usable turnarounds (Asuka's chrome forearms, Tomo's grey quilted jacket) but not stable faces: Asuka's skin and Ryo's
  hair shade change between sheets, and Tomo's keys keep drawing blades or cars. Cards are up with "fix" leans; prompt
  changes have stopped helping, so the next step is the owner's call (a LoRA per new character, as for the old cast).
- **Music first run done:** 10 takes, about 7 s of GPU each. 8 of 10 loops join cleanly at -16 LUFS; menu-s12 (7.5 dB
  jump) and calm-district-s13 (just over 1 dB, beat reads faster than asked) do not. One card per take.
- **Owner, on the new cast (2026-12-03):** likes all three designs. Worry: exaggerated panels (clothing, mechanical
  arms) would teach future images the mistake if used as references. Answer: those panels are left out of the LoRA
  training set and fixed by area. Owner wants the whole refresh done: archive the November top-level sheets (nothing
  deleted), clean each LoRA set, retrain (new three included), signature outfits for Asuka, Ryo and Tomo, portraits per
  outfit for every character, and kept stills redone only where they clash with the new sheets.
- **Review answers per picture, with boxes (owner picked B, 2026-12-03; spec 2026-12-03-review-per-picture-marks):** in
  the big viewer every picture on a card gets keep / fix / reject and a note, and a fix can carry boxes dragged over the
  spot, each with its own note. Shift+K = Keep the rest. A saved mix reads as "fix", so older readers keep working.
  `python -m tools.review marks` turns boxes into `fix_area.py --shape` areas; `lora_data.py` leaves boxed panels out.
  A box whose sheet was redrawn after the answer is dropped. Live on gpu-box: design-picks redeployed, and nginx's
  `/designs/api/` upload limit was raised from 8k to 64k (homelab-ops).
- **Player spot fixes before lock-in (owner yes, 2026-12-03):** the same boxes in the character creator, up to 3 per
  portrait, notes through the content filter. Added to the player-character spec as build step 8; built after the
  review change, as its own plan.
- **Review viewer opens side by side; one Done button (owner, 2026-12-03):** a card opens with every picture side by
  side and the whole-card buttons; clicking a picture answers it on its own. A half-answered card, or a thumbnail
  click, opens one at a time. "Keep the rest" and "Save card" became one **Done with this card** (Shift+K: unanswered
  pictures count as Keep). A fix with no words stops Done and the first Esc/J on that picture, since it can't be saved.
  Bug fixed: pressing Needs a fix after typing the note wiped the note (why Ryo's card "would not lock in").
- **First per-picture fixes, new cast (owner review, 2026-12-03):** Ryo's two turnarounds (drawn larger than his other
  sheets), Tomo's offduty turnaround (looked like a child), Asuka's offduty turnaround and body views (arms should
  match her work body views). Cause: the turnaround skeleton and multiple-views tags outweigh unweighted body words;
  Asuka's sleeveless hoodie shows the whole hazard-striped arm the identity asks for. Bible edits (body words only,
  canon untouched): Asuka's forearms now sleek silver chrome with a thin hazard stripe at the wrist, slim arms, bulky
  arms in the negative; Ryo `(slim:1.3)`, narrow shoulders, long legs, broad shoulders/big head negative; Tomo
  `(adult:1.3)`, tall, long legs, chibi/big head/short legs negative. Redrawn with `--force` (the cards were "fix",
  which is the go-ahead); old sheets kept in each `archive-20261203/` as `*-before-redo`. Asuka's turnaround took
  two more tries: "pry tools" in her arm look drew giant blades (the body views were clean on the same words), so the
  arm look now says "chrome mechanical forearms ... human hands" (the pry tools stay in her canon) and the negative
  weights blade, sword and holding weapon. Ryo work stays a little wide: the puffy bomber, not his build.
- **Automatic size check across sheets: not built (2026-12-03).** Prototyped on 63 outfit sets: heads-tall
  (turnaround vs body views) and chest width per head both put the flagged Ryo and Tomo sheets inside the approved
  range (Ryo offduty 0.95 vs approved 0.79-1.32; chest/head 2.09-2.16, the narrow end of the men). What the owner saw
  is visual weight, not a ratio. A vision-model judge stays a research idea (ask before building).
- **Redo loop shipped (spec 2026-12-03-review-redo-loop):** a redraw keeps the old sheet in `wardrobe/<state>/before/`
  and the new card shows it beside the redraw with the note; pictures kept last time (unchanged since) arrive answered;
  my suggested boxes (`opinions.json` "boxes") show dashed with Use / ✕; the studio home has a Fixes panel
  (`review/fixes.json`, status worked out live). Final review fixes: side-by-side buttons on a per-picture card now
  answer per picture (Keep all / Needs a fix… / Reject all), so a whole-card K no longer wipes saved fixes and the
  tracker sees the keep; the before copy is dated now so the page refreshes it. Deferred minors: "before" pictures can
  be answered like real ones (a reject there sits in Fixes as waiting); a sheet changed outside design_studio
  (fix_area --out) gets no new before copy; Use on a rejected picture drops the reject's note; the Esc/J stop fires
  once per opening, not once per wordless fix.
- **Music remakes (owner rejected menu-s12 and calm-district-s13 to get new ones):** menu-s14 (clean join, 40.4 s)
  and calm-district-s14 (crossfaded join, 24 s loop) on the review page.

## Signature outfits drafted for the new three (2026-12-04)
- **Drafts written, waiting on the owner's keep** (`[wardrobe.signature]` in each design file; research
  `research/2026-12-04-signature-outfits.md`). Nothing is rendered yet.
  - **Asuka:** the picked look, open: black cropped crew jacket with hazard-yellow trim, sleeves shoved up above the
    chrome forearms, cropped black tank top, bare stomach, baggy black builder-style trousers, combat boots. The sleeve
    hides the chrome-to-skin seam (where her arms went wrong); the bare stomach gives her dark skin more than a face to
    show on (her covered work turnaround drew her pale). No crest: crests drew as scribbles.
  - **Ryo:** glossy white slim track jacket, open, sleeves shoved up so the wrist lights show; black tank top, gold
    chain, black skinny jeans, white sneakers. Not a second holographic bomber: that one draws a new pattern every time
    and made him look wide. White takes the scene's pink and cyan light, so it still reads as the glowing jacket.
  - **Tomo:** long matte-black high-collar coat, open, over a black high-neck top; slim black trousers, boots,
    fingerless gloves. Long lines to read tall and adult; the eyes are the only colour.
  - The three shapes differ on purpose (cropped and wide-legged, slim and white, long and dark), each with one accent
    (yellow, the wrist lights, the eyes).
- **Review change (flagged to the owner):** adding an outfit to a character who already has drawn ones used to hide
  that character's card and gave the new text no card, so the bible gate could not be met. Now the new text gets its
  own card ("new signature outfit, TEXT to approve"; a Keep opens the gate) and the drawn outfits' card stays up. The
  three redraw cards from 2026-12-03 have new ids for that reason (same pictures; my leans copied over).
- **Prompt guard:** an outfit that asks for an open coat or a bare midriff no longer gets "open jacket" or "navel" in
  its negative.
- **Seen while reading the current sheets, not yet acted on:** Asuka's work turnaround has light skin and loose hair
  instead of cornrows; Tomo's work turnaround has one blue eye in the front view, coloured patches and no shaved
  sides. These decide what goes into their LoRA sets (step 2).

## LoRA training sets cleaned (2026-12-04)
- **Where things stood:** the 21 old-cast LoRAs were trained on 2026-12-03 from sets built 12-02 15:30. Those sets held
  every sheet and kept still, good or bad.
- **How the sets were checked:** three checkers went through all 902 pictures against each bible and flagged what was
  off. I looked at about 100 of their flags myself, on larger sheets, and agreed with every one, so their "wrong" lists
  are in. Their "minor" lists stay in, apart from pictures that are not what their caption says.
- **What is out, and why (122 pictures, `tools/photo_first/lora_exclude.json`, one reason each):**
  - Kept stills of the old designs: tattoos, face markings, old hair (all of Jun's, Kenji's and Old Hara's; some of
    Mama Sato's, Mitsu's, Rin's, Saeko's, Shinji's and Daichi's).
  - Pictures that are not what their caption says: back views that face front (16 of them), two or three figures in a
    "single view", an empty room.
  - Wrong person or body: Jun's pale head angles, Goro's beardless off-duty portrait, Shinji's long hair, Daichi's
    chrome arm on the left in all three portraits, Tadamori's topknot turnarounds.
  - Wrong outfit for the name it carries: Hachi's signature close-ups (white armour, blue ties), Kenji's armoured work
    portrait, Mei Lan's and Ayame's off-duty turnarounds.
  - Large garbled lettering: Captain Ide's vest, Kenji's and Kaede's turnarounds, Daichi's hoodie.
- **Left in on purpose:** Mitsu's closed-neckline signature close-ups (owner accepted them on 2026-12-02); the dark
  kept-look portraits with warmer skin (that is the house look); small patches and shoe changes.
- **Rules added to the set builder:**
  - An outfit whose sheets have not passed the full-size check stays out (Rei's evening; Old Hara's signature and work).
  - Turnaround figures that touch go in as one whole sheet with an honest caption, not as a "front view" of three people.
  - A place's still is no longer taken for a character's (mama-satos-izakaya matched mama-sato), the same still is not
    taken twice, and a still with several large heads gives no head crops (they were audience members).
  - Each set has a `manifest.json` naming where every picture came from.
- **Not retraining yet:** Old Hara (10 pictures left) and Captain Ide (23, one full-body). Their sheets need redrawing
  first; the current `nw_old-hara` LoRA learned the black shirt, glasses and big arms and should not be used.
- **Retrain plan:**
  - Settings unchanged (rank 16, 1,200 steps, 1e-4): about 15 minutes a character plus cooling. One thing changes at
    a time, and this time it is the set.
  - Pilot first: Kenji alone, then old and new LoRA drawn side by side on the same prompts and seeds
    (`tools/photo_first/lora_ab.py`). His old set taught face lines and arm markings, so the difference should show.
  - If the pilot is cleaner, the other 18 changed sets follow in blocks of four (about 70 minutes a block), GPU checked
    for other users between blocks; Yuki's set did not change, so hers stays. Asuka, Ryo and Tomo come last, after their
    signature sheets.
  - The LoRAs being replaced are kept in `loras/old-2026-12-04/`.
- **Bible and pictures disagree everywhere (owner to choose which is right; nothing changed):**
  - Akira: silver-white hair combed back in the bible; grey hair with a heavy fringe in every close-up.
  - Jun: one small gold earpiece in the bible; gold earrings in both ears in nearly every picture. The chain collar is
    in his outfit text and in his negative at once.
  - Kaede: a yellow-lime streak in the bible; teal, green or red in most pictures.
  - Kenji: a zip hoodie with magenta piping off duty; every picture shows a plain pullover.
  - Mama Sato: plain indigo off duty; the pictures show a patterned kimono with a gold obi. Her identity asks for
    circuit marks on the neck while her negative forbids body markings.
  - Mei Lan: the beauty mark is on the left in the portraits and on the right in most close-ups.
  - Shinji: one mechanical eye in the bible; both eyes glow yellow in nearly every picture.
  - Yuki: platinum blonde in the bible; ash grey in every sheet.
  - Captain Ide and Wataru: grey temples in the bible, missing nearly everywhere.
  - Hachi: her signature close-up sheets need a redraw (white armour instead of the black jacket).

## Retrain pilot, and which portraits need redoing (2026-12-04, later)
- **Kenji pilot (15 minutes of training):** old and new LoRA drawn on the same prompts and seed. The new one is
  cleaner, not transformed.
  - Better: no cyan forearm markings off duty or at work (the old one drew them in all three body pictures); the
    signature jacket is black with blue stripes as written (the old one drew a blue and white vest with a patch).
  - Same: his face; made-up lettering on the work vest (it comes from the words "racing vest", not from the LoRA).
  - Worse: nothing. Card `test--lora-retrain-kenji-moro--94a960380b`, my lean is keep.
- **So the rest are retraining** in blocks: Rin, Hachi, Daichi, Jun; then Akira, Ayame, Goro, Rei; then Tadamori,
  Kaede, Mama Sato, Mei Lan; then Mitsu, Nagi, Saeko, Shinji, Wataru. After each block every character gets the same
  old-versus-new card. The comparison now draws the three body views only: Kenji's close-ups barely differed and they
  doubled the GPU time.
- **Portraits: 43 of the 67 are out of date, 24 are not.** Each portrait file records the words, seed and look it was
  drawn with. For 24 of them a redo would use exactly the same three and draw the same picture again, so they stay:
  all of Akira's, Captain Ide's, Tadamori's, Kenji's and Mei Lan's; Jun's, Nagi's, Wataru's and Yuki's signature and
  off-duty; Goro's and Shinji's off-duty.
  - Redo, same seed and look, because the bible changed after they were drawn: all of Ayame's, Daichi's, Hachi's,
    Rei's, Kaede's, Mama Sato's, Mitsu's, Rin's and Saeko's; Shinji's signature and work; the work portraits of Goro,
    Jun, Nagi, Wataru and Yuki (34).
  - Redo with a new seed because the picture itself is wrong: Kenji's work portrait (armoured sleeves) and Goro's
    off-duty (no beard).
  - Later: Old Hara's three (his sheets need redrawing first) and the new three's nine (after their signature keep).
- **Review change (flagging it):** a redrawn portrait now gets its own card with the one before beside it, as asked
  (one card per shot). A Keep there counts on the character card too, so the same picture is not asked twice.

## Kept stills beside the new sheets (2026-12-04, step 4 started early)
- **Why now:** it needs no GPU, and the GPU is busy retraining. The owner's answers can come in while that runs.
- **What is up:** one card per kept still (43), the current turnaround and portrait beside it. Keep = it still fits;
  Fix = redo it. The still's own keep in the gallery is untouched either way. New card type `still-check`.
- **My leans: 19 fit, 24 clash.** I looked at every still beside its turnaround, and at full-size crops where unsure.
  - Clash, old design: all three of Jun's, all four of Kenji's, all three of Old Hara's, both of Saeko's, both of
    Shinji's, Rin's two older ones, Mitsu's two close-ups, three of Mama Sato's, both of Daichi's, Nagi's close one.
  - Fit: Akira, Ayame, Captain Ide, Hachi, Rei, Tadamori, Kaede, Wataru, Yuki (least sure), all four of Mei Lan's,
    Mitsu's two stage shots, two of Mama Sato's, Nagi's far one, Rin's newest.
  - Three could be fixed by area instead of redrawn: Mama Sato 82 (a chest marking), Shinji pilot-1 (a small scar),
    and possibly Daichi 92 (the arm).
- **Found on the way:** Shinji's pilot-1 still has a cheek scar on a full-size crop, so it left his training set too
  (50 pictures; he had not been retrained yet).
- **For Akira, Captain Ide and Tadamori the still is right and the sheets are off;** their cards say so.

## Owner hands the keep-or-redo calls to me (2026-12-04)
- **Owner, in chat:** "i trust your judgement on what you think should be kept and redo(fix)". Said in answer to my
  list of waiting cards (the 43 kept-still cards, Kenji's LoRA card, the three outfit texts).
- **What I do with it:** my leans on the 43 kept-still cards are the working answer: 24 stills get redone as the same
  scene with the current design, Rin's two first; 19 stay. Kenji's new LoRA is in use.
- **What I do not do:** write verdicts into the review store in the owner's name (the session's safety check refused
  it, rightly: the store is the owner's record). The cards stay open; the owner can still answer any of them and that
  answer wins over mine.
- **Not covered without a clearer yes:** drawing the three new signature outfits. That gate asks for the owner's own
  Keep on the outfit text, so I am asking once more instead of forcing it.
- **Still redo recipe:** the hero-still skill with the kept-library look (`HOUSE=1`), each character's retrained LoRA,
  the signature outfit, warm light on the face. New shots `rin-desk-hero2` and `rin-window-hero` are staged.

## A Redo answer, and longer reasons on my suggestions (2026-12-04)
- **Owner, in chat:** "can there be another button for just redraw or redo. and for your opinions can they go into more
  detail as to why keep or need fix". Their answers that morning had typed "redo" as a fix note (Wataru 91, Shinji
  pilot-1) and rejected the redrawn Ryo and Tomo turnarounds I had suggested keeping.
- **Built:** a fourth answer, **Redo** = make this picture again from scratch (no note needed), beside Keep, Needs a fix
  (repaint a spot) and Reject (drop it). One at a time: Redo (key D); side by side: Redo all; one-picture cards too.
  It counts as new work everywhere a fix does (the redo loop's before picture, the Fixes panel, training sets leave it
  out). A card of all Redo saves as redo; a mix saves as fix with a count, as before.
- **My suggestions:** opinions.json entries can carry `parts` (a reason per picture), listed under the why. The waiting
  kept-still cards got 3-5 sentence whys and a line per picture, checked fresh at full size.

## Studio review, and six review-page faults fixed (2026-12-04)

The owner asked: "is there anything that should be done to help the review process? do layouts or ui need to be fixed?"
I looked at the live pages (home, Dailies, the big viewer in both modes), had the page's code audited, and had
professional review tools researched.

**Fixed and published (commit cfb61b0), tested on a private copy with its own answer store:**
1. Messages ("Not saved", "Say what to fix") were behind the big viewer. Now a small toast that shows on a scrolled list
   and inside the viewer, full screen included. A failed save stays until the next message.
2. Keep / Redo / Reject on a list card replaced the whole record. A card holding a per-picture fix now opens the viewer
   instead; otherwise the answer is saved per picture, which the redo loop and the Fixes panel read.
3. A note typed on one card was wiped when another card was answered. Kept now.
4. A card with no picture opened a black screen. It shows its text.
5. "Redo all" / "Reject all" stamped the reference pictures too (a rejected still sent its turnaround to be redrawn).
   **New rule: a card asks about its own pictures, plus compare pictures a producer marks `"judge": True`** (only the
   character card's current sheets). Other compare pictures are references: saved only when the owner answers them, never
   filled in by Keep all / Done. "Not yet" counts only the asked pictures.
6. After an answer in the viewer it went to the top of the list. It goes to the card that followed.

Also: still-check titles now say "Redo = make it again".

**Not built, waiting on the owner (UI changes):**
- Side-by-side pictures are capped at 34% of the screen height; reference thumbnails all read "compare"; much text is
  under 12px and the faintest grey is below 4.5:1 contrast.
- K on one picture does not step to the next; no filter by my suggestion or by answered state.
- My suggestion shows on list cards before the pictures are opened. The review-cards spec avoided a one-click accept
  because advice seen first anchors the reviewer (Buçinca et al., CSCW 2021; PMC10772030). The owner still had to press
  19 matching keeps by hand. My recommendation: a filter by suggestion, no accept button.
- The Studio home page says "GPU idle" during LoRA training (it watches ComfyUI and the Train service only).
- Research notes: Frame.io's comparison viewer has linked zoom, an overlay slider and a difference view; flipping in
  place beats side by side for spotting differences (Josephs et al. 2015, medium confidence).

**Owner answers seen in the store (14:27-14:37 UTC):** kept the three new outfit texts (Asuka, Ryo, Tomo) and the Kenji
LoRA card; 18 still cards kept, 2 marked fix. On `ed-wataru-ono-91` and `pilot-shinji-okubo-1` both the still and the
current turnaround are marked "redo": Wataru's and Shinji's turnarounds join the redraw list. From the other session:
Ryo's and Tomo's turnarounds (before and redrawn) rejected with no note; Asuka's off-duty old sheets "fix arms only".
The owner said "draw them" for the three signature outfits.

**Filter by my suggestion (owner, 2026-12-04: "add the filter by your suggestion").** Dailies has a third filter, "Claude
suggests" (keep / needs a fix / redo / reject / nothing yet), kept in the address like Kind and Project (`?lean=keep`).
No accept button: the owner still answers each card.

**Asuka's hands are chrome (owner, 2026-12-04: "change asuka's identity to chrome hands if you think that's better").**
I think it is: every sheet drew the hands chrome whatever the text said, and the standing rule is to drop a detail that
won't render the same way twice. Identity now reads "both arms sleek silver chrome from the elbow down, hands included";
`mechanical hands` moved from her negative to her appearance. This changes her bible text, so her bible card asks for a
Keep again and the gate is closed until then.

**Signature sheets for the new three, and what the first rounds taught (2026-12-04).**
- A turnaround came out with one figure where there were three (Tomo's coat). Cause: two figures joined by a cast shadow
  were one blob, and `keep_skeleton_figures` painted it out because its centre fell between two skeletons. A blob is now
  kept when it covers a skeleton's centre too (test added).
- Negatives were added per character for what the model kept inventing (Tomo: coloured trim, patches, claws; Ryo: wallet
  chain, logos, lettering; Asuka: pale skin, lettering). Negatives are not part of the bible id, so no Keep is lost.
- "No bare arms, sleeveless" in Ryo's negative damaged his pictures (sticker outlines, brown hands), so it came out again.
  His jacket keeps vanishing in side and back views; `(white jacket:1.3)` in the outfit tags is on trial. It changes his
  bible id, so it is kept only if it works.
- The Smirk panel drew a crouched, bare-legged figure for Tomo on two seeds. The recipe for every character is now
  "smirk, closed mouth", and the expression negative gains sitting, squatting, knee up, bare legs, thighs.
- Asuka: same prop as her work outfit (steel crowbar), and the new prop sheets drew bent tubes, so her signature set
  reuses the checked work prop sheet. `dark-skinned female` added beside `dark skin` (body views kept coming out light).

**Older sheets checked by looking; redraws queued (negatives only, bible ids unchanged).**
- Wataru (signature turnaround): messy fringe, no grey temples, no ear cables, stocky. Owner marked it redo.
- Shinji (signature turnaround): long white-streaked hair, one eye shut, patches with lettering. Owner marked it redo.
- Mama Sato (signature turnaround): no back view, mechanical legs, lettering on the kimono.
- Jun's three turnarounds were already left out of his training set (lettering, gold embroidery, a quilted jacket).
- Still to do: Rin's signature turnaround holds the cigarette in her right hand (she is left-handed): fix the area.
  Daichi's three portraits put the chrome arm on his left: mirror the pictures. Old Hara is drawn heavy and the text
  says thin: redraw. Hachi's signature close-ups: redraw.

**Retrain, block 1 (trained 14:12-15:03 UTC), judged on the same-seed old/new cards.**
- Rin, Hachi, Daichi: my lean is keep. Hachi's old LoRA had baked in a dark backdrop; Daichi's work collar is black now.
- Jun: fix. His signature view turned into a face close-up: only 6 of his 43 training pictures show the body, because
  all three turnarounds are left out. Redraw the turnarounds, rebuild the set, retrain him with the last block.
- Wataru and Shinji are pulled from block 4 until their sheets are redrawn and checked. Hachi trains again after her
  close-ups are redrawn. Old Hara and Captain Ide wait for their sheet redraws.

**Studio home page (homelab-ops 8ce03c9):** the GPU line reads "in use" when the card's memory is held without a ComfyUI
job (LoRA training, loaded models), and "idle" only under 1.5 GB.

**Review page layout (owner, 2026-12-04: "fix the layout too and anything else you find"). Published.**
- Side by side fills the screen and picks the arrangement that draws the pictures tallest: one row with each column as
  wide as its picture's shape needs, or stacked rows for wide pictures (`fitSide`). It was capped at 34% of the height.
- Reference pictures say "reference" in their caption; the pictures a card asks about have an accent line on top. List
  thumbnails and the viewer strip show each reference's own label, not "compare".
- No text under 12px (thumbnail overlays 11px); the faintest grey is #7d8292 (5.1:1 and 4.7:1 on the two backgrounds).
- One at a time: K, D or R moves to the next unanswered picture; after the last it says Shift+K saves the card.
- Narrow screens: the text panel starts hidden and the answer buttons come first. Esc leaves a note field (a second Esc
  closes). The page behind the viewer can't be reached with Tab. Reviewed and Archive stay open across re-renders.
- Tested on a private copy with its own answer store. Note: an earlier commit (d064060) carried a half-finished copy of
  this file by mistake (`git add -u` while a subagent was editing it); it was never published in that state.
- Not done: a filter by answered state; phones held upright get 2-3 columns side by side (small pictures).

**Wataru and Shinji: dead tags, not bad luck (2026-12-04).** Two seeds each drew the wrong man. Checking post counts
showed why: `swept back hair`, `grey temples`, `neck port`, `tan skin`, `purple ear cables` (Wataru) and `dark grey
hair`, `mechanical eye`, `glowing yellow eye`, `large build` (Shinji) have no posts, so the model ignored them or read
only part (`dark grey hair` drew long white-grey hair). Appearance tags swapped for ones it knows (`hair slicked back`,
`sideburns`, `streaked hair`, `cable`, `tan`; `black hair`, `short hair`, `heterochromia`, `yellow eyes`, `glowing eye`).
The identity text is unchanged, but the appearance line is part of the bible id, so both cards ask for a Keep again.
Rule worth keeping: before blaming a seed, run the appearance line through `tools.tag_check`.

**Rin's signature turnaround cleaned without a redraw:** the cigarette (in her right hand; she is left-handed) and a
stray floating headset were over flat background, so they are painted out with the background grey. Her sheet card and
her three still cards got new ids (the still cards hash the reference turnaround); one still she had kept asks again.

**Review cards: two fixes so a sheet clean-up stops re-asking everything (2026-12-04, commit 1b68459).**
- A still the owner already answered redo, fix or reject keeps its card id when only the reference sheet changed.
- A whole-card Keep (no per-picture answers) on an earlier character card counts as Keep for every picture unchanged
  since. Without it, Rin's and Jun's new cards would have asked about all 15 pictures instead of one.

**Jun:** new signature turnaround (LED-trim suit) kept and checked; it is back in his training set (46 pictures, 9 of
the body). Work and off-duty tries were worse (pale face; gold brocade shirt), so the old ones are restored.

**Asuka's signature set posted** (turnaround redrawn once for dark skin). Small things left: front-view right hand drawn
dark, a small white chest mark. **Mama Sato parked** until the owner decides on the kimono; her try drew a sword and
armoured arms, old turnaround restored.

**Tomo's signature turnaround took nine tries.** The usual recipe kept adding piping, patches and coloured trim to a
plain black coat. What worked: the same recipe with "character sheet, reference sheet, turnaround" dropped from the
prompt and added to the negative (one seed of two; two coloured hip tags blacked out by hand). Not a proven fix:
the same change on Ryo, Shinji and Wataru still drew lettering and patches.
Things that did not work: three separate single-figure drawings joined (no back view, three different coats);
`fix_area` with a white fill at 0.55 on Ryo's jacket lettering (blurred fog that spilled onto the background).
Also fixed: face prompts no longer carry leg tags (`long legs` made three of Tomo's head angles full bodies with bare
legs; commit 44df858). Tomo's text says tan skin but every picture, the picked design included, is pale: asked on his card.

**Cast-wide tag audit:** 402 of 860 appearance and outfit tags have no posts. Most are harmless colour+garment
compounds that still work. The harmful ones are identity words with a differently named real tag: `slicked back hair`
(real: `hair slicked back`), `tan skin` (`tan`), `silver hair`, `amber eyes`, `shaved sides`, `side-swept bangs`,
`mechanical right arm`, `ball joints`, `yellow streak`, `thin mustache`. Not changed yet beyond Wataru and Shinji:
each change makes that character's card ask for Keep again, so it waits for the owner's go.

**Why turnarounds do not match a character's other sheets (owner, 2026-12-04: "they do not match there other sheets -
body proportions, face, arms, or key details").** The rejections are Ryo's work and off-duty turnarounds (old and new),
Tomo's off-duty turnaround, and Asuka's off-duty turnaround and views ("fix arms only" on the older versions).
Two causes, both in the recipe, not the seeds:
1. No sheet sees another sheet: each is drawn from the same text and seed, nothing else.
2. `tools/poses/turnaround_masculine.png` has shoulders about 30% of the body height. Body views use no skeleton, so
   a slim character (Ryo: "slim, narrow shoulders") is stocky in the turnaround only.
First test (one-off script, shared recipe untouched): the normal turnaround plus the kept three-quarter front view as
an IPAdapter picture reference (the node setup `scene_workflow` already uses), with and without a skeleton narrowed to
0.8 below the neck. Research note from the other session: `docs/superpowers/research/2026-12-04-character-consistency.md`.

**Asuka's off-duty "fix arms only":** done on the older turnaround without the GPU: yellow and orange arm panels turned
silver by pixel colour inside hand-drawn arm outlines, the two dark arms lightened, every other pixel untouched (the
yellow hip chevrons stay: they are on the trousers). The older body views got the same recolour; their arms are also
far too big, which needs a redraw of the arm areas (`fix_area`).

**Retrain order changed:** block 3 is the five sets with enough body pictures (Kaede, Nagi, Saeko, Mitsu, Jun). Sets
where most turnarounds are left out (Tadamori 6 body pictures of 47, Mama Sato 4 of 45, Rei 4 of 31, Mei Lan 8 of 55)
wait for turnarounds that match, since a LoRA that barely sees the body cannot hold the build.

## "Agree with Claude" and what I'd fix (2026-12-04)
- **Owner, in chat:** "for when you mark opinion for needs fix you include what you think needs fixing? can there be a
  button or push to go with what you think needs fixing?"
- **Built:** my suggestion now opens with "What I'd fix: ..." (opinions.json `fix`), and an **Agree** button under it
  (key A, in the viewer and on the list) saves my answer as the owner's, then moves on. Undo works as usual.
- **Which answer:** opinions.json `answer` {picture url: {verdict, note}} names the pictures to change; every other
  picture the card asks about is a keep, references stay unanswered. My suggested boxes go along as boxes on a
  picture to fix. A fix on a many-picture card with no `answer` gets no Agree button (it would not know which picture).
- **First use:** the 23 waiting kept-still cards each carry a fix instruction and answer. Four were moved to the rebuilt
  cards after Rin's, Shinji's and Jun's sheets changed; their notes on the old sheets were dropped.
- **Owner picked from the consistency research:** master-first plus a per-character skeleton (the cast-refresh session
  owns it), AAR-AnimeReID checked against past verdicts (CPU, running), the Qwen-Image-Edit angle test once it is set up.

## Dead words swapped, Tomo pale, and the turnaround tests (2026-12-04, evening)
- **Owner, in chat:** "yes swap the dead words and change tomo's skin to match". Done in 15 character files
  (commit 14f16a7). Rule used: a word the model has no tag for is swapped for the tag it knows (`tools.tag_check` counts);
  a word that carries a colour or a side and has no tag stays, with the known tag added beside it (Rin's pink tips,
  Saeko's black right hand). Swaps: silver hair → grey hair (Akira; his close-ups already show grey), slicked back
  (hair) → hair slicked back, sharp eyes → tsurime, amber eyes → yellow eyes, tan skin → tan, dark tan skin →
  dark-skinned male + tan, side-swept bangs → swept bangs, thin mustache/small goatee → mustache/goatee, low bun →
  single hair bun, tired/heavy-lidded eyes → half-closed eyes, goggles on forehead → goggles on head, bushy eyebrows →
  thick eyebrows, shaved side(s) → sidecut, bleached blonde hair → blonde hair, dark roots → roots (hair), slim →
  skinny, ash grey hair → grey hair, cold expression → expressionless, very tall → tall female. Tomo's text (identity
  and tags) says pale skin.
- **Left alone on purpose:** Yuki's "platinum blonde hair" (blonde turns it yellow, white loses the cream: owner's
  call), Captain Ide's and Wataru's "grey temples" and Kaede's "yellow streak" (open bible-versus-picture questions),
  Mitsu's "swirl eyes" (the known tag means dizzy comic eyes), Kenji's "adult male" ("mature male" would age him),
  Mama Sato (parked), Asuka's arm words (tested today).
- **Cost:** each changed text re-opens that character's card. Leans were carried over to the new card ids with a
  "text only, no picture changed" opening.
- **Retrain paused after Akira** (block 2's Ayame, Goro, Rei and blocks 3-4 not trained): a LoRA trained on sheets that
  disagree with each other learns a blurred character, so each character retrains once its turnarounds match.
  Akira's old-versus-new card is posted (lean keep: off-duty closer to his sheet, the rest the same).
- **A wait loop cost 80 minutes of GPU:** `ssh box 'pgrep -f "lora_train.sh|..."'` matches the remote shell that runs
  it, so the chain never started. Use bracket patterns (`lora_trai[n]`) or wait on GPU memory.
- **Turnaround tests (one-off scripts in the session scratchpad, shared recipe untouched):**
  1. Kept body view as a second IPAdapter picture reference (linear, 0.8, 0-0.6): carries jacket colours and ripped
     jeans, not face, hair or build. Ryo got short spiky hair and a younger face; Tomo got other trousers and no back view.
  2. Skeleton narrowed to 0.8 below the neck: fixes the stocky build.
  3. **Same canvas:** the kept three-quarter front view is flattened to grey, scaled to the skeleton and pasted into the
     first figure's place on the 1216×832 canvas; only the side and back are drawn (`SetLatentNoiseMask`, denoise 1.0,
     the usual pose ControlNet with the skeleton narrowed to 0.8 and heads shrunk to 0.85, then the usual refine).
     Ryo's side and back came out with the kept view's hair, jacket, jeans, chain, bracelets and build. Tomo's side
     matched; the third figure faced front (the feminine skeleton's back figure has face points: blank them), shoes
     changed colour on the drawn figures, and Ryo's jacket back got lettering.
- **Asuka off-duty:** the older turnaround with silver arms is installed, and the older body views with silver arms
  (still oversized, front view pale). Redrawing only the arm areas (`fix_area`, denoise 0.72) gave pink and teal lights
  and no slimmer arms: not used. Lean on the card: redraw the two views from the fixed turnaround.

## "Agree with all" and the agreement count (2026-12-04)
- **Owner:** "i like your picks", for two of three review speed-ups offered after agreeing with all 26 of my leans.
- **Agree with all:** a button on the Dailies list, "Agree with Claude on N…", opens a checklist of the waiting cards I
  have an answer for: thumbnail, my call, and what I'd fix (or the first line of why). Everything starts ticked; untick to
  look yourself. Save writes each as the owner's answer (same path as the per-card Agree); Undo per card as usual.
- **Agreement count:** the Studio home's Recent decisions header and the Dailies panel show "you agreed with Claude on N
  of M this week" (keep vs needs work; picks left out), and name the cards where the owner went the other way. First
  reading: 77 of 78. It is the check on how far to trust Agree with all.
- **Not built:** the likeness flag from the AnimeReID test (option 2).

## Same-canvas turnarounds: second round, first installs, cast candidates (2026-12-04, late)
- **Back view on the feminine skeleton:** its back figure carries face points, and beside a pasted front figure the model
  then draws a second front view. Blanking everything above the neck on that figure gives a real back view (Tomo).
- **Lettering and colour slips are seed luck, not a rule:** Ryo's jacket back had lettering on seed …30 and none on …31.
  Small slips on the two drawn figures (ribbing colour, stripe colour, a hair tuft, a blue tint on black cloth) were
  fixed by pixel colour inside boxes (no GPU). Adding the kept view as a second picture reference (0.5) helped shoe
  colour for Tomo and doubled a stripe: optional, not default.
- **Installed:** Tomo off-duty; Ryo work, off-duty and signature (this finishes Ryo's signature set, so his character
  card exists again). The rejected turnarounds are in each folder's `before/`.
- **Words that now work can hurt:** with "blonde hair, roots (hair)" a second seed drew Ryo with long two-tone hair
  that matches no kept picture. Asked the owner on his card whether the text should say the sandy hair of the pictures.
- **Per-character skeleton from the pose detector is not reliable on our drawings:** DWPose found a figure on 2 of 5
  kept views (Tadamori: shoulders 0.75 of the standard skeleton, head 0.89; Nagi: 1.05 and 1.0) and nothing on Rei,
  Yuki and Wataru (long coats). Fixed factors (0.8 below the neck, heads 0.85) worked on all eight characters drawn so
  far, so the detector stays an optional extra.
- **Cast candidates, nothing replaced:** signature turnarounds for Akira, Wataru, Tadamori and Yuki matched their kept
  body view on the first seed, where the current ones show a different coat or build. Rei's back view lost the fur
  coat and Nagi's third figure broke into a face inset and loose shoes: retried with other seeds.
- **Qwen-Image-Edit angles (other session's test):** also holds identity; slower (80-120 s) and outside the house look.
  Kept as the fallback for backs the same-canvas draw cannot get.
- **Proposed recipe change, waiting for the owner:** `design_sheets.py` draws body views first, then the turnaround
  around the kept front view (masked draw, narrowed skeleton), instead of drawing the turnaround blind.

## Turnaround drawn around the kept front view is now the standard (2026-12-04, night)
Owner: "yes make it the standard, change ryo's hair to sandy".
- **Recipe:** `design_studio sheets --state` now draws the body views first. When `views/three-quarter-front.png`
  exists, the turnaround is drawn around it: `around_view_pose` (shared skeleton, 0.8 wide below the shoulders, heads
  0.85, back figure's face points blanked on the feminine skeleton), `around_view_canvas` (kept figure in the first
  slot, mask over the side and back) and `around_view_workflow` (masked draw at full strength) in
  `narrator/design_sheets.py`. With no front view yet it falls back to the old blind draw. Player-created characters
  (`character_creator`) still use the blind draw: they have no body views.
- **Redo order for an existing outfit:** approve the front body view first, then
  `sheets WHO --state STATE --only turnaround --redo`. The old turnaround goes to `before/`.
- **Retries:** Nagi matched on the third seed (first broke the third figure). Akira 102 has no lettering (101 had some
  on a sleeve). Wataru 101 kept, with trousers and coat tint on the side and back taken out by pixel colour. Compare
  cards posted for Akira, Wataru and Nagi (kept view, current, new); nothing replaced until the owner keeps them.
- **Rei is the miss:** three seeds, and her back view always drops the fur coat. The other session drew Qwen back
  views from her kept front view (`design-data/review/experiments/qwen-angles-hoshikawa-rei/`).
- **Ryo's hair text:** identity "sandy blonde mullet", tags `light brown hair, blonde hair` together. Tested through the
  real command on two seeds: `light brown hair` alone drew brown, `blonde hair` alone drew yellow on one seed, the
  pair drew the sandy colour of the kept pictures on both. ("sandy hair" and "dirty
  blonde hair" are not tags; "blonde hair, roots (hair)" drew two-tone yellow hair no kept picture has).
- **Scene tag lines:** the dead-word swaps approved for `appearance` were also applied to each character's `tags`,
  `required` and wardrobe `tags` lines (same 14 files), so stills and the image gate use the same working words.

## Cast pass with the new turnaround method (2026-12-04, night)
18 turnarounds through the real `sheets --only turnaround` command into a scratch folder, then second seeds for the
misses. Nothing installed: each good one is a compare card (kept view, current, new) for the owner.
- **Posted, lean keep (12 with the three from earlier):** Akira, Wataru, Nagi, Hachi, Jun, Mei Lan, Mitsu, Rin, Asuka,
  Tadamori, Saeko, Captain Ide (work).
- **First-seed hit rate on this pass was lower than on the first ten:** 6 of 16 clean, 2 more on a second seed.
- **What misses, by kind:**
  - *One mechanical arm* (Daichi, Goro, Saeko): the model does not know which arm. The back figure gets it on the
    wrong side, on both arms or not at all. Mirroring the back figure fixed Saeko (no GPU). Daichi and Goro still
    need the arm repainted on the back figure.
  - *Lettering where the kept view has lettering* (Ide, Kenji): the back gets misspelt text or a logo despite the
    negative. Painted plain on Ide; Kenji still open.
  - *Hair length from behind* (Ayame short on seed 1, Kaede's ponytail short on seed 2, Shinji short on both drawn
    figures): the back figure does not see how long the hair is.
  - *Extra insets* (Ayame and Kaede, seed 2): face close-ups drawn in the empty space right of the back figure.
  - *Unusual kept pose* (Old Hara, hand at his chin): hair on the side figure, front-facing third figure, and on
    seed 2 dark marks on the arms that read as tattoos.
- **The refine pass repaints the kept figure a little:** on some seeds the pasted front figure changes hair shade or
  a collar. Seen on Ryo seed 32 and Ayame seed 102. Not fixed; pick another seed when it shows.
- **Left alone:** Ayame (current turnaround is already close), Mama Sato (kimono question open), Yuki (hair word
  open; side face has a black block on both seeds), Rei (Qwen back view from the other session).
- **Later the same night:** Kenji and Yuki posted as compare cards (14 in all). Kenji's back emblem took an area
  repaint (`tools/fix_area`, two tries: the first left an oval, the second removed it but added orange lines, which
  were then taken out by colour). Yuki's black block beside the side face was the far side of her hair drawn black;
  recoloured to her hair's shadow tone.
- **Qwen side and back views pass on all five hard cases** (other session: Daichi, Goro, Kaede, Shinji, Old Hara;
  Rei earlier): the single mechanical arm lands on the correct side, long hair keeps its length from behind, Old
  Hara's hand at his chin holds. Proposed rule, waiting for the owner: same canvas by default; Qwen views for
  one-sided cyberware, long hair from behind, unusual poses and long coats. Building a house-style turnaround from
  the Qwen views is not built yet.

## Owner's answers and the edit model in the sheet tool (2026-12-05, night)
- **Owner kept all 14 same-canvas compare cards and all Qwen angle cards.** The 14 turnarounds are installed (13
  signature sets and Captain Ide's work set); the replaced ones are in each folder's `before/`, colour guides rebuilt.
- **Owner: "yes build it for the six, and do expressions with qwen too."**
- **Turnaround from edited views** (`EDITED_TURNAROUND` in `tools/design_studio.py`: Daichi, Goro, Kaede, Shinji, Old
  Hara, Rei): the kept front view plus Qwen's side and back views of it, pasted on one sheet at one height, then only
  the upscale and a light refine. Two tests decided the settings. A first pass at 0.4 changed details (Daichi's gold
  chain and wing patch, Kaede's sleeve). The usual 0.35 refine redrew the kept figure's face from the words (Old Hara's
  monocle became glasses, Goro's hair went grey); at 0.2 all three figures stay as kept. All six pass a full-size
  check and are posted as compare cards (`test--turnaround-from-edited-views-<slug>`), lean keep, nothing replaced.
- **Worth knowing for the same-canvas standard:** its kept figure also goes through the 0.35 refine, so a kept face
  whose pictures disagree with the bible words can drift there too. Not changed; check the front figure's face.
- **Expressions from one kept face picture:** that picture is the neutral panel and each other panel is a Qwen edit of
  it ("change only the facial expression ... no tears, no sweat drops, no motion lines"). Pilot on four characters: with
  the portrait as the source, Tomo (grey portrait) was right, but Old Hara's and Rin's portraits are in the dark kept
  look, so all six panels came out cyan-washed, and Old Hara's monocle became glasses in every edit. So the source is
  the front head angle (grey light, kept by the owner), the portrait only when there is none.
- **The edit model draws the words it reads.** "Sad", "dry eyes" and "no tears" all brought tears; "wide eyes" and a
  named eye colour cleared Old Hara's dark monocle lens to show the eye; naming his monocle moved it to the other eye;
  naming Rin's sidecut added a shaved side her kept picture hides. But unnamed, Rin's black lips came back plain. So
  each expression is described by brows and mouth only, and of the required marks only lips, teeth, brows and make-up
  are named (`edit_marks`). Expressions now run last in a
  set, so the edit model loads once. Head angles are still drawn from words (the owner's yes named expressions).

## Expressions for the whole cast (2026-12-05, early morning)
- **24 sheets drawn, one per character in the main outfit** (signature; work for Captain Ide and Goro), each posted as
  a compare card (`test--expressions-from-kept-face-<slug>-<state>`, left = in use, right = new). Nothing is installed.
- **First pass: 17 good, 7 not.** Smirk came out as a wink for five women (Asuka, Mama Sato, Mitsu, Nagi, Saeko) and
  no man; Hachi's Confused scowled ("not angry") and her Processing turned the head ("the head does not turn");
  "angry" turned Mama Sato's brown eyes bright red; Nagi's Smile lost her red lips; Asuka's kept head picture is
  framed to the waist, so her face was small; Shinji's grey mechanical eye was redrawn yellow like the other.
- **Wording after the redo** (`_EXPRESSION_EDITS`): Smirk "one corner of the mouth raised, mouth closed", Angry "a
  fierce scowl: eyebrows drawn down and together, teeth clenched", Confused and Processing without their negatives.
  The seven were redrawn; six pass (no winks, Hachi's head stays, Mama Sato's eyes are dark red-brown).
- **Two additions were tried and dropped**, both because of the Old Hara control: "both eyes open" in Smirk drew an
  eye inside his dark lens, and "lip colour" in the keep list (it held Nagi's red lips) turned his white eyebrows
  black and cleared the lens in Smile and Angry. Five of the redo cards (and Nagi's) were drawn with those two
  phrases; the pictures on the cards are checked as they are, but a rerun would use the final wording.
- **Shinji stays open** (card lean: fix): "two different eyes, each exactly as drawn" did not keep the grey eye and
  damaged Old Hara, so it is not in the code. Owner's choice: two yellow eyes, as for Yuki and Kenji, or the sheet in use.
- **Nagi's red lips** are in her kept head picture but not in her notes; if the owner keeps her card, add "red lips"
  to her required marks so the edits name them (that is how Rin's and Mei Lan's lips hold).
- **Asuka**: source cut to head and shoulders by hand for the card; her head angles should be redrawn closer.
- **Slip, fixed:** I created all 24 card folders before checking; the other session's build published them. The seven
  unchecked ones were withdrawn within the hour (no answers had been given) and republished after the redo. Card
  folders now go into `experiments/` only after the check.


## All 30 cards kept; head-angle test (2026-12-05, midday)

- The owner kept all 24 expression cards and all 6 edited-view turnaround cards. All 30 are installed (old sheets in
  `before/`). Shinji's expression sheet was kept with two yellow eyes. Nagi's `required` now has "red lips".
- Owner asked whether head angles should move to the edit model too. Test on four (Old Hara, Kaede, Asuka, Shinji), from
  each kept `headangles/front.png` with the angles add-on:
  - Three-quarter and profile turn well at strength 0.9 (`front-right quarter view` / `right side view`, `eye-level shot
    close-up`).
  - From below and from above came back as copies of the front at 0.9 for three of four. Strength 1.2 turns them.
    Adding plain words ("the camera looks up at the face from below…") overshoots: a bird's-eye view, the mask moved
    over the mouth.
  - Not solved: Shinji's skin turns pale in the turned heads and his grey eye turns yellow; his from-above did not turn
    even at 1.2. The profile's direction (left or right) is not controlled.
- Four compare cards posted (`head-angles-from-kept-front-<who>`): lean keep for Old Hara, Kaede, Asuka; fix for Shinji.
  Nothing is in code yet; the switch waits for the owner's answer on these cards.


## Head angles switch to the edit model for the cast (2026-12-05, afternoon)

- **Owner's go-ahead:** "go with your recommendations and anything else you feel would benefit". Head angles are now
  made from the kept front head for everyone (`design_studio sheets --only headangles`); a set that passes my full-size
  check is installed, the old heads go to `before/headangles/`, and each set gets a card the owner can reject.
- **Installed-on-my-check contract** (agreed with the Studio-redesign session): every such install appends
  `{src, before, at, note}` to `design-data/review/installed.json`; a reject restores `before` and removes the entry.
- **A head that comes back as a copy of the front** (mean grey difference at 256 px under 33) is redrawn once at +0.3
  strength (`nearly_same`). Broad men and hats copy most often. The measure misses mild cases (35 to 37 looked like
  copies for Wataru), so the full-size look still decides.
- **Main outfits, 18 drawn + the 4 from the test:** 16 installed (Old Hara, Kaede, Asuka, Shinji, Akira, Rei, Tadamori,
  Jun, Kenji, Mei Lan, Mitsu, Nagi, Ryo, Saeko, Tomo, Yuki). Held with their old heads until a redraw: Ayame
  (three-quarter barely turns), Captain Ide (from-below copy, cap lost from above), Daichi (below and above copies), Goro
  (below copy), Wataru (below and above near-copies), Rin (the profile shows her shaved side with hair over it: the kept
  front does not show the undercut, so the edit cannot know it; the redraw names it).
- **Shinji:** the edit turns his grey eye yellow. It is recoloured afterwards inside a small box (nothing else moves),
  on the heads and on a corrected expression sheet (card posted, not installed: the owner had kept the two-yellow one).
- **Hachi and Mama Sato fronts were wrong** and every edit copied the mistake. Hachi: white shoulders and a two-colour
  tie, corrected to black shoulders and a pink tie by an edit pasted back below the chin only (face untouched). Mama
  Sato: front hair matched to her portrait. Hachi's expression sheet from the corrected front is on a card (not
  installed, she had a kept sheet); her head angles and all of Mama Sato's are still to draw.
- **Asuka's eyes need no change:** her identity line already says amber; "yellow eyes" is only the drawing word.
- **Other 46 outfits, front heads pre-screened:** seven need a correction before sheets are made from them: Mama Sato
  offduty and work, Old Hara offduty and work, Ryo offduty, Shinji offduty, Asuka offduty.
- **Stopped for Rack Day:** the GPU box was powered down mid-afternoon; the chain was stopped after Hachi's expression
  sheet. Remaining draws (Hachi head angles, Mama Sato, the redraws above) wait for the owner's word that it is back.
- **Rack back, 22:36; owner: "continue if you can".** Running: `chain_resume.sh` (Hachi head angles, Mama Sato
  expressions and head angles, the redraws for the six held outfits), then by itself `chain_others.sh`: expressions and
  head angles for the 39 other outfits whose front heads passed the pre-screen, about 11 hours. Output is NOT in
  design-data: it is in `~/.cache/nightwire-heads-2026-12-05/others/<who>/wardrobe/<state>/` (log `others.log` there;
  `touch STOP` in that folder stops it between outfits). Nothing from it is installed or carded until each sheet has
  had its full-size check. The scripts and the earlier scratch work are backed up in the same `~/.cache` folder.
- **Late evening result: head angles are installed for 23 of the 24 main outfits** (23 entries in `installed.json`).
  Added after the redraws: Ayame, Captain Ide (cap named in the from-above prompt), Daichi, Goro, Hachi (with her
  corrected front head), Wataru (from-below needed strength 1.8), Rin.
  - **Rin's shaved side does not show in the new heads**: the kept front does not show it, and naming it drew half her
    head shaved. Her turnaround and her older heads also disagree about which side it is on. Card says so; an area fix
    on the profile is the way to add it if the owner wants it.
  - **Mama Sato is cards only** (expressions and head angles from the front head matched to her portrait: silver hair
    pulled back, gold pins). Not installed: it changes her look, so the owner chooses between that and the darker hair
    with a fringe. Hachi's expression sheet from the corrected front is also a card only (she had a kept sheet).
  - **Strength ladder that worked for from-below/from-above:** 1.2, then 1.5, then 1.8 (1.8 can add a white glow behind
    the head: Mama Sato's 1.5 was clean, her 1.8 was not). Tomo's from-below barely lifts even at 1.5; left as is.
  - One-off redraws ran through `q_one.py` (scratch, backed up in `~/.cache/nightwire-heads-2026-12-05/`).
- **Flagged front heads, corrected in scratch (not installed; they go on cards with the sheets drawn from them):**
  - Shinji off-duty: grey eye recoloured (this iris is a paler yellow, so the saturation threshold was lowered).
  - Ryo off-duty: yellow tag at the mouth removed by edit, only the mouth area pasted back.
  - Old Hara off-duty and work: editing those fronts failed (lighter skin went chalk white with side hair; a darker
    lens became an eyepatch). What worked: start from his KEPT signature front head and change only the clothes
    ("Change his clothes to a brown knit cardigan over a grey collared shirt. Remove the surgical mask…"; "Recolour the
    white surgical mask under his chin to black: the same pulled-down mask…"). Same face in every outfit. Use this
    for any outfit whose front head drifted from the signature one.
  - Asuka off-duty needs no correction (hood and hand match her off-duty portrait).
  - Mama Sato off-duty and work wait for the owner's answer on her two signature cards (same hair question).
  - These five draw after the overnight batch (`chain_others2.sh`, fronts in `~/.cache/nightwire-heads-2026-12-05/flag/`).
- **First overnight outfit checked early (Akira off-duty):** the six expressions and five heads are one person in one
  outfit; the sheets in use had three different-looking panels. The recipe holds for non-signature outfits.
- **Owner asked for Studio auto-refresh and sections opening in a new tab:** handed to the Studio-redesign session,
  which holds those files; it ships with phase 1 (Home and Review re-read every 60 s; links leaving Home open a new tab).


## Midnight server restart, research, from-below recipe (2026-12-06, 00:30)

- **The overnight batch lost 36 of 39 outfits.** Watchtower on gpu-box restarts ComfyUI and Ollama on its weekly run
  (Sundays 05:00 UTC; next 2026-12-13). The chain did not wait for the server, so every remaining outfit failed in
  seconds and the log still said "drawn". Drawn for real: Akira off-duty and work, Asuka work.
  `chain_others3.sh` reruns the 36 after the corrected-front outfits; it waits up to 30 minutes for the server before
  each outfit and reports INCOMPLETE honestly. Expect it to finish around 10:00 local.
- **Research while waiting** (owner asked): `docs/superpowers/research/2026-12-05-head-angle-edits-and-lora-sets.md`.
- **From-below heads now use the exact angle phrase alone at strength 1.0** (commit 4debd36); the appended sentence was
  what held them still. From-above is unchanged (the bare phrase overshoots to a bird's-eye view).
- **LoRA pilot plan, owner: "do what you think is best":** the first retrain runs two ways (as now, and with close-ups
  at fewer repeats via `FACE_REPEATS`), compared with `lora_ab.py`.
- **Owner kept every head-angle and expression card (2026-12-06).** Installed on that: Mama Sato signature heads and
  expressions (silver, pulled-back hair is her look), Hachi's and Shinji's corrected expression sheets. Shinji's
  signature set is marked checked again (every sheet in it is owner-kept).
- **Tomo and Daichi: looking-up head swapped** for the one drawn with the new recipe; a card each, old head in
  `before/headangles/from-below.kept-1.2.png`.
- **Mama Sato off-duty and work front heads** were a different, younger woman (dark hair, fringe). Remade from the kept
  signature head with a clothes-only edit (indigo kimono + black cardigan; gold floral embroidery + black apron). Their
  sheets draw last, after the rerun (`chain_others4.sh`).

## Other outfits: expressions and heads from the kept front (2026-12-06, from 01:00)

- **Each outfit gets one card** (`sheets-from-kept-front-<who>-<state>`: in use beside new, expressions and heads) and
  is installed when it passes my full-size check; old sheets in `before/`, Reject puts them back.
- **In use so far (13):** Akira off-duty and work, Asuka work and off-duty, Shinji off-duty, Ryo off-duty, Old Hara
  off-duty and work, Ayame work, Captain Ide off-duty, Daichi off-duty and work, Goro off-duty. The rest of the 36 lost
  in the server restart are being redrawn (`chain_others3.sh`), Mama Sato's two after that.
- **Corrected fronts** (wrong front head is copied into every angle, so it was fixed first): Asuka, Shinji, Ryo, Old
  Hara off-duty and work.
- **Looking-up head on an invented background** (sky, ceiling): the tool now tests the border and redraws with the
  next seed, then with the ground named (commits ab13be5, f2d9a23). Naming the ground first held Tomo's and Old Hara's
  heads still, so the seed comes first.
- **Shinji off-duty:** the edits turned his grey eye yellow in five expressions and two heads; recoloured afterwards.
- **Old Hara off-duty "Sad":** came back with black eyebrows and a clear lens; that one panel was redrawn with another
  seed and the sheet rebuilt.
- **Asuka off-duty profile:** the hood reads charcoal in three draws; the darkest was kept and the card says so.
- **Old Hara work's `checked` mark was already stale** before this work and is left unmarked (turnaround not re-checked).
- **Noticed, not changed:** Daichi's skin is clearly darker on his off-duty front than on his work front (both kept).
  Goro's off-duty hoodie has yellow lettering on the chest in the kept front.

## Other outfits, batches two and three (2026-12-06, 03:00–05:40)

- **In use now (25 of 46):** the thirteen above plus Ayame off-duty, Hachi work, Rei evening and slumming, Tadamori
  off-duty and work, Jun off-duty and work, Kaede off-duty and work, Kenji off-duty and work. One card each.
- **Hachi off-duty is not installed:** her kept front has grey-tan skin instead of porcelain white, and every new
  panel copied it. The front was remade from her kept signature head with a clothes-only edit; the pink side pieces
  were then removed because none of her three body views has them. Her set redraws last (`chain_others5.sh`).
- **Rei evening** had no `checked` mark before and still has none.
- **Panels redrawn or mended before install:** Ayame off-duty looking-up head (sky; next seed), Kaede off-duty side
  head (faded out on the right; next seed), Kaede's two looking-down heads (barely tilted at 1.2; redrawn at 1.4,
  still gentle), Kenji off-duty turned head (showed the side with no shaving; redrawn with `front-left quarter view`),
  Jun work side head (chain earring on the wrong ear; painted out from the pixels either side, no redraw).
- **A front that is already a little turned comes back unchanged from the three-quarter edit** (Kenji work, five
  tries: 0.9 to 1.3, both directions, one mirrored the front). What worked: the same trigger at 1.1 with the sentence
  "The head is turned 45 degrees to the side so the far ear is hidden behind the face." One case, so not in the tool.
- **Asking the edit model to remove a small thing from a finished head damaged the rest** (Jun's chain: blocky cheek,
  greyer hair). For a thin object on flat colour, paint it out instead.
- **Tadamori's looking-up heads** look grey at thumbnail size; at full size the face is white with shadow under the
  jaw. Redraws were no better, so the first draws stayed.
- **`ds.plain_ground` only means something for looking-up heads:** an ordinary front head fails it because hair and
  clothes reach the border.
- **Noticed, not changed:** Kaede's design text says a yellow-lime streak; both kept fronts have it white, and the
  new panels follow the fronts. Hachi's hair is brighter cyan on her signature sheets than on her work front (teal).
  Kenji's "Surprised" shows two fangs where his fronts show one.

## Other outfits, batches four to six (2026-12-06, 05:40–09:20)

- **In use at 09:20 (41 of 46):** the 25 above plus Mei Lan off-duty and work, Mitsu off-duty and stage, Nagi off-duty and
  work, Rin off-duty and work, Ryo work, Saeko off-duty and work, Shinji work, Wataru off-duty and work, Yuki off-duty
  and work. One card each. Left: Mama Sato off-duty and work, Hachi off-duty, Tomo off-duty and work, all four of whose
  fronts were remade from the signature head first. (The two earlier counts in this file were one too high; corrected.)
- **Tomo's kept fronts had drifted from the signature head** (no shaved side, tanner skin, a much younger face), so
  every head and expression copied the drift. Both fronts were remade from the signature front with a clothes-only
  edit, then the sets redrawn. A skin tone difference alone (Wataru work, Rin work, Daichi) is noted on the card and
  left; a different haircut or face is remade.
- **"Surprised" drops marks inside the eye** (Mitsu's swirl, Mei Lan's glowing rings): the panel is redrawn with the
  mark named in a "Keep ..." sentence after the standard expression words. Of two seeds one usually overdoes it.
- **An expression can pale the skin** (Mei Lan off-duty "Angry"): two plain redraws stayed pale; naming the skin tone
  ("even grey-tan skin tone across the whole face, no pale or white areas") fixed it.
- **Eye colour drifts are recoloured, not redrawn:** Rin work came back with a teal tint in five expressions
  (desaturated in the eye band); Shinji work's grey right eye came back yellow in five expressions and three heads
  (the left yellow blob in the eye band is turned grey). The search has to be limited to the eye band: his gold
  shoulder pieces count as yellow blobs otherwise.
- **A looking-down head that barely tilts** (the front already looks slightly down) is redrawn at strength 1.4
  instead of 1.2: Kaede twice, Mei Lan, Nagi, Wataru work, Yuki twice.
- **A lost accessory comes back when named:** Wataru off-duty's side head lost his ear cable; redrawn with "Keep the
  black earbud in his ear with its thin black cable ...". That redraw faced right, as did Yuki off-duty's side head;
  both were mirrored so every side head faces left (neither has a one-sided mark).
- **Naming a look can overdo it:** Nagi off-duty's three-quarter head is less heavy-lidded than the front; a redraw
  naming her tired eyes shaded them too hard, so the first draw stayed and the card says so.
- **Review page:** every comparison picture now says which part is old and which is new. A card folder carries
  `layout.json` ({file: "old-top" | "old-left" | {"dir", "parts"}}, plus "swap": "done" once the new one is in use);
  every sheet comparison card has one and the install script writes it for new ones. Keys on the page: R = redo, X = reject.
- **Noticed, not changed:** Mei Lan's skin is grey-tan on both kept fronts (design says light skin). Wataru's work
  front is lighter than his tan signature head. Shinji's work front has a dull yellow-grey right eye rather than grey.

## Other outfits finished; what the owner caught (2026-12-06, 09:20–10:40)

- **All 46 other outfits are in use**, one card each (`sheets-from-kept-front-<who>-<state>`), with Mama Sato off-duty
  and work, Hachi off-duty and Tomo off-duty and work added. All five came from a front remade from the signature
  head with a clothes-only edit.
- **Owner, through the Studio session:** the sheets made from a kept front look lower quality than the portraits and
  turnarounds (thin even lines, flat shading: the edit model's look), and Mama Sato's gold ear piece is missing. Both
  true. My checks compared each new panel with the front head it came from, never the front head with the design's
  required marks or with the house look. My lean on her two outfit cards is changed from keep to redo.
- **Mama Sato's ear piece is missing upstream:** her signature front, three-quarter and profile heads (kept) have plain
  ears; only her portrait has the piece. An edit with the portrait as a second reference picture (`image2` on the
  edit node) adds it cleanly. Card `mama-sato-front-ear-piece` shows one ear and both ears, not installed; her three
  outfits are redrawn from whichever front is kept. My lean is both ears, because one-sided marks drift.
- **Audit of all 24 main front heads against required marks and portraits:** Mama Sato's ear piece is the only
  required mark the portrait has and the front lacks. Noticed, not changed: Mei Lan's beauty mark is on the other
  cheek from her portrait and her gold hair ornament is much smaller; Nagi's grey streak and Wataru's grey temples
  are in the design words but on neither portrait nor front.
- **House-line refine pass:** the Studio session is testing a low-strength redraw in the house style on each panel
  (Mama Sato off-duty first, 0.2 and 0.25). If the owner keeps it, it runs over every set made from a kept front
  (46 other outfits and 24 main ones), with the eye and mark checks repeated after it.
- **Mama Sato's Angry eyes came back bright red** on all three outfits; recoloured to her brown on the two new ones
  before installing. The signature sheet was already kept, so its recolour is a card (`mama-sato-angry-eyes-brown`),
  not installed.
- **A clothes-only edit can leave a blotchy wall behind the head** (Hachi off-duty): `ds.flatten_background` on each
  panel, then the grid and strip rebuilt.
- **Rule from now on:** before anything is drawn from a front head, tick that front against the design's `required`
  list and its portrait; and compare one new panel with the portrait for finish, not only for content.

## Other outfits: turnarounds redrawn from the body view (2026-12-06, 10:40–13:00)

- **Audit:** with expressions and head angles in use for all 46 other outfits, their turnarounds were compared with
  each main sheet. 22 disagree: no back view or a wrong figure count (Ayame both, Ide off-duty, Rei slumming, Mei Lan
  both, Nagi both), or another person's build, hair or skin (Daichi, Goro, Hachi, Jun both, Old Hara, Wataru both,
  Shinji both, Tomo both, Tadamori both). Asuka is left as the owner decided earlier; Mitsu off-duty, Akira off-duty,
  Kenji work and Saeko work looked acceptable and were not redone.
- **Method:** the one the owner kept for six main outfits on 2026-12-05 (`_turnaround_edited_views`), called from a
  scratch script for these outfits: front body view, its side and back from the edit model, pasted, light refine.
  All 22 are compare cards (`turnaround-from-edited-views-<who>-<state>`: body view, turnaround in use, new), nothing
  installed; keep swaps the turnaround.
- **A clothes swap with the old outfit picture as second reference copies that picture's person** (face and hair, not
  only the clothes): Tomo both outfits and Shinji off-duty came back as the wrong person. Words only, from the
  signature body view, kept the person. A second reference is safe only when it shows the same person (Shinji work,
  Mama Sato's ear piece). Tomo's and Shinji's body views in use still show the old person; they are redone from the
  same remade fronts if the owner keeps the turnarounds.
- **A long hanging cable on the body view becomes cables down the side and back** (Wataru off-duty; the design says
  to the collar). Painted out below the collar on the front, side and back views before pasting; the redraw is clean.
- **Words can be added after the angle trigger:** Nagi's work back view lost her bun; the back view redrawn with
  "hair tied in a single small round bun at the back of her head" after the trigger sentence has it.
- **Rei's slumming coat was beige on the body view; the design says white fur.** A colour-only edit of the front
  ("change only the colour of the long coat") gave a white fur coat with the same person, and the turnaround is
  drawn from that. The body view in use is still beige.
- **Noticed on the new turnarounds, written on the cards:** Old Hara's arms are still too muscular (body view);
  Tadamori's work hair has a short tail the main sheet lacks; Mei Lan off-duty has slim cropped trousers and heels
  where the design says wide trousers and flats; Jun's work build is broader than the main sheet; scrambled lettering
  on Ide's jacket and Daichi's and Goro's hoodies; Tomo's work jacket is half open.
- **Checks that caught these:** each new turnaround beside its body view and the main sheet, then the three heads at
  near full size. The refine pass did not change eye colours here (Shinji's two eyes stayed different).

## Owner's verdicts read; other-outfit front heads audited; LoRA exclusions re-cleaned (2026-12-06, 13:00–)

- **Read from the review store (17:44–17:47 UTC), acted on:** 17 of the 22 other-outfit turnaround cards kept, so
  those turnarounds are in use (old sheet in `before/turnaround.png`, the edited side and back in `angles/`). Not yet
  decided: Tomo ×2, Shinji off-duty, Nagi work, Rei slumming. Mama Sato's brown Angry eyes kept and in use. The
  house-line card kept (repos-b1, `b3f88cf`). Mama Sato's ear piece: both ears kept, with the note "ear pieces are
  too large and should outline the ear more discreetly", so the front is being remade smaller before her three
  outfits are redrawn.
- **LoRA exclusion list re-cleaned** (`tools/photo_first/lora_exclude.json`): entries for sheets that have since been
  redrawn were dropped after looking at each current picture (file dates are not a reliable sign of a redraw), then
  the entries for the 17 turnarounds now in use. New entries for what the audit below found.
- **Gap in my earlier check:** the "front head against portrait and outfit words" check had only been run on the 24
  main outfits. For the 46 others the front had only been compared with the panels made from it, which all inherit
  its faults. All 46 now compared with their portrait, body view and outfit words.
- **What the audit found, and what is being done (all as compare cards, nothing installed):**
  - Old Hara, all three outfits: a tuft on top and dark hair at the temples on the front, which the turned heads grow
    into a full fringe of hair. He is bald. Front remade bald, heads and expressions redrawn from it.
  - Rin work: front head wears a black jacket with a white hood lining; the outfit is an oversized white hoodie.
    A words-only clothes edit of that front gives the hoodie with the same face.
  - Kenji work: the vest has black sleeves on the front head; the outfit is sleeveless.
  - Mitsu stage: the glowing collar is orange on the face set and cyan on the body; the outfit says cyan. Hue-only
    recolour of the ring on all 11 panels (card `mitsu-stage-collar-cyan`).
  - Hachi off-duty: the face set has the cream cardigan the outfit asks for, but the body view, and so the
    turnaround kept today, has a short white jacket and an exposed core. Body view remade with the cardigan and a
    new turnaround drawn from it.
  - Captain Ide off-duty: heavy fringe on the front where every other sheet has his hair up. The first hair edit also
    thickened his beard into a full goatee, so it is being retried with the beard named as kept.
  - Shinji off-duty: hair all grey and loose on the front; black swept back with grey streaks on the main sheet.
  - Daichi work: fur collar black on the face set and portrait, white on the body view.
  - Wataru, all three outfits: tan skin on the face fronts (the design says tan), pale on every body view and
    turnaround. Not touched; the owner is asked which it should be.
  - Ayame off-duty: body view has a leopard choker where the face set and portrait have a leopard collar. Minor, left.
- **An edit with a second picture can come back as an edit of the second picture:** "…as in the second picture" on
  Mama Sato's ear piece returned her portrait with a band across the face, twice. Retried with words only.
- **A hair or clothes edit can restyle what it was not asked to touch:** Old Hara's bald edit also thickened his
  eyebrows and removed his forehead lines; Captain Ide's hair edit thickened his beard. Naming the part to keep
  ("keep the forehead wrinkles and the thin white eyebrows exactly as they are") is the retry.

## Audit fixes as cards; the house line on sets already in use (2026-12-06, 14:00–)

- **New compare cards from the audit (nothing installed):** `mitsu-stage-collar-cyan`,
  `rin-work-white-hoodie-face-set`, `hachi-offduty-cream-cardigan-body`, `captain-ide-offduty-hair-up-front`,
  `daichi-work-black-fur-collar-body`, `mama-sato-ear-rim-smaller`. Old Hara's three bald sets and Kenji's sleeveless
  work set follow as cards once drawn.
- **Mama Sato's ear pieces (owner's note: too large, should outline the ear more discreetly):** eight words-only tries.
  "Ear cuff" wordings gave hoop earrings; "one small piece" and "thin bar" gave exactly that. What worked was
  describing the result as a size change of what is there: "shrink the gold ear pieces to half their size so each one
  only frames the ear: a narrow gold and black rim around the ear, close to the head, no wider than the ear".
- **Kenji's vest:** "make the vest sleeveless" simplified the vest (collar, trim and zip lost). "Remove only the black
  sleeves… Keep the blue vest exactly as it is, with its high collar, white trim and zip" kept it.
- **Old Hara's eyebrows, my over-correction:** the first bald edit drew thick black brows, so the retry said "keep the
  thin white eyebrows"; his design says thick white eyebrows, and the word "thin" thinned them on all three outfits. I
  only saw it when the Angry panel of the set drawn from that front came back with black brows. Fix without another
  edit: the brows from the front in use are pasted back onto the bald edit (white-pixel mask of both pictures inside
  the brow band, grown 12 px, feathered). The face under an edit stays in register, so a part inside the face can be
  restored this way; the scalp could not (the head outline moves). **Lesson: a "keep X" clause must describe X the way
  the design does, not the way the last failure looked.**
- **Shinji off-duty hair:** a hair edit with his main front as second picture lost the grey streaks and copied the
  police insignia onto his off-duty coat. A second picture of the same person brings its clothes details along.
  Left as is; the owner is asked whether the all-grey loose hair is wanted off duty.
- **An edit can add a brand-like mark:** Hachi's new turnaround had a tick on the side shoe. Painted out; every new
  body picture is checked for logos and lettering before it is carded.
- **House line on sets already in use** (the owner kept the house-line card; `b3f88cf` applies it to new sheets):
  a scratch pass does the same for installed sets: the five heads and six expression panels each go through
  `design_studio._house_line` (0.25), the strip and grid are rebuilt, `headangles/front.png` stays as the kept source.
  Expression panels are cut from the labelled grid, so the label is painted out first (box sized from the label's
  length; a fixed box touched hair beside short labels). Undo: `<outfit>/before/line/`; a `house-line` file marks a
  lined outfit. Pilot on Kaede and Shinji (main outfits): faces, marks and Shinji's grey eye kept; colour drift 3–5
  (Lab, face crop). Known cost: bright eye colours come back a little duller (Kaede's green), and a few-pixel speck can
  appear. About 14 minutes an outfit, so the 60 outfits run in blocks of eight with a check page after each.
  Outfits with a fix card open (Old Hara ×3, Mama Sato ×3, Rin work, Kenji work, Mitsu stage, Captain Ide off-duty)
  are skipped; their new sets are lined as they are drawn.
- **The eyebrow paste, second try (17:20):** the first mask took every near-white pixel in a band across the brows, and
  the band reached past the head, so the background beside it counted as "white" and the old temple hair came back
  with it. On the front it was a faint shadow and I passed it; the three-quarter and side heads drawn from that front
  grew hair again, which is the fault the whole fix was for. The mask now drops any white patch that touches the band's
  edge (background, mask strap), leaving the two brows only. **Check for a pasted region: view the join at full size,
  and judge a front by the turned heads drawn from it, not by the front alone.** Old Hara's three sets are redrawn
  from the corrected fronts. Card added: `kenji-work-sleeveless-face-set`.
- **House line, first block of main outfits (19:00): two things the pilot did not show.**
  - **It moves colours toward the design words in small patches, mostly irises.** Kaede's green came back duller;
    Shinji's grey eye picked up yellow-brown in Angry and Neutral (I had only looked at Surprised in the pilot);
    Asuka's salmon-orange eyes became gold. Scratch pass `chroma_fix.py`: the drawing stays in register, so the
    lined picture's lightness is kept and the old picture's a/b colour is put back where colour moved by more than 14
    while lightness moved by less than 22 (an iris changes colour, not lightness; an edge that shifted a pixel changes
    lightness, and colour restored there would fringe). A first version used a width test instead and lost narrowed
    eyes. Applied to every lined outfit after a look, except where the lined colour is nearer the design: Asuka
    (design: yellow eyes; portrait: amber) keeps the gold. Undo per outfit: `before/line/prechroma/`.
  - **Hachi's cyan hair breaks:** green blotches all over the hair in every panel. Restoring colour leaves the
    blotches as mottled lightness, so her main outfit is back as it was (`before/line-undone/`) and her three outfits
    are left out of the pass. Her drawing is the house look's own reference, so nothing is lost. After each block:
    any outfit whose restored patches cover more than 2% of a panel is viewed at full size.
- **Old Hara's sets redrawn from the corrected fronts (20:20):** bald from every angle on all three outfits. Three
  panel faults, each a different kind:
  - **A ceiling behind two looking-up heads** (signature, work): thin grey lines on light grey, which `plain_ground`
    passes, so the sheet code's retry never ran. Fixed without the GPU: `flatten_background` with the grey set to the
    median of the panel's top corners keeps the head and replaces the ground (scratch `flat_ground.py`).
  - **Hair at the nape on the work side-on head:** the black mask strap round the ear reads as hair to the turn edit.
    Redone as a clean-up edit of that one panel.
  - **Black eyebrows and a darker face on off-duty Angry:** redone with the eyebrows, skin tone and monocle named.
  Card: `old-hara-signature-bald-face-set`; work and off-duty follow when those two panels pass.
- **Coloured specks inside black areas:** the line pass leaves green dots in ear shadows, dark hair and coats. They are
  too small and too dark for `keep_colour`. Scratch `despeck.py`: where the unlined pixel was dark and neutral
  (L<90, chroma<8) and the lined one is dark (L<110) with chroma>12, the unlined colour comes back. Run on the nine
  lined outfits and the four cached sets; to be run after every block.
- **`keep_colour` is in `_house_line` since `9874757`** (the other session folded the restore rule in), so blocks from
  the second on keep their colours in the pass itself; `chroma_fix.py` stays as the check.

## Owner's second round of verdicts acted on (2026-12-06, 21:00–)

- **Read late:** the owner decided these at 16:03 and 18:07 local; I read the store at 21:00, on a publish the other
  session asked for. From here the store is read at every publish and every time a GPU step reports.
- **Kept, now in use** (everything replaced is in `<outfit>/before/kept-2026-12-06/`; turnarounds also in
  `before/turnaround.png`):
  - Face sets: Rin work (white hoodie), Kenji work (sleeveless), Mitsu stage (cyan collar; not lined yet, queued).
  - Body view + turnaround: Hachi off-duty (cream cardigan), Daichi work (black fur collar).
  - The last five turnaround cards: Rei slumming, Nagi work, Shinji off-duty, Tomo work, Tomo off-duty. For the four
    built on a remade front figure (all but Nagi) that figure is now the outfit's front body view too.
  - Captain Ide off-duty front (hair up): his set is being drawn from it.
- **Three-quarter back views:** the body views were two separate drawings from words, so six outfits whose front body
  view changed (Hachi off-duty, Daichi work, Tomo ×2, Shinji off-duty, Rei slumming) still have the old back view.
  Being redrawn as edits of the new front (`back-right quarter view`, strength 0.9, two tries each).
- **Mama Sato's ear rim: redo, no note.** Three more tries queued for one card: an ear-sized black plate with a thin
  gold edge (nearest her portrait), a rim half as thick with no black line, and a small clip on the upper ear only.
- **LoRA exclusions:** 92 → 83. Dropped what the kept cards resolved (Rin and Kenji work faces, Hachi off-duty front
  view and turnaround, Nagi work turnaround, Rei slumming front view and turnaround front); Hachi's off-duty back view
  stays excluded until redrawn.
- **Old Hara's signature bald face set kept (21:00) and in use**; his three signature head exclusions dropped (83 → 80).
  Undo in `old-hara/wardrobe/signature/before/kept-2026-12-06/`.
- **Older fix notes checked against the store** (prompted by the other session's "redrawn tickets without a card"):
  five of those tickets were already answered by later kept cards, so no new cards. Three were still open and are queued
  ahead of the remaining line blocks:
  - Hachi's off-duty and work portraits (the grey-ground copies): green spots in the hair. Painting over from the
    neighbouring hair (cv2 inpaint) smeared; a hue-only recolour left grey mottling. Queued: `tools/fix_area.py` on the
    hue-corrected copy, at 0.5 and 0.65.
  - Tomo's off-duty faces, "looks like a guy" (the same faces were kept in the coat and the jacket, where the high collar
    hides the neck): two front tries, slimmer neck and narrower shoulders, one also with a slightly softer jaw.
  - Asuka's off-duty body views (note of 12-04) were never redrawn after her turnaround was fixed: both views as edits
    of the turnaround's front figure, two tries each (`q_view3.py` in the scratchpad).

## Follow-ups to the kept cards, in use and carded (2026-12-06, 22:00–23:30)

- **House-line block B passed** (Tadamori, Jun, Kenji, Mei Lan, Mitsu, Nagi, Rin, Ryo signature): crisper lines, colours
  held (drift 2.5–4.0), nothing for the colour repair to do since `ea0f42f`. Mitsu's stage set lined after her keep
  (drift max 3.7). Undo in each outfit's `before/line/`.
- **Old Hara's work and off-duty bald face sets are carded, not installed.** One panel redrawn in each (work: side-on
  head had dark hair behind the ear; off-duty: angry face had black eyebrows). Known flaw on the off-duty card: the sad
  face's monocle lens is see-through; that panel is queued for a redraw.
- **Back views drawn from the kept fronts are in use** for Daichi work, Rei slumming, Shinji off-duty, Tomo work and
  off-duty (one of two tries each, picked at full size; `views.png` rebuilt). Each has its own card marked as in use,
  so the owner sees it and can send it back; undo in `before/kept-2026-12-06/`. Hachi's off-duty back view is held:
  both tries drew a brand-like tick on her sneaker (one also a red patch), and painting it out by hand left the
  outline. Queued for `tools/fix_area.py`.
- **Captain Ide's off-duty face set (from the kept hair-up front) is in use** and carded the same way. The old set had
  the fringe and a chin beard; the new one follows the kept front (hair up, light stubble).
- **Mama Sato's ears, third card:** a thin gold line along the ear's edge, or a small gold pin; the ear-sized black
  plate came out larger than the ears and was left off the card.
- **LoRA exclusions:** 80 → 77 (Daichi work and Rei slumming back views, Captain Ide's off-duty from-above head).
- **Fix tickets:** the other session's change (`a768aa5`, owner-approved) closes a ticket when the same picture is
  kept on a later card. It also closes Asuka's off-duty body views, which were never redrawn after her 12-04 note;
  that redraw stays queued and goes on its own card.
- **Hachi's green hair spots (her note on both grey-ground portraits):** `tools/fix_area.py` on the hue-corrected copy at
  0.65 is clean; 0.5 left white flecks and a rainbow streak. A 7-pixel median on the light hair fill only (lines,
  shade and skin untouched) removes the last speckle. Carded, not installed (`hachi-green/{work,offduty}-final.png`).
- **Tomo's off-duty front:** of two tries, the one that keeps the hood and raises the neckline is picked (the other
  turned the hoodie into a roll-neck). Her off-duty face set is being drawn from it for a card.
- **Asuka's off-duty body views** are redrawn from the turnaround's front figure and carded, not installed. Her
  turnaround disagrees with itself (front: hood down; back: hood up); the new back view follows the front and the card
  asks the owner.
- **Small repairs (00:15):** Hachi's sneaker mark is gone at `fix_area` 0.8 (0.65 left a glowing blob in its place); her
  off-duty back view is in use and carded, exclusions 77 → 76. Old Hara's off-duty sad face is redrawn with the dark
  lens and pasted into the cached set; the first off-duty card is retired (no verdict on it) and replaced by
  `old-hara-offduty-bald-face-set-2`. Tomo's off-duty face set from the higher-neck front is carded, not installed.
- **House line, third block (02:05–02:40, 2026-12-07):** Saeko, Tomo, Wataru and Yuki signature; Shinji work; Akira
  work and off-duty; Asuka work. Seven pass as drawn (colour drift 2.1–3.6, `chroma_fix.py --dry` 0%).
  **Saeko's signature set came back with a whole-picture cast:** blacks turned blue-grey, the ground lavender with a
  pale halo round the figure, the grey ground of the turned heads darker and blotchy, one green strand in the side-on
  hair (drift 6.2–9.2 against 2.5–4.0 elsewhere). `keep_colour` and `chroma_fix.py` do not see it: each pixel moved by
  less than their threshold, and they look for patches. A black-on-black character has nothing coloured to anchor the
  pass. Repaired without the GPU (scratch `cast_fix.py`, copy in `~/.cache/nightwire-heads-2026-12-05/`): the lined
  lightness stays; the unlined a/b comes back wherever lightness held; the flat ground (found by the top corners'
  lightness, head strip handled head by head) goes back to the unlined ground; and colour is removed wherever the
  unlined picture had none within a few pixels. Drift after: 3.2–3.8. Undo: `before/line/precast/`.
  **Check after every block: any outfit whose drift is above 4.5 on most panels gets `cast_fix.py`, then a look.**
  Expect it again on Saeko's work and off-duty outfits.
- **House line, fourth block (03:55, 2026-12-07):** Asuka off-duty; Ayame work and off-duty; Daichi work and off-duty;
  Goro off-duty; Rei evening and slumming. All eight pass as drawn (drift 2.1–4.4, `chroma_fix.py --dry` 0–0.02%,
  no overall a/b shift). Rei sits at the top of the range (3.3–4.4) because the pass redraws her fine silver hair
  strands, not from a cast; checked at full size (Rei evening Surprised, Ayame work Angry). `despeck.py` run on all.
  Blocks E, F and G (the last 23 outfits) are queued behind it; Hachi, Mama Sato, Old Hara work/off-duty and Tomo
  off-duty stay out until their cards are answered.

## Owner's third round of verdicts acted on (2026-12-07, 05:40–)
- **Read at 05:38 after the owner wrote "reviewed" (answers at 10:37 UTC):** keep on all seven "in use" cards (Captain
  Ide's off-duty faces, six back views), on Old Hara work and off-duty-2, Tomo's higher-neck off-duty faces, Asuka's
  off-duty body views (hood down from behind stands), Hachi's two repaired portraits, and on **both** pictures of the
  Mama Sato ear card. On the Rin still card `life-rin-kageyama-1`: still keep, turnaround keep, **portrait redo**.
- **Installed (scratch `install16.py`, undo in each outfit's `before/kept-2026-12-06/`):** Old Hara's work and
  off-duty face sets and Tomo's off-duty set (each with the `house-line` marker), Asuka's off-duty front and back
  views with `views.png` rebuilt, Hachi's work and off-duty `portrait-grey.png`. LoRA exclusions 76 → 70 (Old Hara's
  six work/off-duty head angles are bald now).
- **Mama Sato's ear: both options kept, so the thin gold line is used** (my lean on the card; it is the one that still
  reads as the ear piece in her portrait). Her off-duty and work fronts are remade from the thin-line signature head
  with the same clothes-only edits as before, then all three face sets are redrawn, each on its own card.
- **Rin's portrait, and the recipe for step 3:** her three portraits were drawn from words in the dark look on
  2026-12-01. They are washed cyan (face and white hoodie both cyan) and the hair is a bowl cut, unlike the front head
  the owner kept. The redo is made FROM the kept grey head: the edit model relights it as a night scene (neutral light
  on the face, colour only behind, per the hero-still rule), then the house refine upscales it to 3072. Two lighting
  wordings on the signature head and one on the off-duty grey portrait are drawn (scratch `q_port.py`); nothing is
  installed before a card.
- **House line, fifth block (05:44):** Tadamori, Jun and Kaede work and off-duty, Kenji off-duty, Mei Lan work. All
  pass as drawn (drift 1.9–4.6, no overall shift; Kaede work is highest because her saturated orange hair is redrawn
  strand by strand). Blocks F and G are held until the Rin and Mama Sato follow-ups have had the GPU.
- **Rin's portrait tries (06:25):** the relight edit keeps the kept head exactly (face, hair, pink streaks, piercings,
  black lips) and the 0.25 refine gives a clean 3072 picture. Wording "a" (neon room, cool rim light) turns skin and
  hoodie violet; wording "b" (near-black, teal glow behind, one soft warm-white light) keeps skin, eyes and streaks in
  their own colours but the white hoodie reads dark khaki. Both are on one card,
  `rin-signature-portrait-from-kept-head`, not installed; my lean is "b". The owner's pick sets the recipe for step 3
  (one portrait per outfit, source = the outfit's kept front head or grey portrait). The same edit from her off-duty
  grey portrait also held (`port/rin-kageyama-offduty-a.png`, not carded).
- **Mama Sato, thin gold ear line:** off-duty and work fronts from the thin-line signature head with the earlier
  clothes-only wording plus "the thin gold line along the edge of each ear" in the keep list; the line held in all four
  tries (seed offset 0 used for both). Signature set drawn: the line is on both ears in all eleven; Angry came back
  with bright red irises a third time (`eye_brown.py` again). Card `mama-sato-signature-thin-ear-line-face-set`, not
  installed because the owner kept both ear options and the thin line is my pick. Off-duty and work sets are drawing;
  blocks F and G follow them.
- **Mama Sato's off-duty and work sets with the thin ear line (07:20):** the line is on both ears in all eleven of
  each; clothes unchanged. Angry irises came back red on both and are recoloured (`eye_brown.py`; off-duty needed the
  finer mask, opening 2, because its irises are narrower). Cards `mama-sato-offduty-thin-ear-line-face-set` and
  `mama-sato-work-thin-ear-line-face-set`, not installed. Blocks F and G are running.

### House line, sixth block (2026-12-07, 09:10–09:25 local)

- Lined: Mei Lan off-duty, Mitsu off-duty, Nagi work and off-duty, Rin off-duty, Ryo work and off-duty, Saeko work.
- Drift numbers 2.0–3.7 for six outfits (normal range). Ryo work reads 3.8–5.0 with no overall colour shift (a/b 0–1):
  checked at full size, it is the holographic jacket's busy pattern being redrawn, colours hold. Passes.
- Saeko work came back with the same blue-violet cast as her signature outfit (6.0–9.6, a/b shift up to 2/−4), as
  expected. Repaired with the scratch `cast_fix.py` (no GPU); now 2.9–3.5. Undo in `wardrobe/work/before/line/precast/`.
  Profile checked at full size: grey ground flat, hair neutral, chrome hand and red cuff unchanged.
- Colour-patch check 0.00–0.02 % on every file. Speck clean-up applied to all eight.
- Store read at 09:10: no answers newer than 10:39 UTC. Seventh (last) block started by itself at 09:10: Saeko off-duty
  (expect the same cast repair), Tomo work, Wataru work and off-duty, Yuki work and off-duty, Shinji off-duty.

## Owner's fourth round of verdicts acted on (2026-12-07, 10:30 local)

Answers at 15:30–15:32 UTC, plus the owner in chat: "i would really love for the art style to remain like that old in
use ones but applying the new character sheet references to maintain character accuracy."

- **Mama Sato, thin ear line, all three face sets: kept.** Installed (`install17.py`, undo in each outfit's
  `before/kept-2026-12-06/`), `house-line` marker written, cards marked in use. No LoRA exclusion changes.
- **Rin signature portrait:** night-colour try kept; the plain-light try (my lean) marked fix: "redo portrait to look
  like old in use one, but updated using the new reference images for character". I read the first Redo wrongly: the
  old portrait's look (near-black ground, hard cyan light, deep shadow, wider chest-up framing) is wanted; only the
  character was off. Nothing installed yet; the kept night-colour picture stays as the fallback.
- **New portrait direction (replaces the kept-head relight recipe, `q_port.py`):** start from the old in-use portrait,
  correct the character from the new sheet. First test `q_port2.py`: the edit model gets the old portrait as picture 1
  and the kept front head as picture 2 (the edit node takes up to three pictures); the refine pass takes its style from
  the old portrait, with the colour-wash negatives dropped. Four edit tries on Rin signature queued behind the last
  line block (`chainR.sh`). This is the pilot for step 3 (one portrait per outfit) and the same rule goes for step 4
  stills.
- Yuki still ed-61: kept, nothing to do.

### House line, seventh and last block (2026-12-07, 10:47–10:55 local)

- Lined: Saeko off-duty, Tomo work, Wataru work and off-duty, Yuki work and off-duty, Shinji off-duty.
- Six outfits read 2.1–3.5 (normal). Saeko off-duty came back with her usual blue-violet cast (6.8–10.6); repaired
  with `cast_fix.py`, now 3.4–4.1, undo in `wardrobe/offduty/before/line/precast/`. Colour-patch check 0.00–0.01 %.
- **The house line pass is complete:** every outfit carries the line except Hachi's three (her drawing is the look's
  own reference). Mama Sato's three carry it through the sets installed today.
- Still open for the owner: Wataru's skin is light on his work sheet and dark on his off-duty sheet.

### Rin signature portrait redone from the old portrait (2026-12-07, 10:48–11:10 local)

- `q_port2.py`, seven edit tries. Wording that only says "replace the hair and face" changed almost nothing (b0, b1).
  Wording that describes the kept cut changed the hair but dropped the fringe over one eye (a0, a1). Wording that says
  the fringe ends above the eyebrows "so both eyes and both eyebrows stay fully visible" gave three usable tries
  (c0–c2); c2 is nearest the kept head (pink strands both sides, rings, black lips). All seven kept the old portrait's
  ground, cyan light, hoodie and pose untouched.
- Full-size refine (style reference = the old portrait, 0.4; denoise 0.25) left a small green spot in the brightest
  cyan (c2: hair; c0: a blotch on the cheek). Removed on c2 without the GPU by taking colour and lightness from the
  upscaled edit where the two differ by more than 20 in a/b (0.09 % of the picture): `port2/…-c2-final.png`.
  For the batch: run this repair after every refine, or try the refine at a lower denoise.
- Carded as `test--rin-signature-portrait-old-look-new-character--e53695c179` (kept head | old | new), lean keep, not
  installed. GPU freed.

### Portrait redo recipe, pilot on Rin's other two outfits (2026-12-07, 11:05–11:35 local)

- **General wording fails.** "Copy the haircut, eyes, lips and piercings of picture 2" with no description (g0, g1) and
  a short one-sentence template (h0, h1) both left the old portrait almost unchanged; "pale grey eyes" under cyan light
  came back as blank white eyes. Do not use either.
- **What works** (k0 on work and off-duty, c0–c2 on signature): four separate sentences — "Redraw the woman in picture
  1 as the character shown in picture 2." / "Copy the haircut of picture 2 exactly: <cut, fringe, colours>." / "Copy the
  face of picture 2: <eyes with dark pupils, lips, ear jewellery>." / "Keep the lighting of picture 1 exactly: <its
  light, shadow side, ground>. Keep the <garment>, the pose, the framing and the painted style of picture 1 unchanged."
  It is seed-dependent: one try in two changes enough, so draw two or three and pick the one that differs from the old.
- Steps per portrait: `q_port2.py edit` ×2–3 → pick → `q_port2.py refine` → `portfix.py` (colour-spot repair, no GPU;
  0.01–0.69 % of the picture on Rin's three).
- Carded, not installed: `test--rin-work-portrait-old-look-new-character--9dce49f178`,
  `test--rin-offduty-portrait-old-look-new-character--cd9e4225df`. Off-duty changes little (rings, pink ends) because
  the old portrait was already close; its eyes stay narrow as in the old picture, flagged on the card.
- **For the batch (step 3):** the hair and face sentences are written per outfit by me from the kept front heads; the
  runs, picks by difference and cards go to a subagent. Waiting on the owner's answer to the three Rin cards first.
- Seen in passing: Rin's three kept front heads do not share one haircut (signature: side-swept bob; off-duty: wispy
  pixie; work: tousled with streaks). Not changed; the owner kept each set.

### 2026-12-07 (evening) — Rin's three portraits in use; triage of the other 67 portraits

- **Owner kept all three "old look, new character" Rin cards (18:33 UTC).** Installed as `portrait.png` for signature, work
  and off-duty; the old portraits are at `<outfit>/before/portrait-2026-12-07.png` (also what `q_port2.py` reads as the
  source from now on). Cards marked done. The play-screen icons (`tools/export_character_art.py`) are not re-exported yet;
  do that once, after the portrait pass.
- **Owner asked whether the other portraits need the same redo, and what happens to the ones in a different style.**
  Compared every in-use portrait with its kept front head (contact sheets, scratch only). Result for the 67 non-Rin
  portraits:
  - **Clear character differences, redo with the Rin recipe (30):** Ayame ×3 (hair, face), Goro ×2 (hair, beard, age),
    Rei ×3 (curls vs smooth hair with fringe, skin shade, evening neckline), Kaede ×3 (hair up vs down, streak colour, small
    framing), Mama Sato ×3 (bun, pins, ear line, kimono; off-duty clothes wrong), Nagi ×3 (short wavy bob vs sleek bun,
    skin), Old Hara ×3, Shinji ×3 (grey-streaked hair), Wataru ×3, Daichi ×3 (chain colour, framing), Hachi off-duty
    (cardigan).
  - **Already close (28), full-size check before deciding, redo only where a real difference shows:** Akira ×3,
    Captain Ide ×2, Hachi signature and work, Jun ×3, Kenji ×3, Mei Lan ×3, Mitsu ×3, Saeko ×3, Tadamori ×3, Yuki ×3.
  - **Not in the dark look at all (9):** Asuka ×3, Ryo ×3, Tomo ×3, the new cast, who never had a night portrait (white
    ground, sheet look, uneven framing). Plan: a new night portrait from the kept head (`q_port.py`, the night-colour
    method the owner kept on Rin's earlier card), with the cast's old portraits as the look to match; pilot one and card
    it. Tomo waits for the open "looks like a guy" fix on the off-duty sheet.
  - Waiting on earlier open questions before their redo: Wataru and Daichi (skin tone), Shinji (off-duty hair), Kaede
    (streak colour).
- **Where the design text and the kept head disagree, the kept head leads and the card says so** (Ayame's text says
  slicked-back hair and a mature hard face; her kept head has a side-swept parting and a softer face. Rei's text says gold
  drop earrings; her kept heads show silver or pearl. The prompts keep Ayame's stern look and Rei's gold earrings).
- **Batch 1 running:** Ayame ×3, Rei ×3, Nagi ×3, Goro ×2, two seeds each (`prompts1.py`, `chainP1.sh` in the scratch
  cache). Next: pick per outfit, refine, repair colour spots, one card per portrait with the old one beside it.

## 2026-12-07 (night): the old portrait recipe is not lost; redos go back to it; choice cards

- **Owner, on the Rei and Ayame redo cards:** the old in-use portraits are better, "more refined and the character looks
  more mature". Asked whether the model, seed or workflow for that style was lost, asked for a refined workflow that
  gives the same output, and asked that review cards say more directly which picture the reviewer prefers.
- **The recipe is not lost.** Every old portrait PNG stores its whole ComfyUI workflow in its `prompt` text chunk:
  NoobAI-XL Vpred 1.0 with Smooth_Booster 0.6, the dark "kept look" words, the character's kept library still as the
  style picture (IPAdapter, style transfer, 0.55), the seed, and the two-pass upscale to 3072. It is the
  `design_studio sheets --state <state> --look kept` path. Re-running Ayame's signature recipe unchanged gave the same
  portrait back (mean pixel difference under 2 of 255).
- **Why the redos looked less refined:** the old portraits are painted from the written description. The redos went
  through the edit model, which copied the sheet head (a rounder, younger face) and was only lightly repainted after.
- **Redo method from now on:** run the portrait's own stored recipe again with the same seed and style picture, and
  change only the words that are wrong for the character. A detail words cannot pin is repainted on its own
  (`tools/fix_area.py`). The edit-model redraw queue is stopped. Scratch scripts: `q_old.py` (re-run a stored recipe
  with word changes) and `q_new.py` (the kept-look recipe for a character who never had one), copies in
  `~/.cache/nightwire-heads-2026-12-05/`.
- **Rei and Ayame keep their old portraits.** Nothing from the ten redo cards of this afternoon was installed, and the
  ten cards are retired. The owner had pressed Keep on all ten and then said in chat that the old ones were better, so
  those Keeps cannot be read as "install the new one".
- **Rin's three portraits** installed earlier today were made the edit-model way. They stay unless the owner asks;
  the old ones are at `wardrobe/<outfit>/before/portrait-2026-12-07.png`.
- **Stored style picture that could not be traced:** Goro's and Nagi's old recipes name `portrait-ref-portrait.png`
  (another cast member's portrait, name not recorded). Their re-runs use their own old portrait as the style picture.
- **Choice cards:** a card that compares old and new now shows each as its own picture, with the kept sheet head
  small beside it, and the title asks the owner to click Keep on the one they prefer. The review page already stores
  one answer per picture, so the page did not change. Nothing is installed from a choice card until the choice is
  clear. A dedicated "prefer" button, or feeding these choices into Train's judge, is proposed, not built.
- **First choice cards (old recipe, corrected words):** Mama Sato x3 (indigo off-duty kimono, gold ear cuff instead
  of the headset, bun and hairsticks), Goro work and off-duty (older, grey stubble, no glowing eyes), Nagi x3 (pale
  skin and bun; the face came out more realistic, so I lean to the old one), Old Hara work (mask off his mouth),
  Hachi off-duty (turtleneck instead of the machine neck), Kenji work (no chin mark, sleeveless vest).
- **New cast:** Ryo and Asuka only ever had the grey sheet-style portrait. They get night portraits from the same
  kept-look recipe, styled from Yuki's and Jun's portraits, on grey-or-night choice cards. Tomo waits: his test came
  out with teal hair, and his off-duty sheet is still open.
- **Published:** 17 choice cards (`…-portrait-choose-old-or-new`, `…-portrait-choose-grey-or-night`), 242 items live.
  Nagi's three and Goro's off-duty card also carry the afternoon's edit-model redraw as a third picture, so the
  owner's click says which of the three they want. GPU freed.

## 2026-12-08: choice-card answers put in use; character detail pass (bust, hair length, eyebrows)

- **Owner's answers on the 17 choice cards (00:54-00:56 UTC):** 13 cards got one whole-card Keep (every picture the same
  answer), which I read as "agree with the lean". Put in use per the lean, old files at
  `wardrobe/<outfit>/before/portrait-2026-12-07.png`: Mama Sato x3, Goro off-duty, Old Hara work, Hachi off-duty, Kenji
  work, Ryo off-duty, Asuka off-duty. Nagi x3 stay as they were (my lean was the old one or none). Goro work: the owner
  kept the old one and rejected the new. Asuka work: Redo. Ryo signature and work: Reject.
- **Owner, in chat:** "the more detailed you are on characters the better. for example asuka i like that she is a bit
  busty but noticed that in newer generation that it does not show that", and asked that the detail be thorough or
  quantitative enough for accuracy and likeness.
- **Two causes found for Asuka.** Her design had no bust word and still listed "large breasts" as forbidden (left from
  the 2026-12-03 cleavage fix). And the night-portrait prompt dropped every body-build word for all characters,
  because it reused the face close-up filter while framing chest-up.
- **Fixes:** Asuka's negative no longer forbids it and her appearance says `medium breasts`: on a medium-versus-large
  test the medium render read medium 0.53 and matched her kept sheets (sheets read large 0.44 / medium 0.32); the large
  one read 0.69 and drew her bigger than the sheets. The other session changed `kept_portrait_prompt` (aabaada) so
  chest-up portraits keep bust, shoulder and build words from `appearance`; grey face panels are unchanged.
- **Detail pass over all 24 designs.** A checklist (age, height, build, bust, skin, hair colour and length, eye colour
  and shape, face marks) was run against each design's text, and a tagger (WD14, CPU) read the same details off every
  kept head and body sheet. Written in from the sheets, no design changed: Asuka `long hair`, Ryo `medium hair`, Kenji
  and Tadamori `short hair`, Captain Ide and Jun `thick eyebrows`. Left for the owner: Nagi has no bust word (her
  sheets read none; I would write small), Yuki's text says large where her sheets read medium.
- **What the tagger can and cannot measure:** reliable for bust grade, hair length, hair and eye colour, skin tone and
  common marks (moles, facial hair, red lips). It has no tag, or a weak one, for cornrows, grey temples, a gold tooth,
  a cybernetic ear, slit pupils; coloured light shifts colour readings (Akira's grey hair reads blue at night). So the
  reading goes on cards as a prompt to look, not as a pass mark. Scratch scripts `detail_audit.py`,
  `qa/sheet_tags.py`, `qa/detail_check.py`, `qa/detail_all.py`; not yet a repo tool.
- **New cards:** Asuka signature as a three-way choice (grey sheet style, night with medium bust, night with fuller
  bust), Asuka work, Ryo signature and work retaken (white jacket stays white, shimmering jacket back, no gold tooth
  through a closed mouth, no teal patch). The four cards they replace are retired.
- **Review page already has "Pick the better"** on cards with several pictures (two at a time, the winner is kept and
  the rest rejected), so a choice can be made with one button; no page change was needed.

## 2026-12-08 (night): the last portraits carded; the owner's revised Asuka answers; a relight method for the new cast

- **Owner's answers, 05:03 UTC:** one whole-card Keep on Asuka signature (three-way bust choice), Asuka work, Ryo
  signature and Ryo work. Put in use per my lean. **Revised at 05:39 UTC**, per picture and without a note: Asuka
  signature grey Keep, both night ones Redo; Asuka work both Redo. Asuka's two grey portraits are back in use (the
  backups made it a copy); Ryo's two night portraits stay. A whole-card Keep is a weaker signal than a per-picture
  answer: the store is read again at the next publish after an install.
- **Why the night Asukas missed her (my reading):** skin far darker than her sheets, glowing yellow eyes, a harder
  face, full cornrows, and a stance further back than the cast's close-ups. Her design said `yellow eyes` (tags,
  required, appearance) while the identity text says amber and every kept sheet has orange; now `orange eyes`.
- **Nagi:** `small breasts` written in on my recommendation (asked 2026-12-07, not answered). Yuki's large-versus-
  medium question stays open.
- **Tomo's "looks like a guy" mark was stale:** the owner kept the higher-neck face set that replaced it on
  2026-12-07 10:37 UTC and it was installed then. The old card is retired; his portraits were never blocked.
- **Open questions settled from the design text and main sheet, each said on its card:** Kaede's streak is yellow
  (design and signature sheet; the off-duty and work sheets have it white, to be recoloured if the owner keeps the
  portraits); Shinji's hair is black, swept back with grey streaks in all three outfits (his off-duty sheet has it
  loose and grey); Wataru stays tan with his hair off the forehead; Daichi's chain is gold.
- **Old-recipe redos carded (same seed and style picture, words changed):** Kaede signature and work, Wataru x3,
  Shinji x3 (signature and work as three-way choices: a neat swept-back take and a messier one). Not carded: Kaede
  off-duty (two tries drew a pink streak; the old one stays), Daichi off-duty (already matches).
- **Daichi's chain** was recoloured, not re-rendered: pixels lighter than the black shirt inside a hand-drawn chest
  polygon are tinted gold (`gold.py`); nothing else in the picture changes. Signature is a closer-framed re-run plus
  the tint; work is the old picture plus the tint.
- **The style picture leaks hair colour.** At the recipe's 0.55 strength the IPAdapter style picture decides the hair
  colour of a character who has no kept still of their own: Tomo's grey hair came out teal (Akira's portrait), pale
  blue-white (Yuki's), black (Saeko's); negatives do not stop it. At 0.38 one take held, the next two did not.
- **Relight method for characters with no old night portrait (Asuka, Tomo), `q_port4.py`:** start from a picture the
  owner already kept (Asuka's grey signature portrait; the front head of the outfit's sheet otherwise); the edit model
  relights it as a night scene and is told to change nothing else; the old recipe repaints it at 0.3 with a night
  portrait as style picture at 0.4. Identity is the kept picture's (bust, hair, skin, eyes, clothes).
  - Wording matters: "one soft warm-white light from the upper left ... lights the face and chest clearly, so the
    skin keeps its natural colour" works. "Most of the picture falls into deep shadow, no light source" gave five
    murky blue-black pictures with the skin colour gone.
  - The edit model draws the lamp as a glare in the top-left corner every time. `deglare.py` copies the mirrored
    top-right background over that corner and cools the leftover warm haze; only that corner changes.
  - The warm light tints grey things beige (Tomo's hair, hoodie, jacket). `neutral.py` desaturates only where the
    source picture is grey or near-black (source saturation under 0.10, the plain ground excluded, specks filled,
    clearly coloured pixels such as eyes never touched); skin is left as relit.
- **Cards live (255 items, 416 leans):** Asuka signature and work (`...-3`), Tomo x3 (signature three-way with the
  best painted-from-words take), plus the ten above. The two Asuka cards they replace are retired.
- **gpu-box was restarted by the Lanxang session at 01:05 local** (security updates, kernel 7.0.0-48, NVIDIA
  595.112.07) after my batch finished; ComfyUI and the review store (924 entries) came back, and renders afterwards
  ran normally.
- **Other session:** repos-b1 is trialling narrow checks against the owner's past answers on CPU; pointed it at my
  scratch tagger detail check as a candidate. No standing detail tool is built: that question is still the owner's.

## 2026-12-08 (afternoon): eleven portraits in use, Kaede's streak yellow on her sheets, five retakes carded

The owner answered the 15 cards of the night before (17:45-18:37 UTC).

- **In use now (the picture my lean named; old ones at `wardrobe/<outfit>/before/portrait-2026-12-07.png`):** Asuka
  signature and work (relit), Tomo signature and work (relit), Daichi signature and work (gold chain), Kaede signature
  and work (yellow streak), Wataru x3. Script: `install26.py`.
- **Kaede's streak is yellow on her work and off-duty head-angle and expression sheets too.** Recoloured in place,
  nothing redrawn (`streak3.py`, `kaede_streak_apply.sh`): inside a hand-set box per panel, the white-or-grey shape
  enclosed by orange hair (the biggest one, plus pieces touching it) is tinted yellow with its shading kept; glints
  elsewhere stay white. Originals at `wardrobe/<outfit>/before/white-streak-2026-12-08/`. Turnarounds and views are
  too small to show the streak and were not touched. A first try without boxes also tinted background wedges between
  hair strands and missed streaks that touch the hair edge.
- **Asuka work:** the owner kept the night picture and put a note on the grey one: "redo but use old used until now
  image as reference instead". Read as: make the night portrait from the grey work portrait that was in use, not from
  the sheet head. Retake relights that portrait (glossy high-collar jacket, turned head, bust). Carded against the
  kept night one, which stays in use meanwhile.
- **Shinji x3: every picture Redo, old and new, no note.** My reading: none looked like his kept sheets. I had settled
  his hair as "black, swept back with grey streaks" from the description; the kept sheets show messy grey-and-black
  hair and a lit face. Retakes relight the front head of each outfit's sheet (style picture: Wataru's signature
  portrait at 0.4). The design text is unchanged: its appearance tags say black hair because "dark grey hair" drew
  long white hair when painting from words (note of 2026-12-04); the relight method does not depend on those words.
- **Tomo off-duty: both Redo, no note.** The night one was nearly the work portrait again (same straight-on head) with
  yellow skin. Retake starts from the off-duty three-quarter head and keeps the skin pale.
- **`neutral.py` changes** (warm lamp tint off grey things): the source's plain ground may be light grey, not only
  white (Tomo's three-quarter panel; before, the whole background was greyed and the blue glow turned to white fog);
  and a `KEEP` face polygon, inside which only source-grey shapes that join the hair outside it and are nearly
  colourless in the relit picture are fixed. Without it Shinji's pale lit skin (source saturation 0.13-0.15) went
  white at the coat's threshold of 0.22, and a plain keep-out polygon left a seam across his fringe. Asuka's work
  retake uses no tint step at all (it left blotches in her background); only the lamp glare is removed.
- **Cards live (257):** `asuka-work-portrait-choose-night-4`, `tomo-offduty-portrait-choose-grey-or-night-2`,
  `shinji-{signature,work,offduty}-portrait-choose-old-or-new-2`. The five cards they replace are retired.
- **Other session (repos-b1):** its narrow-checks card was kept by the owner (no check reached 0.75; my tagger detail
  check 0.50/0.70), so no standing detail tool. It is running owner-approved video tests (Wan VACE, LTX-2.5) on the
  4070 between my batches; no ComfyUI update was needed.

## 2026-12-08 (evening): five more portraits in use; the owner asks for tags on pictures and clearer cards

Answers of 21:23 UTC, read from the store:

- **Asuka work, Shinji signature / work / off-duty: Keep across the card**, read as "agree with the lean". In use now: Asuka's night
  portrait made from her old grey work portrait, and Shinji's three relit sheet heads (messy grey-and-black hair, lit face).
- **Tomo off-duty: the new night picture Keep**, now in use. On the grey one the owner wrote "use old used until now as reference".
  Read the same way as the Asuka note that the owner then kept: make a night portrait from that grey picture (round young face, bob)
  and offer it beside the one in use.
- Undo for all five: `wardrobe/<outfit>/before/portrait-2026-12-07.png` (Asuka work also has `portrait-2026-12-08.png`, the night
  one that was in use for a few hours). Script: `install27.py` in the heads cache.

**The owner on the cards themselves:** "what exactly am i judging for the wan vace? also for the reviews can you put a tag or
something on top corner of images so i know what is being mentioned. also can you be more clear or provide what i am judging as
well what is next after if i choose to keep or approve". Card rule from now on: the question first, pictures named only by the
tag drawn on them, and one line each for what Keep, Fix and Reject set off; background last and short. The tag and the two new
fields are page work in `tools/review` (the other session's files; asked there).

Later the same evening: the page now letters every picture (A, B, C; compare pictures carry on) and shows a "You are judging"
box with a line per answer, from two optional files in a card's folder, `judge` and `next.json` (other session, `5270b2f`).
My card builder for choices is `choice2.py` in the heads cache: plain pictures, the sheet head as a compare picture, both files
required. First card in that shape: `tomo-offduty-portrait-a-or-b-3` (A = the night portrait in use, B = a night version of the
grey picture the owner pointed at). B came out of the relight with a lamp in the corner, brown skin, a glowing nose highlight
and slit pupils; repaired without the GPU by `facebg.py`: the source's own face colours put back at 0.9 brightness, and the
background regrown from its clean dark-blue parts. Checked at full size (face, neck, four corners).

**2026-12-09 00:50 UTC, Tomo off-duty:** the owner kept B (night version of the grey picture: round face, bob) and rejected A.
B is in use; A is at `offduty/before/portrait-2026-12-08.png`, the grey original at `portrait-2026-12-07.png`. So for this outfit
the owner prefers the old portrait's look over the sheet head's adult face, against my pick. Also that evening the other session
added `--reserve-vram 2` to ComfyUI's start-up (owner's go-ahead in its session); my Tomo relight re-run was identical pixel for
pixel and took the same 89 s for the repaint.

## 2026-12-09: portrait pass closed; sets marked checked again; play-screen icons; kept stills next

- **Detailed smoke-break loop:** the owner kept both A (AniSora) and B (Wan 2.2), no note (10:15 UTC). The other session
  finishes A as its card said (left hand, soft rain sound, shown once more before it replaces the loop in use).
- **Every portrait card is answered and acted on,** so step 3 (one portrait per outfit) is closed.
- **`checked` marks were stale on 66 of 68 outfit sets:** the marks hold a hash of turnaround, portrait, expressions and
  props, and installs since 2026-12-06 did not rewrite them. Each changed sheet came from an owner-kept card that I had
  checked at full size, so 65 sets are marked again (`remark.py`; old marks in
  `checked-before-2026-12-09.json` in the heads cache). What hangs on the mark: the icon export, `lora_data` (an
  unmarked outfit is left out of training), and `kept_sheet` (the reference sheet for the still cards).
- **Three sets stay unmarked, looked at today:** Old Hara signature (the turnaround's apron has a logo and made-up
  lettering; his monocle is a clear ring on the portrait and a dark lens on the expression sheet), Old Hara work (not
  re-checked beyond a montage; its prop sheet is only two badges), Rei evening (the turnaround's skin is much lighter
  than her tan on the portrait, the expressions and her signature turnaround). Fixes to be carded.
- **Whole-character cards held back:** fresh marks made 22 `character--` cards and 2 `sheet--` portrait cards appear,
  about 200 pictures to answer again that the owner had already kept one by one on choice cards (carry-over only sees
  the same file on the same address). Their ids are in `retired.txt`; the list is
  `held-character-cards-2026-12-09.txt` in the heads cache, and removing those lines brings them back.
- **Play-screen portraits re-exported (`bab7340`):** line icons from the portraits in use and six mood faces from the
  kept expression sheets, for the whole cast (before, only Hachi's set still matched its mark). The export now takes
  the signature outfit wherever the design file lists it (Asuka, Ryo and Tomo list work first). Old Hara keeps his
  earlier icon until his signature set passes.
- **Step 4, kept stills:** the owner's answers of 2026-12-04/07 stand (17 keep, 26 redo or fix; on Rin's `life-1` the
  still itself is Keep and only the portrait was Redo, done since). Method, as settled on 2026-12-07 for stills too:
  keep the old picture and correct the character in it, by area where the fault is local. Rin first: head-only fixes
  of `ed-91` and `ed-92` to her current hair (short black, swept fringe with pink, silver ear cuff), two strengths
  each (`rin_stills.sh`), waiting for the other session to free the graphics card.

### 2026-12-09, later: two sheet faults carded; a method for correcting kept stills (Rin's two carded)

- **Old Hara's apron print and Rei's evening skin are recolours, not redraws** (`fix9.py` in the heads cache; results in
  `fix9/`). Hara: the emblem's disc and the lettering are filled smoothly from the apron's own greens, black where the
  nearest untouched pixel is the black shadow; the glove is never a source. Rei: a per-channel gain on skin-coloured
  pixels only (hue under 32 degrees, saturation 0.12 to 0.5), set from the light skin tone of her signature turnaround.
  Carded, not installed: `old-hara-signature-turnaround-apron-print-removed`, `rei-evening-turnaround-skin-matched-to-her-tan`.
  Her eyes on that sheet are pale, not violet; said on the card, not changed.
- **Correcting a kept still (`q_still.py`):** a square crop around the head goes to the edit model at 1024, and the
  result is pasted back through a soft polygon that fades inwards only, so nothing outside the polygon moves.
  What the tries on Rin showed:
  - **Words-only area redraw (`fix_area`, 0.55 and 0.68) does not reshape hair** on a head this small: the bob stayed a
    bob, the pink landed at the nape.
  - **The edit model with the kept sheet head as a second picture copies that head's pose.** On still 91, where the
    poses are close, it gave the right hair with the face untouched (drawn a little crisper than the still). On still
    92 it straightened her reclining head and swapped her jacket for the sheet's hoodie, with a visible cut.
  - **The edit model with words only and no second picture keeps the pose and the still's own soft painting.** This is
    the default for the remaining stills; the second picture is for cases where the pose already matches.
- **Carded, one per still:** `rin-still-91-desk-hair-corrected` (second-picture take, seed +1) and
  `rin-still-92-chair-hair-corrected` (words-only, seed 5123). On Keep the corrected picture replaces the still in the
  library (`lab-archive/2026-11-06/world-page/<name>-full.jpg` and the 1400-wide `<name>.jpg`), old one backed up.
- **Left to correct after the owner has seen the method on Rin:** the other 23 marked stills: 6 with written fix
  notes (Jun 81, Mama Sato 82, Saeko 81, Daichi late-1, Kenji life-1, Shinji life-0) and 17 marked Redo (Daichi 92,
  Jun 82 and life-1, Kenji 71, 72 and 72-up-plain, Mama Sato 32 and crop-v1b, Nagi 91, Old Hara 81, 82 and life-0,
  Saeko 82, Mitsu life-3 and life-4, Wataru 91, Shinji pilot-1).

## 2026-12-09 — the six kept stills with written fix notes are carded; what the correction method can and cannot do

All six stills the owner marked Fix with a note on 4 December are corrected and on the review page, one card each, lean Keep
on all six, none answered yet: Kenji life-1, Shinji life-0, Saeko 81, Mama Sato 82, Jun 81, Daichi late-1. With Rin's two
and the two sheet recolours that makes ten cards waiting. The 17 stills marked Redo without a note come next.

What was learnt about correcting a kept still (scripts in `~/.cache/nightwire-heads-2026-12-05/`: `q_still.py`,
`repaste.py`, `shinji_still.py`, `jun_hand.py`, `daichi_hand.py`, `cards30.py`):

- **The edit model redraws everything it can see.** A crop that shows the face gets a new face (Shinji lost his stubble, Jun
  his beard and his skin colour, Saeko her eyes). So the face is never taken from the edit: either the pasted shape leaves it
  out, or the still's own face is blended back afterwards (Saeko).
- **A crop under about 200 px is too small.** The model no longer recognises the scene and draws a new one (Jun's neck became
  a different chin and beard; Daichi's crossed arms became two metal hands). Crops of 340 px and up kept the layout.
- **Paste with a gradient blend** (`repaste.py ... poisson`, OpenCV seamlessClone). The edit comes back slightly lighter or
  darker than the still, and a plain paste shows that as a step wherever the shape's edge crosses flat skin or background.
  The gradient blend takes the still's own tone at the edge. Its edge must not cross fine detail that the edit moved (Mama
  Sato's gold marks smeared until the edge was moved above them).
- **Small removals are better done by hand on the pixels** than by the model: a scar, a tattoo, a glowing line, an armband.
  The marked pixels take a smooth average of the plain skin, cloth or hair next to them and nothing else changes (Shinji
  whole, Jun's neck and temple, the last strip of Daichi's shirt).
- Seen and written on the cards rather than fixed: Mama Sato's robe now closes at the throat but opens in a keyhole below the
  collar, so more of her bust shows than before; Daichi's stubble starts abruptly below the ear; Jun's ear is drawn crisper
  than the rest; Shinji's cigarette is a plain flat stroke. Not done, as the notes called them optional: Kenji's fang and
  Saeko's wrist light.

On Keep of any of these cards: replace both library files of that still (`<name>-full.jpg` and `<name>.jpg` in
`design-data/lab-archive/2026-11-06/world-page/`) with the corrected picture, keep the old ones beside them, and set the
card's layout to `"swap":"done"`.

## 2026-12-09 (later) — the 17 kept stills marked Redo are corrected to the sheets and carded

The owner marked 17 kept stills Redo on 4 December with no notes. Each was compared with the character's kept sheet and
in-use portrait and corrected in place rather than remade, so the old stills' look stays. 16 cards are live (329 items),
my lean Keep on each; Kenji 72 and its double-size copy (72-up-plain) share one card. Nothing in use changes until the
owner answers. Corrected pictures: `~/.cache/nightwire-heads-2026-12-05/final/`; scripts beside them (`compose.py`,
`repaste.py`, `redo_hand.py`, `daichi92_clean.py`, `kenji71_tone.py`, `cards31.py`).

What was changed, per still:

- Jun 82: slicked-back ponytail, gold stud. Jun life-1: whole head redrawn (ponytail, goatee, no sideburns, tattoo or headset).
- Wataru 91: hair swept back, strap beard to stubble. Shinji pilot-1: messy black hair with grey streaks, yellow eyes, no scar.
- Saeko 82: straight black hair. Mitsu life-3: blunt bangs, spiral eyes. Mitsu life-4: straight hair, bangs, spiral eyes.
- Kenji 71: black spiky hair, blue eyes, clean face, plain arm. Kenji 72 (+ double-size copy): clean face, blue eyes.
- Mama Sato 32: silver hair, robe closed with a gold collar, two leg tattoos gone. Mama Sato crop-v1b: silver hair, arm tattoos gone.
- Nagi 91: whole head redrawn (pale skin, short black hair, dark red lips).
- Old Hara 81: one monocle, white eyebrows. Old Hara 82: bald, clear monocle, glowing emblem gone. Old Hara life-0: one
  monocle, white eyebrows, human forearm.
- Daichi 92: one blue-steel arm, second raised arm removed, glowing marks and jacket pattern gone, stubble.

Left alone and said so on the cards: outfits that differ from the signature sheet (Saeko 82, both Mitsu stills, Nagi's
coat, Old Hara 81's jacket), Old Hara's raised masks (his portrait has one pulled down), Daichi's skin tone, Mama Sato
crop-v1b's V neckline. Weakest: Old Hara 81 (small figure, still far from his sheet).

Method, added to this morning's notes:

- **Head-level changes work with words alone** when the crop is a square about twice the head's width (the head detector
  from `imgutils` gives the box) and the prompt names only what changes plus "keep his face". Hair, eyes, beard, glasses
  and tattoos changed in one or two takes for most of the 17; the face under them mostly stays the still's own drawing.
- **Blend only what the edit changed** (`repaste.auto_blend`): the changed area is found by comparing the edit with the
  picture it was made from, then pasted with the gradient blend. No polygon to draw by hand, and the blend re-tones the
  patch to the scene. A keep-out polygon is still needed when a crop shows a face that must not change.
  `cv2.seamlessClone` overwrites the mask it is given; pass a copy.
- **Mention only what is in the picture.** "Keep his raised fist" made the model draw a fist that was not there.
- **A lone body part in a crop gets turned into a person**: a thigh became a face, a shoulder emblem became an old man's
  head. A wider crop that shows whose body it is fixed both.
- **Say how the head is lit** when the whole head is redrawn in a dark scene (Nagi came back bright white until the prompt
  said she stays in dim teal shadow). Where the face still came back off-colour (Kenji 71, cream in a teal scene), shifting
  every warm pixel of the head toward the scene's tone by hand fixed it without a patchy edge.
- **Check the in-use portrait, not only the design words**: Shinji's words say black hair, his kept portraits have grey
  streaks; the first take had to be redone.
- Edits can be stacked: each later edit is made from the running result and blended against it (`compose.py` keeps the
  ordered steps per still).

Wataru's and Shinji's turnarounds were also marked Redo on their still cards (4 December, no note); both sheets were
remade after that mark (files of 4 and 5 December), so nothing is owed there. Ten earlier cards (Rin x2, the six noted stills, Old Hara's apron, Rei's evening skin) are still unanswered.

## 2026-12-09 (evening) — the owner answered all 27 waiting cards; 19 stills and 2 sheets installed

Answers of 18:44–19:28 UTC, read from the store:

- **Keep, 21 of mine:** stills Daichi late-1, Jun 81, Jun 82, Kenji life-1, Mama Sato 32 / 82 / crop-v1b, Mitsu life-3 and
  life-4, Nagi 91, Old Hara 81 / 82 / life-0, Rin 92, Saeko 81 and 82, Shinji life-0 and pilot-1, Wataru 91; sheets Old
  Hara signature turnaround (apron print removed) and Rei evening turnaround (skin matched to her tan).
- **Fix, Daichi 92.** On the still and the arm close-up: "yes this is correct, but if this is final image then please do
  another layer of adding lighting and blending into the image. it still looks like a copy/paste over another image at
  the moment. the art style looks slightly different". The head close-up is Keep.
- **Redo, no note:** Jun life-1, Kenji 71, Kenji 72 (and so its double-size copy), Rin 91. My reading: these are the
  stills where the edit model drew a whole new face, which is where its cleaner drawing shows most. (Nagi 91 and Shinji
  pilot-1 also have new heads and were kept, so it is not the whole story.)
- **The other session's finished smoke-break loop: Keep.** Its Loops page and card are published.

Installed (`install31.py` in the heads cache; it reads the store itself and refuses anything that is not a clean Keep or
that differs from the picture on the card):

- **19 stills:** both library files of each (`-full.jpg` and the smaller `.jpg`) replaced, old ones beside them as
  `<name>.jpg.bak-20261209`; card layouts set to `"swap": "done"`.
- **2 turnarounds:** copied over `wardrobe/<state>/turnaround.png`, old ones in `before/turnaround-2026-12-09.png`;
  looked at again at full size; `checked` marks written for Old Hara signature and Rei evening (neither had one).
  Old Hara's play-screen icon and six mood faces are now exported from his signature outfit. Old Hara work stays unmarked.
- **Repeat cards retired:** replacing a still changes its `still-check` card id, so 18 already-answered still checks came
  back unanswered, plus one whole-character card for Rei. All 19 ids are in `retired.txt` (lists:
  `retired-still-checks-2026-12-09.txt` and `held-character-cards-2026-12-09.txt` in the heads cache). Live: 313 items.

Owner feedback passed on by the other session (said to it after reviewing today's cards): "the art is becoming too clean
and losing its uniqueness, or that 'sense of character'"; everything is better but nothing feels finished. It matches the
Daichi 92 note above. Split agreed between the sessions: repos-b1 measures what "clean" is (texture, grain, line energy of
early loved pictures against today's corrected stills) and tests finishing layers on Daichi 92 and Jun life-1 (a
low-strength NoobAI pass over the whole picture after the Qwen edit, matched grain added back, no quality tags with a
lower CFG), and cards the results. I hold Daichi 92 and the four Redo stills until that test shows what works, then run
the winner on those five and card them.

## 2026-12-09 (night) — training sets brought up to date; retrain restarted with a pilot

- **Every outfit set but Old Hara work is checked now,** so the retrain pause ("until each character's sheets agree")
  is lifted. All 24 sets were rebuilt from the sheets and stills in use (`lora_data.py`): 35 to 60 pictures each.
- **24 left-out pictures had changed since they were excluded** (19 corrected stills, 5 redone sheets). Each was looked
  at beside the character's portrait:
  - **Back in (15):** stills Jun 82, Mama Sato 32 and crop-v1b, Mitsu life-3, Old Hara 81 and 82, Rin 92, Saeko 81 and
    82, Shinji life-0 and pilot-1, Daichi late-1; sheets Mama Sato off-duty portrait (indigo kimono now), Goro off-duty
    portrait (grey stubble and an older face now), Shinji off-duty side view (the patch is gone).
  - **Still out, reason rewritten (6):** Jun 81 (short swept-up hair, not the ponytail), Kenji life-1 (open vest on a
    bare chest, small figure), Kenji work portrait (glowing lines on both arms), Mama Sato 82 (open robe, stockings,
    loose hair), Mitsu life-4 (stage suit open to the waist), Old Hara life-0 (mask over the face).
  - **Still out, reason unchanged (3):** Daichi's signature and work portraits (the steel arm is on his left in both,
    also after the 8 December redo), Hachi's two signature head angles with pink headphones.
  - The five stills waiting for a redo (Daichi 92, Jun life-1, Kenji 71, 72 and its large copy, Rin 91) are skipped by
    the owner's own mark.
- **Mama Sato is held back from the retrain:** 4 body pictures of 51. Her three turnarounds are from 2 December
  (lettering and mechanical legs; a lace hem; a swirl print) and all show a younger woman with a dark fringe, as do her
  body views. They need remaking to the kept portraits and stills; parked since 4 December on the kimono question.
- **Pilot before the blocks (Saeko, 56 pictures):** trained twice under test names, the LoRA in use untouched: as now
  (`-r10`), and with close-ups at half weight (`-r5`, `FACE_REPEATS=5`; the plan of 2026-12-05 that never ran: the box
  still had the older `lora_train.sh`). Compared on the same prompt and seed (`pilot_ab.py` in the heads cache): three
  body views at 0.8, one night-alley scene at 0.8 and at 0.55, one scene with no LoRA.
- **Why the scene shots:** about three quarters of every set is flat sheets on grey, and stills use the LoRA at 0.8.
  That may be part of what the owner calls too clean; the scene pictures show how far each LoRA pulls a night scene
  toward the sheet look. The other session tried to measure "clean" (texture, grain, contrast, saturation on 28
  before/after pairs) and found no number that tracks it, so this is judged by eye.
- **Other session's finishing-pass test is carded** (`test--finish-pass-daichi-92--89da582492`,
  `test--finish-pass-jun-life-1--56d34cc9a2`): one NoobAI pass over only the corrected areas. Masks for the five held
  stills are ready (`unify/` in the heads cache); the pass runs on them when the owner picks A or B.
- **Pilot result (Saeko; pictures in `lora-pilot9/` in the heads cache):**
  - Likeness: the LoRA in use, `-r10` and `-r5` draw the same face (blunt fringe, half-closed brown eyes) and all
    three outfits with the red wrist light. The two retrains turn the body to the three-quarter view asked for; the
    LoRA in use faced front.
  - Scene: with no LoRA the night alley is dark and softly lit. The LoRA in use and `-r10` at 0.8 make her large,
    front-lit and flat white in the face, like a sheet figure placed in an alley. `-r5` keeps more of the alley's own
    dark and puts her face in shadow; at 0.55 it is close to the no-LoRA mood with her details kept.
  - **Decision: close-ups at half weight (`FACE_REPEATS=5`) for the whole retrain.** Same likeness, less pull toward
    the sheet look. Undo: `loras/old-2026-12-09/` holds every LoRA that is replaced; `pilot-2026-12-09/` holds both
    pilot files.
  - **Still true for every version:** at 0.8 the face comes out flat and unshaded next to her kept portrait. So the
    LoRA strength in the still recipe is part of the "too clean" look, not only the edit model. Not changed here;
    proposed to the owner as a test on one real still (0.8 against about 0.55).
- **Retrain queue started 21:02 UTC** (`block9.sh` on the box, log `~/lora-train/queue9.log`): Asuka, Ryo, Tomo (no LoRA
  before), Old Hara, Shinji, Wataru, Mitsu, Nagi, Kaede, Mei Lan, Tadamori, Rei, Ayame, Goro, Captain Ide, Yuki, Rin,
  Hachi, Daichi, Jun, Kenji, Akira: 22 characters, about 17 minutes each, so about 6 hours. Saeko's `-r5` is in use
  as `nw_saeko-kirigaya`. Before each character the queue waits while `~/lora-train/HOLD` exists or ComfyUI has jobs,
  so renders can be slotted in between characters without stopping it.
- **Mama Sato's three turnarounds remade and carded** (in two pauses of the retrain queue, about 35 minutes of GPU):
  `test--mama-sato-signature-turnaround-remade-to-kept-look--d9e4827f65`, `…-work-…--c8663d9175`,
  `…-offduty-…--18f19977c2`; lean keep on all three; nothing installed. Method: the front body view in use with only
  the head corrected by the edit model, then side and back with the kept `_turnaround_edited_views`
  (`mama_a/b/c.sh`, `q_turn.py`, `cards32.py`; results in `turn/mama-sato/` in the heads cache).
  - **Head, three takes:** words asking for an "older, mature woman" gave a wrinkled woman of seventy looking away;
    her kept front head as a guide picture got its clothes and framing copied onto two of three views (the known
    risk); words only with "in her forties, smooth skin, no wrinkles, do not turn her head" was right on all three.
  - **Off-duty clothes:** one whole-picture edit made the swirl-print kimono plain indigo with a dark red sash (her
    design and kept portrait); a second one cut the hem that pooled on the floor to a straight ankle hem.
  - **Signature:** a heart-shaped chest shadow that read as a mark is painted out by hand on the turnaround
    (`turnaround-c1.png`); the same spot is on the corrected front body view and gets the same fix on Keep.
  - **On Keep:** turnaround and front body view replaced (old ones to `before/`), full-size check, `checked` mark,
    her set rebuilt and her LoRA trained. Known differences from her portraits: one plain gold hair stick instead of
    the flower pin or three pins, the ear piece only a stud at this size, a smoother face.

## 2026-12-10 — retrain finished: 23 of 24 LoRAs new, checked against the replaced ones

- **Queue:** started 21:02 UTC on 9 December, finished 03:47 UTC; 22 characters trained, none failed (two pauses of
  about 20 minutes for Mama Sato's renders). With Saeko from the pilot, 23 characters have a new LoRA trained with
  close-ups at half weight. Mama Sato's is still the old one until her three turnaround cards are answered.
  **Undo:** every replaced file is in `loras/old-2026-12-09/` on the box; copy one back over `loras/nw_<who>.safetensors`.
- **Check** (`lora_check.py`, copies in the heads cache; pictures in `tools/photo_first/out/lora-check9/`): each
  character's signature body view from words only, replaced LoRA against new LoRA at 0.8, same seed, beside the sheet
  in use; a second seed for four characters. Every sheet looked at by me.
  - **No one lost likeness.** Better with the new LoRA: Shinji's long messy hair, Wataru's purple ear pieces,
    Daichi's chrome arm on the correct side, Jun drawn full figure (the replaced LoRA gave a close-up).
  - **Hachi:** a green blotch on the fringe in one take; gone with a second seed.
  - **Yuki:** the new LoRA drew her white coat closed over the chest in two seeds (the replaced one left it open
    over the black bodysuit, as on her sheet). Her training pictures are right. Adding `open coat` to the words
    brings the open coat and black bodysuit back in two seeds, so `open coat` is now in her signature tags
    (`narrator/worlds/designs/yuki-shirasagi.toml`); no card.
  - **Same with both LoRAs, so not from the retrain:** Old Hara drawn with a green face mask and no monocle; Goro's
    work suit dark green instead of black and his mechanical arm changing side between seeds; Mitsu with a long
    cape her sheet does not have; Hachi without the large bust of her sheet; Rin's hoodie short-sleeved; Daichi's
    bomber with a fur collar. These are word-only body views; stills that start from a posed photo are less exposed.
- No new answers in the review store since 19:28 UTC on 9 December.
- **The finishing pass cannot relight a flat face** (test by the other session on the pilot's Saeko alley scene at
  LoRA 0.8; I looked at its comparison sheet): one pass over head and shoulders at denoise 0.40 and 0.55, with
  shadow and cyan light asked for in the words, keeps the same flat white face at both strengths, and at 0.55 adds
  a white nose, a cheek mark and a yellow hair clip. The render at LoRA 0.55 already has soft shadow under the
  fringe. So the proposed real-still test is two columns, LoRA 0.8 against 0.55; the "0.8 plus finishing pass"
  column is dropped. Still not built: it waits for the owner's yes.

## 2026-12-11 — the owner kept the finishing pass; the five held stills finished and carded

- **Owner's answers, 18:05 UTC** (store read by me): Keep on both finishing-pass cards
  (`test--finish-pass-daichi-92--89da582492`, `test--finish-pass-jun-life-1--56d34cc9a2`), whole card and both
  pictures. Read as agreeing with the lean on the cards: **pass A** (plain words, denoise 0.5) is the last step after
  every correction. Still unanswered: the three Mama Sato turnaround cards and the two everyday concept clips.
- **Five new cards, lean keep, nothing installed** (`cards33.py`; finished pictures in `unify/final/` in the heads
  cache; my copy of `unify.py` there takes `SEED=`):
  - `test--daichi-still-92-finished-with-kept-pass--965c8c370e`: the kept picture A, unchanged.
  - `test--jun-still-life-1-finished-with-kept-pass--49c893839c`: the kept picture A; ear stud recoloured from cyan
    to gold by hand.
  - `test--kenji-still-71-finished-with-kept-pass--36a1eda1e4`: pass over head, collar and shoulder; one stray mark
    beside the nose painted out by hand.
  - `test--kenji-still-72-finished-with-kept-pass--243d0477d3`: pass run on the head of the double-size copy and
    brought down; both sizes are in the card's Keep.
  - `test--rin-still-91-finished-with-kept-pass--2964379a65`: pass over the hair only.
- **What the pass needs, learned on these three:**
  - **A face under about 250 px is redrawn as someone else** at denoise 0.4 and 0.5 (Kenji 72: frown, pale temple
    patch, two tries). Run the pass on a double-size crop of the head (about 1024 px) and bring it down; then the
    face holds.
  - **Anything inside the mask is re-rolled from the words,** however it is named there: Rin's eyes came back round
    and her two hoops became one large ring in three takes. Leave eyes and jewellery out of the mask (blank them
    plus about 30 px) when they were right before the pass.
  - The mask is grown by 12 px and feathered by 18 px inside the script, so a neighbouring feature closer than that
    is touched.
- **On Keep:** replace `-full.jpg` and `.jpg` in the library with a `.bak` beside them (`install31.py` pattern),
  for Kenji 72 also `ed-kenji-moro-72-up-plain`; then check `lora_exclude.json` for these five stills and retire
  the repeat still-check cards.

## 2026-12-13 — four of the five finished stills installed on the owner's Keep

- **Store, 19:11–19:12 UTC:** Keep on the whole card and on every picture, no notes, for Daichi 92, Jun life-1,
  Kenji 71 and Kenji 72 (`test--<who>-still-<n>-finished-with-kept-pass--*`). Rin 91 and Mama Sato's three
  turnaround cards are still unanswered; nothing of theirs changed. (The owner also kept repos-b1's two concept
  clips, Ayame and Yuki in the city.)
- **Installed** from `~/.cache/nightwire-heads-2026-12-05/unify/final/` with `install34.py go` (reads the store,
  refuses anything that is not a clean Keep or differs from the picture on the card): `ed-daichi-tanabe-92`,
  `life-jun-arakawa-1`, `ed-kenji-moro-71`, `ed-kenji-moro-72` and its double-size copy
  `ed-kenji-moro-72-up-plain`, each as `-full.jpg` and `.jpg`. **Undo:** every replaced file has a
  `.bak-20261213` beside it in `design-data/lab-archive/2026-11-06/world-page/`; copy it back.
- **Training sets (`lora_exclude.json`):** Jun life-1 is no longer left out: slicked-back hair, low ponytail,
  goatee, gold necklace and notebook all match his design now. Kenji 71 and 72 stay out for a new reason: the face
  marks and yellow eyes are gone, but 71 has one long armoured sleeve and a hood and 72 has long sleeves on both
  arms on a small figure, and stills are captioned with his "sleeveless" appearance words. Daichi 92 was never
  left out. No retrain for this: one more still does not justify it; they go in at the next retrain of Jun and
  Daichi.
- **Review page:** the five replaced library stills came back as new still-check cards; retired as repeats (the
  owner judged these exact pictures on the finished-still cards). 320 cards live.

## 2026-12-14 — Mama Sato: signature sheet kept and installed, work and off-duty to redo; Rin 91 wants the old hair

- **Store, 17:07–17:09 UTC.** Mama Sato signature turnaround: Keep (card and both pictures). Work and off-duty
  turnarounds: Redo, no note. Rin 91: no card verdict; Fix on the finished still with the note "Want old in use
  hair", Reject on the library still as it is.
- **Signature installed** (store-verified, picture matched against the card): `turnaround.png` (the take with the
  heart-shaped chest shading painted out), `angles/side.png` and `back.png`, the corrected front as
  `views/three-quarter-front.png` (same shading painted out there), `views.png` rebuilt, `checked` rewritten for the
  new files. **Undo:** `design-data/mama-sato/wardrobe/signature/before/2026-12-14/` holds the four replaced files.
- **My reading of the two Redos:** the three remade sheets did not show one woman. Each front had only its head
  corrected on its own old body, so the signature kept a smooth smiling face on a tall slender figure, the work
  sheet got a stern older face on a boxy figure and the off-duty one a third face on a shapeless one. Redo plan:
  both fronts become clothes-only edits of the kept signature front (same face, hair, height and build), with the
  design's own outfit words (off-duty: narrow grey obi, black tabi, geta; the first try had a red sash and white
  socks), then side and back the kept way (`q_turn.py`). Carded again, nothing installed before a Keep.
- **My reading of Rin's note:** her old bob stays (shape and length as in the library still, which is also the
  hair of her in-use portrait), and only her marks go in: pink at the ends of the front lock, silver ear ring and
  cuff. The Reject on the library still says it should not stay exactly as it is either. The card will say that
  Reject keeps the plain black bob.
- **Training set (`lora_exclude.json`):** signature turnaround is in. Her work front and back body views and her
  off-duty front body view are now out: they still show the younger woman with dark grey hair, a fringe and a crown
  of pins. Set rebuilt: 51 pictures, sent to the box. Her LoRA is trained from it once the graphics card is free
  (the old one goes to `loras/old-2026-12-09/`); work and off-duty body pictures join at a later retrain if kept.
- **Review page:** the new turnaround re-opened her still-check cards. The two that were still unanswered (81 and
  serve-start-0) stay under their new ids; 32, 82 and crop-v1b are repeats of stills the owner already kept and are
  retired; her whole-character card is held with the others. 320 cards live.
- **Graphics card:** the "Nightwire studio" session is rendering new scenes for the owner and hands the card over
  after its drafts; all of the above renders wait for its message.

## 2026-12-16 — Mama Sato and Rin 91 redone, 20 new scenes and 11 city and place cards; in use now: three stills and her new LoRA

- **Installed on the owner's Keep:** the new Akira, Asuka and Tomo stills (`new-scene-*` cards). Their repeat
  still-check cards are retired.
- **Mama Sato, work and off-duty (carded, not installed):** only the clothes changed on the kept signature front, then side and
  back from it (`q_turn.py`). The styling pass scrawled the small faces, so the cleaner heads of the unstyled views
  went back on. Keep replaces the sheet and her front body view.
- **Mama Sato's LoRA is retrained** (corrected set, `FACE_REPEATS=5`) and in use: same seed, old against new, only the
  new one gives the silver swept-back hair. **Undo:** copy `loras/old-2026-12-09/nw_mama-sato.safetensors` back.
- **Rin 91 (carded):** the library still with pink ends and a silver ring and cuff on her old bob. Finishing pass
  on the hair only; it blurred the earring, so the clean one was put back.
- **Scenes (`v13_library.py`):** 14 drafts finished, four redrawn from new seeds, Goro's old take repaired and Ryo redrawn closer: 20 cards, one per shot.
  **Saeko's laundry failed in all four new takes** (dark, empty rooms with no machines) and has no card.
  The scene entries record which outfit words had to go because they fought the shot (a coat in a laundry, work shoes
  that turned up in Wataru's hand).
- **Repairs worth knowing again:** take a wide outline and paste from the raw edit when a hand or tool gets clipped;
  when a bright window behind a figure changes, take figure and window from the same edit, because an outline
  around hair leaves a hard edge. Single-colour faults (Shinji's second yellow eye, Wataru's black cable, Ryo's pink
  trim) are quicker and safer recoloured by hand than redrawn.
- **City life (`world_life.py city`):** six carded. From above, the crossing was a jumble with taxis at the wrong
  scale; street level works. The block still has no balconies, laundry or people after four takes; the card says so.
- **Places (`world_life.py refs`):** second view, mood strip and props for danchi-block, ring-line, rins-room,
  ogane-precinct and old-family-house. Two findings for the recipe: "no humans" did not hold in three of five second
  views (erased by edit, or drawn from another seed), and four props in one picture fuse or repeat, so each prop is
  its own render and the sheet is joined from them. Five objects this model does not know
  (ticket gate, line map, station clock, letterboxes, laundry pole) came from the edit model instead. The place recipe in `narrator/design_sheets.py` still draws props the old way;
  change it only if the owner keeps these sheets.
- **Hachi's window** was bright enough to read as day; it is night now (window, board and city from one edit).
- **Where it is:** 34 cards live in the AI Lab, 358 in all. Full-size scenes: `scene-full.png` in each card's folder under
  `design-data/review/experiments/`; places and city: `tools/photo_first/out/world/`. Kept stills are installed the
  `install34.py` way; kept place sheets are copied to `design-data/<place>/` as `alternate.png`, `moodkeys.png`, `props.png`.

## 2026-12-17 — 31 of 34 kept and installed; Goro's hand, Kaede's bike and Old Hara's size corrected

- **Owner's verdict on the batch:** 31 Keep, 3 Fix, no Redo or Reject. "The style is coming out very good and i like the
  stills alot ... current standing is excellent", with more training still wanted. **The v13 recipe (library recipe, LoRA
  0.55) is the baseline:** a new method or retrained LoRA has to beat it on the same seed.
- **Installed (`install36.py`, store-verified, each picture matched against its card):** 17 scenes as
  `new-<who>-<n>` and six city pictures as `city-<name>` in the library; Rin 91 replaced; Mama Sato's work and off-duty
  turnaround, side, back and front body view; `alternate`, `moodkeys` and `props` for five places. 18 repeat still-check
  cards retired. **Undo:** Rin 91 has `.bak-20261217` beside it; Mama Sato's four replaced files per outfit are in
  `before/2026-12-17/`; everything else is a new file.
- **Training set:** her two new turnarounds and fronts are no longer excluded (`lora_exclude.json`); they join at her next
  retrain. Her back body views and the signature back still show the old look and stay out.
- **The three fixes (carded, not installed):** all were body or scale mistakes I had missed.
  - Goro: near hand was a right hand on a left arm. The edit model drew a right hand every time it was asked for a left
    one (7 of 7). What worked: erase the hand, paint a rough left hand (back of the hand, knuckles, thumb on top) and ask
    the model to redraw that shape.
  - Kaede: empty the plate with the edit model (it completed the bike), cut her out with the isnetis matte, scale to the
    bike (crouching head level with the handlebars, 0.79) and put her back.
  - Old Hara: "make him smaller" lost his bald head and monocle; a second edit on that result brought them back.
- **New check before carding:** which side is the thumb on, and one measurement against a prop of known size.
- **Mama Sato's colour guides** were still built from the old sheets (the younger woman). New ones are carded.

### Later on 2026-12-17 — a correct patch still has to belong to the picture; Mama Sato retrained

- **Verdicts:** Kaede's bike Keep (installed as `new-kaede-mori-1`), Mama Sato's three colour guides Keep (installed, old
  ones in `before/2026-12-17-colorguide/`), Old Hara Redo, Goro not answered on the card but in words: "it is correct but if
  that is the finished final image then no it is not good ... the hand does not look like it's part of the image".
- **Why it looked stuck on:** pale yellow, fully lit and flat, on a figure that is dark with a lit edge. **Rule before
  carding a repair:** same skin and shadow colour as that person's face, same light as the cloth beside it.
- **What worked on Goro:** relight the hand as a rough guide (shadow brown, lamp light only along the top), then one masked
  scene-model pass at 0.45 over hand, cuff and forearm together in a 2x crop. 0.6 broke the fingers up. Three fresh scenes
  were dropped: the metal arm was on his left side each time.
- **Old Hara, new scene (`life-hara-step`):** a high camera and one seat, door and bottle to measure him against. Two
  repairs: monocle added, scrambled neon letters replaced by a plain cross.
- **Mama Sato's LoRA retrained** (59 pictures, 8 new from her kept sheets, `FACE_REPEATS=5`, 1200 steps, 16 minutes) and in
  use: same prompt and seed, old against new, six pairs. The new one keeps one face, shows the ear piece, neck implant and
  eyeliner more often, and has no fox ears (the old one drew them once). **Undo:** `loras/old-2026-12-17/nw_mama-sato.safetensors`.
- **Her back body views** redrawn from the kept fronts; naming the bun and the gold bow in the edit prompt fixed both. Carded.
- **Lost hour:** a job waited with `pgrep -f` for a name its own command line contained. Wait on a process number instead.

### Evening 2026-12-17 — the cast agrees with itself; kept scenes counted double in training

- **Audit of all 24 characters** (portrait, head angles, turnaround and body views per outfit, side by side): a LoRA learns
  every picture in its set, so a set that shows two people makes the character drift. Shinji, Ryo and Rei had two looks;
  Asuka's work outfit had a lighter face than her other outfits and a "back" view that faced front.
- **Owner's choice (yes-or-no cards, Keep on all three):** Shinji has short messy dark grey hair, stubble and one mechanical
  right eye; Ryo has the golden messy mullet, the grin and the gold tooth; Rei has long soft curls, warm dark skin and gold
  drop earrings. The odd pictures get redrawn to match, carded, and only then does each one retrain.
- **Card lesson:** the first cards asked "A or B" and the owner pressed Keep on both pictures. One yes-or-no question,
  one deciding picture, their own kept scenes as proof, numbered reasons and the case against made the choice clear.
- **Nagi retrained, two ways, same 57 pictures:** a) the usual recipe, b) with `SCENE_REPEATS` so the kept scene stills
  count double (they are about 14% of the weight otherwise). Same prompt and seeds on three shots (one, a cafe, unseen by
  every model), old against a and b at 0.55 and b at 0.75. Both new ones keep her face; a darkened her skin in two warm-lit
  shots; b is closest to her sheets (sharp fringe, eyeliner, red lips) and gave no flat sheet face even at 0.75. **b is in
  use.** Undo: `loras/old-2026-12-17/nw_nagi-sumida.safetensors`. Next retrains use `SCENE_REPEATS` too.
- **Hand check (`python -m tools.hand_check PICTURE --out SHEET.jpg`):** every hand found by an anime hand detector, shown
  large beside the face, before a card is made. It cannot tell left from right; that stays a look by eye.
- **Edit prompts for faces:** "dark brown skin" in words overshot (near black, glowing eyes). Giving the kept sheet's face as
  the second picture and asking for "exactly the skin colour of picture 2" is the method now. Shinji's "heavy build" in words
  gave a bodybuilder and two glowing eyes: say which eye, and keep the body from picture 1.
- **Research (no new base model):** nothing open clearly beats NoobAI-XL v-pred for this style. The gains are in the
  training pictures (agreement, balance, fewer near-identical close-ups), checks (hands, sides), and later: two characters
  per scene with one LoRA per masked area, sign lettering drawn with real text and blended in, a second repair model.

### Night of 2026-12-17/18 — three sets redrawn and kept; Shinji and Asuka retrained

- **Kept and installed** (old files in `wardrobe/<outfit>/before/2026-12-18-*`): Shinji's and Rei's body sheets (turnaround,
  front and back views, colour guide) and Asuka's whole work set (turnaround, views, head angles, expressions, colour guide).
  What it took: Shinji's first try had a bodybuilder's chest and both eyes glowing (name the eye, keep the body from picture 1),
  then a big lens over the eye (one more masked pass on the head); Rei lost her coat and tights until the edit named every
  garment from her wardrobe text; Asuka's skin went near black from words, and a second picture made the model copy that
  picture outright (clothes and a neutral face in every panel). What worked for her: words "caramel brown" on each panel alone,
  expressions rebuilt from the new front head with the studio's own `_expressions_from_face`.
- **Retrained with `SCENE_REPEATS=20`** (same 1200 steps). Same prompt and seed, old against new, at 0.55 and 0.75:
  at 0.55 the pairs are near twins; at 0.75 **Shinji's new model gives one yellow mechanical eye and one grey eye** (the old
  one glows both) and **Asuka's** keeps tidy silver-lined cornrows and her outfit. Both in use, old ones in
  `loras/old-2026-12-18/`. **Rei's new model drew straighter hair** than the old one, so the old one stays: her head angles
  and expressions (two thirds of her training weight) still show straight hair on top; they need curls before a retrain.
- **Ryo:** the owner asked whether the gold tooth belongs to him. It does (identity, required marks, canon), as a FRONT tooth;
  the first portraits put it on a canine. The edit model kept the canine gold, then gave two gold teeth, long white
  fangs, or no gold at all. What worked: a rough guide painted in code (gold canine to white, one front tooth gold), one edit
  pass over the mouth, then plain pixel work: copy one gold tooth from a take whose teeth line up exactly with an all-white
  take; cut a tooth at the tooth line with the mouth colour beside it, then `fix_area` over the spot (0.3 for a small cut,
  0.68 with "fang" in the negative for a whole mouth corner). Lesson: for teeth, the edit model fights you; pixel copy
  between aligned takes plus a masked redraw is faster and exact.
- **Comparing at one weight is not enough:** at 0.55 the prompt carries the look and the two models look alike; 0.75 shows
  what the model itself learned. Compare at both.
- **Rei's head sheets redrawn with curls** (all three outfits). The first redraw turned her earrings into gold hoops; her
  design says gold drop earrings, so a second edit changed only the earrings before the angles and expressions were rebuilt.
  Carded; her retrain waits for the Keep.
- **Owner, 2026-12-18: Ryo has no gold tooth after all ("too much").** Removed from his design: tags, required marks, identity,
  appearance and the canon line about the auditor's watch; "gold tooth, gold teeth, grillz" added to his negative, and the
  two scene prompts that named it were cleaned. His grin portraits and his one kept scene were given plain white teeth (the
  best method: copy the neighbouring white tooth over the gold one, then a light `fix_area`; recolouring the gold flat
  looked grey). Carded as `ryo-plain-white-teeth`.
- **Rei retrained on the curly head sheets: a tie with the old model**, so the old one stays. Both drew a smooth top because
  her design said "wavy hair, swept bangs" and never curls; the design now says soft curls from the crown (matching the kept
  sheets), which made the hair wavier with either model.
- **Cast-wide sheet check (2026-12-18), turnaround against body views for all 24 characters.** Most agree. Carded fixes,
  each checked against the design text to decide which drawing was right: Asuka work, Hachi work, Rin off-duty and Old
  Hara off-duty turnarounds (wrong trousers/jacket/cardigan), Jun signature (the side figure was another man); all rebuilt
  from the kept body view with `_turnaround_edited_views`. Kaede work was the other way round: the turnaround matched the
  design and the body views did not (red and black), so the front view was recoloured by a single-image edit naming every
  garment, and a real back view drawn from it.
- **Open, cast-wide: many "three-quarter back" body views face the front** (seen on Hachi, Mitsu, Yuki, Asuka and Kaede,
  among others). A face detector cannot sort them (a real three-quarter back often shows the face over the shoulder: 68 of
  70 have a face). They train the models on a second front view instead of the back. Worth one pass that redraws them from
  the front view with the same edit (`angle_prompt("back-right quarter view")`, angles 0.9), carded per character.
- **Ryo retrain after the white-teeth Keep (2026-12-18): not used.** Rebuilt set (56 pictures, no "gold tooth" in any
  caption, new portraits in). Old vs new at 0.55 and 0.75 on `life-ryo-laugh` (new, unseen grin) and `cine-ryo-2`: the old
  model already draws plain white teeth everywhere once the design text dropped the tooth; the new one adds a jagged
  many-teeth grin at 0.75, cheek dots, and drifts the setting. Old model stays; the new one is in `old-2026-12-18/` as
  `*-not-used`. Lesson: when the fix is a design-text change, test the old model with the new text before retraining.
- **Back views that face the camera (2026-12-18).** Checked all 70 by eye: 38 face the front, and every one went into
  training captioned "from behind, three-quarter view, looking back" (BODY_VIEWS), teaching the models that "from behind"
  can mean facing the camera. All 38 are now in `lora_exclude.json` (11 were already). Redrawing them from the kept front
  view (`edit_workflow` + `angle_prompt("back-right quarter view")` + the outfit text, angles 0.9) in rounds, one card
  per character; first round Nagi, Saeko, Yuki, Wataru.
  All 38 redrawn (2 takes each, best picked by eye) and carded per character, 19 cards. Checking against the design text
  matters before calling a detail wrong: Tadamori's cane, Yuki's katana and visor, Wataru's purple ear cables and Goro's
  oil stains are all in their designs. Where the front view and the design disagree (Nagi/Wataru navy coat + lantern,
  Mei's off-duty trousers, Jun's charcoal trousers) the card says so; back views follow the front, except Mei and Jun
  where the edit followed the text. Install script: kept cards replace the back view, rebuild views.png and come off
  `lora_exclude.json`.
- **Head-sheet check (2026-12-19), all 70 outfits: head angles + expressions against the portrait and design text.** Two
  faults carded: Daichi's signature/work heads were light-skinned while his design and off-duty sheet say tan (his kept
  night scenes read light-to-medium, so the card asks); Old Hara's heads drew a black lens instead of the gold monocle
  ring with a glowing spiral over his RIGHT eye. Both redrawn from an edited front head (`_headangles_from_front`,
  `_expressions_from_face`). Checked the monocle side per panel by its orange glow: all on his right eye (a contact sheet
  at small size made the three-quarter view look flipped). Old Hara's off-duty side view grew a white tuft: a fix_area
  redraw only ghosted it; what worked was painting the skull in code (outline fitted to a circle from the visible top of
  the head, skin inside, background outside), then pixel clean-up of the leftovers. The Sad face's plain eye got the
  glowing eye copied from the Neutral face (same ring size and place).

## 2026-12-19: one artist (owner: everything must look drawn by the same artist; target = Hachi at the pier)
- Turnarounds and body views were a flatter, thick-lined cartoon style compared with portraits, head sheets and scenes. The cause is the image-edit step that drew the side and back views.
- What didn't work: restyling the old sheets (img2img 0.45/0.6, tile-held finish, sheet face pass). They keep the old lines. Words for softer light on grey pushed the faces semi-realistic.
- Scene recipe on plain light grey: the faces match the kept head sheets, but the bodies come out gritty and over-textured. Not the pier look on its own.
- `tools/style_check.py` (CSD style similarity) works, but it reacts to light and colour as well as drawing. Use it to rank candidates under the same light only.
- House-style LoRA `nw_house`: trained on the 11 stills the owner picked as pier-like, plus the pier picture. 35 crops, WD14 content tags, 1000 steps, rank 16. Chained after the character LoRA at 0.6, with night words ("dark, night, dim lighting" / negative "daylight, bright"), it gives thinner lines, sleeker faces and outfits closer to the designs. Against: a little brighter, and Mama Sato looks younger. Carded for the owner as yes or no.
- Review page: a `select` file in an experiment folder makes a choose-what-you-like card, where pictures you don't touch count as Reject. The first pick cards lost the owner's answers because untouched pictures defaulted to Keep.

### 2026-12-19: Hachi stills "look good but not the same art style"
Owner reviewed six house-style Hachi stills: good, but not the pier picture's style. Measured against the pier
picture they were ~2x brighter and more contrasty (pier: mean 0.12, std 22, no highlights above 151) with ~3x the
hard edges, and her eyes were glowing discs (pier: blue with pupils). Causes: the shared STYLE asks for "thick
outlines, high contrast, bloom"; the late IPAdapter reference is her flat turnaround figure; her design says blank eyes.
Test direction (`tools/photo_first/v13_pier_test.py`, out/v13-pier/): pier words (thin lineart, soft edges, low
contrast, muted), pier picture as the late style reference (REF=pier), EYES=1 (blue with pupils), then a 50% L-channel
histogram match to the pier picture. Colour (a/b) matching made her hair greener and was dropped. Carded as one
yes-or-no question (hachi-pier-direction); the six-still card was retired.

### 2026-12-19: idea for the character creator (owner note, not scheduled)
Bring the main-reference process into `tools/character_creator.py` once it has worked for Hachi and two or three
more: 1) candidates drawn with the pier recipe (house LoRA, pier words, soft light); 2) the locked pick becomes
`main_reference` and the sheet is built from it; 3) after the lock, a local model (Ollama) plus the WD14 tagger draft
`look_logic`, `habits` and `routine` from the description and the picture; the player edits, owner approves. Drafts
only, never decisions.

### 2026-12-19 Hachi sheets: back views and small details
- Off-duty back views drew a short pullover (green at first) no matter the words. Fix: `BACK_EARLY=1 BACK_W=0.7 BACK_END=0.35` in `sheet_from_reference.py` lets the old sheet's back figure guide the outline from the start. At 0.85/0.6 the old flat line style took over; 0.7/0.35 keeps the length with less style loss (still darker than the fronts).
- Shoulder badges kept coming back on front views; took the cleanest of five takes and painted the pink dark (HSV, shoulder zone only). Redraws beat patches for big parts; recolour is fine for a small flat spot.
- Card `hachi-both-sheets` carries both outfits for one Keep.
## 2026-12-17 — ideas from the owner's Facebook links: sharper loops kept, breathing portraits kept

The owner sent 17 Facebook posts to scout; four tests came out of them (plan approved 2026-12-17).

- **Sharper loops, Keep** (card `test--loop-upscale-rin-smoke`): the dry smoke-break clip through the anime-video
  upscaler `realesr-animevideov3` (BSD-3) at x4, lanczos down to twice the size, then the rain drawn after. It beat a
  plain resize (soft) and RelayVSR from the same post (Apache 2.0, built into ComfyUI 0.45.2, 12 s a clip), which
  adds live-action skin texture and a red fringe on the hair. Now `python -m tools.loop_still.over_video IN OUT
  --upscale` (about 40 s on the 4070); older loops stay as they are.
- **Breathing portraits, Keep** (card `test--live2d-portraits`): moving Live2D-style rigs (blink, breathing, hair
  sway, expressions, no lip-sync) as in LangCore Live2D Studio (AGPL code, sample art CC BY-NC-ND, so its code stays
  out of the game). Next: one straight-on, arms-down picture of Rin for the owner's Keep (her kept sheet is
  three-quarter with a hand on the hip), then a layer split on the GPU box and a rig, shown moving on a card.
- **Act it yourself:** the owner asked for a stock clip instead of filming one. Mixkit clip 36446 (Mixkit free
  licence: a man in the rain taking one drag), seconds 13-18, mirrored so the cigarette is in Rin's left hand, drives
  Wan Animate 2 distilled (Comfy-Org, Apache 2.0, int8) on a waist-up crop of the Rin alley still. Wan Animate 2
  draws the background from the prompt, not from the still, so the alley is described in words.
- **3D location sets:** waits until the act-it-yourself card is answered.
