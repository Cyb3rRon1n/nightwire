# Character pipeline: one main reference, one look

The template for bringing any character (cast or player-made) into the one house style. Built on Hachi
(2026-12-19/20) and used for every character after her. The owner's rules behind it:

- **One artist.** Everything should look drawn by the same artist. The target is *Hachi at the pier*
  (`design-data/lab-archive/2026-11-06/world-page/ed-hachi-92-full.jpg`).
- **One main reference per character**, picked by the owner. It drives the design, the sheets, the retraining and
  every check after. Where no kept picture is good enough, draft candidates in the pier style for the owner to pick.
- **Stay true to the character.** If the reference does not show it (Hachi's robot knees), it is not drawn.
- **Small details matter.** Sleeve ends, boot trims, badges: a sheet whose views disagree teaches the character model
  that the detail can be anything, and every still then invents its own. Lock a few signature details, make them
  agree on every view, keep the rest simple.
- Nothing in use changes without the owner's Keep. Old files are backed up, never deleted.
- **Soul first** (owner 2026-12-28). The pier picture works because you can feel who Hachi is: an android built to look
  perfect, hiding what she is with a hint of shame, free on paper but still knowing what she was made for. Every
  character gets that depth before any drawing: what they were made or raised for, what they hide, what they want and
  will not say, and how it shows in stance, eyes, clothes and habits. The mood is the dark reality of a cyberpunk city,
  never cheerful. Their look, habits and faces follow from it.

## Steps

Each step ends in a review card (`tools/review`, see CLAUDE.md) unless marked *mine*.

1. **Main reference (owner picks).** A select card with every kept picture of the character
   (`tools.kept_stills.kept_stills(slug)`), the pier picture as the style target, my pick and why per picture.
   None good: draft candidates in one shared pier casting shot (`ref-<slug>` in `v13_library.py`), e.g.
   `DRAFT=1 REF=pier CHAR_W=0.3 python tools/photo_first/gentle.py tools/photo_first/v13_pier_test.py ref-<slug> 1`,
   and card those; the owner can re-choose later.
2. **Design from the reference (mine, then card with the sheet).** In `narrator/worlds/designs/<slug>.toml`:
   - `soul`: four or five lines by the Character writer from the story and the main reference (made for, hides, wants,
     how it shows); the Acting reviewer judges every face and pose against it;
   - `main_reference = "<path>"`;
   - tags, appearance and wardrobe rewritten to what the reference shows, nothing it does not show;
   - `look_logic`: why they dress and look this way, and the **locked details**, named (Hachi: "the only loud colour
     is the magenta tie and the thin glowing magenta edge of her flared sleeves; plain black boots; no patches");
   - `habits`, `routine`: how they stand and move, where they are at night (feeds poses and scenes);
   - negatives for what keeps creeping in (Hachi: bracelets, cuff straps, bell sleeves, badges, robot joints).
   Back up the toml first; run `pytest tests/test_designs.py tests/test_image_prompt.py tests/test_imagegen.py`.
3. **Sheet from the reference (mine).**
   `HOUSE=nw_house.safetensors@0.6 python tools/photo_first/gentle.py tools/photo_first/sheet_from_reference.py <slug>:<outfit>:<view> <seed>`
   for views front, tqf, side, tqb, back, 2 seeds each, **one picture at a time with a ping of the GPU box between**.
   Outfit-only words go in `EXTRA["<slug>:<outfit>"]` / `EXTRA_NEG`, never in the shared design (an off-duty cardigan
   word leaked into the signature outfit once). Back views that lose the outfit's shape: `BACK_EARLY=1 BACK_W=0.7
   BACK_END=0.35` lets the old sheet's back figure guide the outline (0.85/0.6 brings back the old flat style).
   Lessons from Jun (2026-12-21): the casting references are thigh-up, so the sheet words now push full body (a
   cropped take is drawn bigger and will not line up in the turnaround); back views turn the head on about half the
   seeds, so draw 4-6 seeds of back and tqb and keep the ones that face away; when a detail (Jun's chain) will not take
   a hand fix, make every view agree with what the generator draws reliably and write that into the design.
   2026-12-21, owner on the word-drawn Jun sheet: "no consistency compared to reference". When the main reference is not
   full body, make the sheet from the picture itself: `tools/photo_first/sheet_from_edit.py WHO:OUTFIT:front SEED`
   (Qwen-Image-Edit stands the figure up full body), then `FRONT=<seed> ... :tqf|side|tqb|back SEED` turns that front.
   Faces and clothes stay the reference's; seed 2 gave clean grounds. A NoobAI unify pass over it (0.4/0.55) made the
   face harsher and lost the chain, so the sheet stays plain; the house style comes in at render time.
   Then, same day, owner: the plain edit-model sheet "did not look like same art style". What fixed both: the edit
   views as the starting image (`INIT=<folder of front|tqf|side|tqb|back.png> INIT_D=0.6`) for the pier recipe itself,
   `REF=pier CHAR_W=0.3 v13_pier_test.py sheet:WHO:OUTFIT:VIEW SEED`. 0.6 keeps the pose and face, 0.75 drifts.
   The sheet tool's own look (sheet_from_reference.py INIT=...) gave thick lines and wide eyes: not the pier hand.
   2026-12-22, owner on Rin's redrawn sheet (Redo): every view differed a little in colour, cigarette and head or face
   shape, and the back view showed her cheek. A sheet is the reference every future picture learns from, so it is
   stricter than a scene: no props at all (cigarettes, drinks, phones are added per scene; `sheet:` shots now ask for
   empty hands and push props out), the same head and face shape and the same colours in every view, and no cheek
   from behind. The small-detail allowance (which hand, earring colour) is for scenes, not sheets.
   Side views can invent ear and belt chains: NEG_EXTRA="(wallet chain:1.4), (chain earring:1.4), ..."; back and tqb
   need 2 seeds.
   Colours in a main reference are lit by its scene (owner 2026-12-21: Jun's shirt is white, the pier light made it
   blue). Step 2 checks clothes, skin and hair colours against the design; `sheet_from_edit.py` then names the design's
   true clothing colours, skin tone and hair colour in the edit prompt. Details the picture lacks that are identity
   (a mechanical eye, a monocle) go to the owner as a question, not a silent change.
   Tried 2026-12-21, not useful: imgutils CCIP likeness scores against the main reference. Jun's rejected word sheet
   (0.05-0.07), rejected plain edit sheet (0.04-0.09) and liked pier sheet (0.04-0.08) overlap, and Kenji scored 0.11
   against Jun, under CCIP's own 0.18 same-character threshold. Keep judging at full size, side by side.
4. **Pick and check (mine).** Best take per view, full size, beside the main reference. Then the detail check:
   `python -m tools.fix_detail strip check.jpg --band Y0,Y1 <the five views>` for each locked detail (wrists, boots,
   shoulders) and look at them one under another. Every view must show the same thing as the reference.
5. **Fix details by hand (mine).** When words cannot hold a detail (they flip between extremes: Hachi's sleeves went
   strap cuffs → bell sleeves → turned-back cuffs), redraw only that spot on the picked views:
   - `python -m tools.fix_detail cuff VIEW.png --out FIXED.png --box X0,Y0,X1,Y1:FLARE ...` (sleeve ends; 0.7 redraw);
   - `python -m tools.fix_detail erase VIEW.png --out FIXED.png --box ...` (a forbidden badge or patch);
   - anything else: `python -m tools.fix_area` with a painted rough coat (`--fill`) and 0.6-0.7.
   Read box coordinates off a gridded crop. Check before/after side by side: a correct fix that looks pasted still
   fails (owner 2026-12-17). Re-run the strip check.
6. **Sheet card (owner).** Both outfits on one card, the main reference and the old sheets as references, my lean
   with numbered reasons and the case against. Fix notes come back as boxes (`python -m tools.review marks`).
7. **Install (mine, after Keep).** `python -m tools.install_sheet <slug> <outfit> FRONT TQF SIDE TQB BACK` backs the
   old files up to `before/<date>/` and writes the turnaround, views, angles and full-size `sheet/` views.
8. **Retrain (mine).** `python tools/photo_first/lora_data.py <slug>`: with a `main_reference` it trains on that picture
   (plus head crop) and the installed `sheet/` views only, captioned in the pier style. Then on the GPU box
   `SCENE_REPEATS=20 ./lora_train.sh <slug> 1200 nw_<slug>_pier` (a new name; the old model stays in use until step 9).
9. **Old against new (owner).** `EYES=1 REF=pier CHAR_W=<0.55|0.75> LORA_NAME=<model> python tools/photo_first/gentle.py
   tools/photo_first/v13_pier_test.py <shot> <seed>` for both models on shots the training never saw. Keep → rename the
   new model to `nw_<slug>.safetensors` (old one to `loras/old-<date>/`). Worse → keep the old.
10. **Stills.** Only now redraw the character's stills, each checked at full size beside the sheet.

## Studio phases, checks and review panel

The steps above, run like an anime studio: fixed phases, each with a role, a person or check, and an exit test. The
owner is the director; I am the animation director. Spec: `docs/superpowers/specs/2026-12-21-studio-checks-design.md`.

| Phase | Studio role | Who | Exit test | Steps above |
|---|---|---|---|---|
| 1 Main reference | director's casting | owner | Keep on a pick card | 1 |
| 2 Design | character designer (settei) | me | design words match the reference at neutral light: clothes, skin, hair colours; identity questions go to the owner | 2 |
| 3 Poses | layout | edit model | five views from the reference (Layout reviewer) | 3 |
| 4 Drawing | key animation in house style | pier recipe from the poses | takes exist | 3 |
| 5 Checks | model, colour, detail checkers | `tools/sheet_check.py` | per take: pass / flag / hold | 4 |
| 6 Correction | animation director | me | best take per view at full size beside reference + pier; local fixes; checks re-run | 4-5 |
| 6b Review panel | layout, model, colour, continuity, acting, style | one blind subagent each | per-picture answers; identity/learned issues become card notes | 5-6 |
| 7 Sheet card | director | owner | Keep / Fix / Redo | 6 |
| 8 Retake | status | back to the phase the owner's box names | new card says what changed | 6 |
| 9 Install, retrain, old-vs-new, stills | as steps 7-10 | | | 7-10 |

### Where the checks run

- **Phase 5, after drawing, on every take before picking** (QA venv, CPU only, the GPU keeps rendering):
  `~/.cache/nightwire-qa/bin/python tools/sheet_check.py check TAKE... --design SLUG:OUTFIT [--start DIR] [--card DIR] [--head]`.
  It writes notes, numbers and held per take into `checks.json` beside the takes (other keys there, like the panel's,
  stay) and gives one short line ("Model ok, colour ok, details 7/10"). With `--card` it sets only the notes in the card
  folder's `checks.json`, and leaves out notes from quiet checks. Quiet checks stay off the line too. `--head` is for
  expression panels (head crops): face, gender and ears only, matched to the card's files by file stem. Today every
  check only flags (holds file is `{}`); a check may hold a take only after `python tools/sheet_check.py calibrate` shows it never flagged an owner-kept
  view (10+ kept views of that view type). Re-run `calibrate` after new owner Keeps. Held takes stay on disk with reasons.
- **Phase 6b, after my picks and fixes.** Order matters:
  1. I write my lean into `opinions.json` first.
  2. I dispatch the panel: for each reviewer (layout, model, colour, continuity, acting, style) print the brief,
     `python -m tools.review_panel brief REVIEWER WHO:OUTFIT --views DIR [--facts FILE]`, and give only that text to
     **one fresh subagent per reviewer**. The brief points at copies of the pictures in a fresh folder under
     `~/.cache/nightwire-qa/briefs/`, never into the card folder, and its facts are the measured checks only. The
     reviewer never sees opinions, card text, method or another reviewer's answer. Pictures are named by file stem
     (`signature-front`, `Neutral`): on a card, the manifest's `files` without `sheet-all`. My lean must be written
     before the panel runs; nothing checks this, I check it by hand.
  3. Save each answer: `python -m tools.review_panel save CARD REVIEWER ANSWER_FILE --views DIR` (bad JSON, an
     unknown or missing picture, or `ok: true` beside an identity/learned issue is rejected, nothing stored). Each answer
     is stored with the time it was saved.
  4. Merge into the card: `python -m tools.review_panel notes CARD --card DIR`. Only `identity` and `learned` issues
     become card notes, under the `panel` key of the card's `checks.json`; each run replaces that list, so a retake
     that passes clears the old complaint. `cosmetic` never becomes a note, and NUC answers never do (not calibrated).
  5. Nothing holds a take automatically. Rule: I may not lean keep on a picture that carries a panel note unless my
     lean says why the note is wrong or does not matter; otherwise I change the lean.
- **NUC juror, in the background.** `python -m tools.nuc_juror judge CARD model|continuity WHO:OUTFIT --views DIR` sends the Model and Continuity briefs to Qwen3-VL on the
  NUC, one view per call (~5 min per view on CPU), stored as `nuc-<reviewer>`; `control REVIEWER WHO:OUTFIT` runs negative
  controls. Each view gets its own brief, worded for an attached picture; an empty or unreadable reply is asked once
  more. If the NUC is down, or a view's reply is still rejected, the command prints "NUC unavailable" or "NUC answer
  rejected" (with the start of the reply), stores nothing, and the card goes without it.

### Retake routing

When the owner's boxes come back, I name the phase they point at: **pose** (phase 3), **drawing** (4), **colour** (4-6),
or **detail** (6). Work goes back to that phase only, and the next card's first line says it: "redone in Colour: shirt
now white". No other state to keep.

### Expressions

Each character's own set lives in the design (`expressions`, `expression_tell`, `expression_never`; see
`docs/character-expressions.md`). A design with none uses the shared set, as before. The Acting reviewer checks every
panel against the character's set, tell and `never` list. Edit words are face-only (brows, eyes, mouth, head tilt): the
edit model draws every word it reads, so props, hands and places stay out.

One set, one hand (owner 2026-12-22, Hachi): every panel must look drawn by the same artist as its siblings. The edit
model redraws the whole face even when only the mouth should change (rounder jaw, brows, smaller eyes, pink lips), and
three more seeds did the same. When an expression only moves the mouth, keep the kept Neutral panel and redraw the
mouth line by hand: inpaint the old line (cv2 TELEA), draw the new one in the sampled line colour with tapered ends,
and check that the changed pixels stay inside the mouth box. The Style reviewer now also names the panel that stands out.
Neutral is edited too when the set's other panels are: a single untouched panel stands out. A mouth-only expression can
bend the kept mouth line with a small warp instead of a redraw.

### Detail list, part checks and the gate (spec 2026-12-22-studio-departments)

Sheets kept failing on small details that differed between views (owner: hair, clothes, earrings). The fix is a studio
model-sheet department:

1. **Detail list first.** `design-data/<slug>/inventory/<state>.json` (`tools/inventory.py`): every detail with its side
   in the character's own terms, its colour chip, and the items that must NOT appear (another outfit's knee pads, props).
   Write it from the main picture at FULL size, part by part. Rin's first list, written from memory and the design text,
   had three wrong rows (pink side, no sleeve print, socks); the main picture is the truth, then the design text is fixed
   to match it (Rin's said "pink next to the shaved side", which pulled generators to paint pink over the shave).
2. **Never mirror a view.** A character's two sides differ; a flip swaps every one-sided detail at once.
3. **Draw every view on one canvas.** `tools/photo_first/sheet_canvas.py WHO:OUTFIT SEED...` (turnaround add-on for
   Qwen-Edit 2511; recipe read from the add-on's own example sheets: empty 2608x1088 canvas, bare trigger "Character
   turnaround sheet", 4 Lightning steps, then widen to 3300). Figures come out as front, profile facing image-left, back,
   three-quarter back (facing image-right), three-quarter front (facing image-left). Clothes, pants and shoes held across
   all five views on all six first seeds; the per-view edits never did. Extra words overshoot (half her hair went pink)
   and a scene picture as input carries the scene into every figure: the input is a plain full-body front.
4. **The input front is the design.** The canvas copies the input's details faithfully, wrong ones too (both of Rin's
   first canvases carried the input's marks on both sleeves and flaps on the gloves). Check and fix the input against the
   detail list before drawing.
5. **Measured part checks** (`python -m tools.part_check CARD_DIR --who SLUG --state STATE`, qa venv): band crops per
   view (`tools/parts.py`), the plain ground left out of every count (a teal ground read as a grey shave in 30% of every
   head box), sides measured from the face's centre with a 5% dead zone, hair sides only in front, back and profiles
   (a three-quarter head puts the fringe off-centre), speck removal only when an item must be hidden (hair shine read as
   a shave). Writes `checklist.json`, shown as a grid on the card.
6. **Part checkers.** `python -m tools.review_panel partbrief hair|clothes|accessories WHO:OUTFIT --views DIR` (qa venv):
   each sees only its parts' crops beside the main picture and answers every list row per view; code tells it where a
   one-sided item should be ("on the LEFT of the picture, or hidden from this angle"), so it never works out sides. On
   the rejected pier-5 sheet they found what the old panel let through: knee pads, sleeve straps, shoes changing between
   high and low tops, extra pockets, different earrings per view, the shave missing from behind.
7. **The gate.** `python -m tools.review build` holds any unanswered card with a failing part check or an open
   identity/learned panel note and prints it as `held:`. A `question` file beside the manifest releases a card that asks
   the owner about the flag on purpose.

### Weekly

- `python -m tools.review agreement` (me) and `python -m tools.review agreement --panel` (each reviewer, the NUC
  included, against owner verdicts; only answers given before the owner's newest answer on that card count). A reviewer with 20+ answered views that agrees no more often than I do and catches nothing is marked drop.
- `python tools/sheet_check.py calibrate` after new Keeps.

## Character creator

The Studio's create-character flow should follow the same template: describe → 4 pier-style candidates → the player
locks one (= `main_reference`) → a local model drafts `look_logic`, `habits`, `routine` and the locked details from
the description and the picture, as drafts the player edits → steps 3-5 automatically → sheets for the player to keep.

### Photos (built 2026-12-22, switched off)

Spec `docs/superpowers/specs/2026-12-22-face-import-design.md`, plan `docs/superpowers/plans/2026-12-22-face-import.md`.
Two features share one photo core in `tools/character_creator.py`: **photo start** (a player's own face photo seeds
their character's first candidates) and **your face in a picture** (`/create/face/`: up to three pictures and up to three
face photos; the main figure's face is replaced in each picture's own style).
- Off unless `NIGHTWIRE_PHOTOS=1`; every photo route is 404 while off. Gate: the owner limits player Tailscale accounts
  to the Studio (:8080) first (the face trial's winner, method C below, is picked); outsiders need their own web address
  with a login.
- Consent (own face, 18+, stored up to 30 days) before any upload. The browser re-encodes to JPEG; the server strips
  every metadata segment except the JFIF header and gives files random names.
- Only hair, eyes, glasses, facial hair, freckles, an adult age band (20s to 60s+, no younger choice) and the face's
  shape are read (qwen3-vl on the NUC, closed vocabulary). Never gender, ethnicity or skin; no face embeddings. The
  player's own answers win over the photo.
- The age and face shape only steer the drawing (trial round 7: it fixes the face's build and the edit can't undo it):
  "<n> years old" (the player's "Apparent age" answer first), the shape's words, wrinkles from 50. The adult guard stays
  in the negative; a round face drops only "round face" from it. The edit ends by asking to keep the face parts, drawn as an adult (never "age"). Everything
  else drawn for a from_photo character (candidates, variations, sheets) carries the whole adult guard too.
- How a photo start draws (method C, owner's pick 2026-12-23, from `tools/photo_first/face_trial.py`): first the
  character is drawn from words only, no photo pixels, in the trial's words: the house anime style plus the pier words,
  upper body looking at the viewer on a city street at night, with the player's answers (a black jacket if they chose
  no outfit) and the reading they kept, the hair style weighted up. The character sheet's grey studio words are left
  out: through the edit they came back as checkerboard backgrounds and a flat western cartoon look. Facial hair the
  photo doesn't show goes in the negative (a beard still allows a moustache and stubble). Then the photo's face goes on
  with the two-picture Qwen edit (the drawing is picture 1, the photo picture 2), naming only the glasses or facial hair
  the photo shows and the player kept; naming one it lacks draws it on. If the player answered their hair, the edit
  swaps only the face and keeps the drawing's hair. Only the head area of that edit is kept over the drawing, grown a
  little for hair and chin, so the drawing's clothes and background stay (grown as far as for a picture, the photo's
  t-shirt came through). Players still see the plain tags; the weights exist only in the prompt. The face-in-picture
  flow has no reading of its face photos, so its edit names nothing extra.
- "Read my photo" writes the reading into the look answers (hair, eyes, facial hair or makeup). An answer still
  holding exactly that text (compared as comma-separated tags, ignoring case and spacing, after the page drops what
  "never" rules out) counts as the photo's reading, not the player's words: it is drawn the trial's way, with the hair
  style weighted, the facial hair the photo lacks in the negative, and the edit swapping face and hair. Only an answer
  the player changed is theirs: changed hair keeps the drawing's hair, and changed face words decide the facial hair.
- A photo start needs the player's own skin tone answer ("Choose a skin tone first: we never guess it from your
  photo."): the drawn body must match the face the edit puts on. Once a photo is read, the page marks the skin tone
  question as needed and checks it before sending. A "never" choice for glasses or facial hair that the
  photo shows is refused too ("change one of them"), because the edit would copy it from the photo anyway.
- From-photo pictures stay clothed and general: revealing words are refused, a negative prompt is added, and every
  picture is rated by the NUC vision model (one re-roll, then dropped; fails closed). An uploaded picture is rated
  before it is stored, and its results get no re-roll. Sheets of photo characters are not rated (they contain no face
  from the photo: they are drawn from the answers).
- Photos are deleted at lock-in, on Delete, or after 30 days. ComfyUI copies (`COMFY_INPUT` = input/nw_photos) and
  renders (`COMFY_OUTPUT` = output/character_creator) are removed after each job and swept hourly.
- Owner API for picture sessions (no page yet): `GET /create/api/owner/<token>/pictures` lists them,
  `DELETE /create/api/owner/<token>/pictures/<id>` removes one.

## Lessons (keep adding)

- Style words that ask for thick outlines or high contrast pull away from the pier look; the pier picture measures
  brightness ~0.12, contrast ~22, no highlights above 151.
- The old character LoRA carries the old look (joints, glowing eyes): retrain after the sheet, never before.
- Eyes: "detailed eyes" makes wide staring eyes; Hachi's are "(half-closed eyes:0.8), narrow eyes, eyelashes, aloof".
- A colour-matched grade turned hair green: match brightness only (50% L-channel).
- The same-character check (CCIP) is coarse: it calls every variant "same". Eyes and side-by-side crops decide.

- **Start images must be portraits (2026-12-21).** The edit model saves wide 2496x1664 pictures. Squashed into the 2:3
  draw size, Rin and Ide came out stick-thin, Ide turned into a woman and rabbit ears appeared. `v13_library.py` now
  centre-crops INIT views to 2:3; check `qedit/init` sizes anyway (Jun's were 1109x1664).
- **Men drift towards the pier girl in turned views (2026-12-21).** Akira on every view, and Ide on side and
  three-quarter-back, came out as a girl with a bob: the pier style reference is Hachi, and the less face a view shows,
  the more she wins. Negatives barely move an INIT 0.6 drawing (Akira's redo changed ~1%); name the identity in `POS_EXTRA` instead (`v13_pier_test.py`): "(1boy:1.4), (adult man:1.3), sharp jawline" made Akira a man, "(very old man:1.4), (deeply wrinkled face:1.3), holding a wooden walking cane" kept Tadamori old with his cane, "(short spiked hair:1.3)" kept Kenji's hair. Write POS_EXTRA for every character before the first pier pass.
- **Clear out old canon before drawing.** Rin's appearance line still said pixie cut and pink tips after her main
  reference changed to a bob with a pink streak; the sheet mixed both. Read `appearance` and `required` too, not only
  `tags`, when a main reference changes a look.
- **Small colour fixes: fade, don't cut (2026-12-21).** A hard hue shift inside a box left teal blocks on Mei's neck
  (the gem's glow had coloured the skin), and fix_area with `--fill` over the gem made flat blobs. What worked: blend
  the shifted colour in by "how gold is this pixel" times a fall-off from the gem's centre (Mei's three earrings), or
  only the tall streak-shaped pieces of a colour (Rin's pink streak, keeping the round shine on her crown). Red soles:
  darken only true red pixels with a soft edge; `fix_detail erase` left a flat grey patch.
