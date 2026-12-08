# Generating Images with Nightwire's ComfyUI

This guide is for people and for coding agents such as opencode and Claude Code. It covers the homelab ComfyUI on the GPU box, which runs Nightwire's approved anime-cyberpunk look.

## Where it is

- **ComfyUI:** `http://192.168.10.41:8188` on the LAN (gpu-box-4u; Tailscale once it is set up there).
- **GPU:** an RTX 4070 with 12 GB of VRAM, shared with Ollama (`qwen3:8b`) and Kokoro. Only one big job fits at a time.
- **Models on the host:**
  - `NoobAI-XL-Vpred-v1.0.safetensors` (checkpoint);
  - `Smooth_Booster_v3.safetensors` (LoRA);
  - `2x-AnimeSharpV2_RPLKSR_Soft.pth` (upscaler).
- **The look and its rules:** `docs/art-direction.md`. Read it before writing prompts for Nightwire content.

## The easy way: Image Studio (people)

Open **http://192.168.10.41:8080/studio/** (LAN; there's no login). Pick an approved character, a shot and a location, describe what's happening, then press Generate. Results show live progress and can be reused with the same seed or a new one.

It runs on `tools/image_studio.py` and enforces the content rules in `docs/art-direction.md` on the server: approved designs only, no raw prompts or custom negatives, and descriptions asking for nudity, sexual content or minors are refused. One character per image for now. Tags and seed alone don't hold a face perfectly steady across scenes.

**Updating it on the GPU box** (its own nightwire checkout isn't used):

```
rsync -a --delete --exclude __pycache__ --include 'tools/' --include 'tools/*.py' --include 'narrator/' --include 'narrator/**' --include 'engine/' --include 'engine/__init__.py' --include 'engine/character.py' --exclude '*' ./ 192.168.10.41:anvil-deploy/stack/image-studio/app/
scp tools/image_studio.html 192.168.10.41:anvil-deploy/stack/dashboard/studio/index.html
ssh 192.168.10.41 'cd anvil-deploy/stack && docker compose restart image-studio'
```

New approved designs need only the rsync. Jobs are in `image-studio/state/jobs.json`; images are in ComfyUI's `output/image_studio/`.

### The character creator (players)
Live at `http://192.168.10.41:8080/create/` (deployed 2026-12-02). It is the `character-creator` compose service on
port 8768, behind nginx `/create/` and `/create/api/` with `access_log off` (the paths hold private links). Its config
is in `homelab-ops/gpubox`. Photo upload is off until the owner limits player Tailscale accounts to `:8080`.
Characters are stored in `character-creator/state/`, which is never put in git. The container is
`python:3.12-alpine` plus Pillow (`character-creator/image/Dockerfile`, for the colour guide); the head close-up's
imgutils isn't installed, so its guides have no close-up. Anything else the creator imports must be stdlib. To deploy:
```bash
rsync -a --delete --exclude __pycache__ --include 'tools/' --include 'tools/*.py' --include 'tools/*.html' --include 'narrator/' --include 'narrator/**' --include 'ruleset/' --include 'ruleset/*.py' --include 'engine/' --include 'engine/__init__.py' --include 'engine/character.py' --exclude '*' ./ 192.168.10.41:anvil-deploy/stack/character-creator/app/
scp tools/character_creator.html 192.168.10.41:anvil-deploy/stack/dashboard/create/index.html
ssh 192.168.10.41 'cd anvil-deploy/stack && docker compose restart character-creator'
```
The outfit step stays as free text until clothing items pass their test cards (Plan 2). Mark an item `test = "pass"` in
`narrator/worlds/wardrobe.toml` and redeploy.

## Option A: the ComfyUI web UI (people)

1. Open ComfyUI and go to **Workflows** (left bar). Pick a `Nightwire - …` preset:

   | Preset | Makes |
   |---|---|
   | Portrait – portrait | head-and-shoulders character portrait, in-world neon |
   | Closeup – base, 1080p, 4k, phone | **owner favourite**: moody close bust, glowing neon, few tags (keep the prompt short) |
   | Character – base / 4k | full-body character model sheet, dark backdrop |
   | Scene – base, 1080p, 4k, ultrawide, phone | locations with no people, including wallpapers |
   | Location – approved look | a location the way the shot plates render it (CFG 3.5, refine pass) |
   | Plain – base, 1080p, 4k, ultrawide, phone | game style with no subject forced |
   | Subject / Crowd – base, 1080p, 4k (and phone for Subject) | in-world scene with one adult character, or a crowd seen from behind |

   Day and Painterly presets were dropped 2026-11-11 (night only, one look).

2. Edit the box titled **"Positive prompt (edit me)"**. Keep the quality and style tags at the front, and replace the example description at the end.
3. Leave **"Negative prompt"** alone unless you mean to change the rules.
4. Click **Run**. Results appear in **Save image** and **Assets**.

To regenerate the presets after a style change, run `python -m tools.comfy_presets --out <comfyui>/user/default/workflows`. On the GPU box that path is `/home/sentinel/anvil-deploy/stack/data/comfyui/basedir/user/default/workflows`.

## Option B: the command line (agents and scripts)

Run it from the `nightwire` repo with its venv (`.venv/bin/python`, or `uv run`):

```
python -m tools.imagegen "<tags or description>" --kind scene|subject|crowd|portrait|closeup|character|plain --size base|1080p|1440p|4k|ultrawide|phone|square|portrait [--seed N] [--count N] [--negative "..."] [--raw]
python -m tools.imagegen --design hachi --size 4k          # an approved design's tags, negative and seed
```

- **Other switches:**
  - `--day` gives the daylight look;
  - `--subject 1girl|1boy|1other` sets the subject (adult tags follow it);
  - `--sheet-style` gives a portrait on the model-sheet backdrop;
  - `--checkpoint`, `--lora`, `--steps`, `--cfg`, `--sampler`, `--scheduler` and `--no-vpred` experiment outside the locked look.

- **`--kind`:**
  - `scene` adds the game style and "scenery, no humans";
  - `subject` gives an in-world scene with one adult character, and `crowd` a crowd seen from behind;
  - `portrait` gives a bust portrait with the mature character look;
  - `character` gives a full-body sheet style;
  - `plain` adds the game style only.
- **`--raw`** sends the prompt exactly as written: no style, quality tags or default negatives.
- **Output:** `design-data/imagegen/<kind>-<size>-<seed>.png` plus `.workflow.json`, which you can open in the web UI to tweak.
- **Timing (4070, measured 2026-11-28):** about 25–35 s at base size, about 70 s at 4k, about 20 s for a `fix_area` redraw. Wallpaper sizes render at an SDXL bucket, then refine, upscale and resize to the exact size.
- **Prompts:** use Danbooru-style tags, not sentences. Subject first (`1girl, solo`, or `scenery, no humans`), then hair, face, body, outfit, setting, lighting.
- **Nightwire character and location designs** go through the design studio instead: `python -m tools.design_studio` (see `docs/design-studio-resume.md`).

Option C is the raw HTTP API: POST `{"prompt": <api workflow>}` to `/prompt`, poll `/history/<id>`, then fetch `/view`. `tools/imagegen.py` shows the exact graphs.

## Etiquette for agents

- **Check the queue first:** `curl -s http://192.168.10.41:8188/queue`. If a batch is running (for example a design-studio sheets run), wait or say so. Don't start a second batch.
- **Free the GPU first:** Ollama must not hold the GPU, since image jobs need about 7.7 GB. The tools do this; for raw API use, POST `{"model":"qwen3:8b","keep_alive":0}` to `http://192.168.10.41:11434/api/generate`.
- **Free ComfyUI afterwards** with `POST /free {"unload_models":true,"free_memory":true}`, so Ollama can reload.
- **Don't download new models or custom nodes** without the owner's OK.

## Content and licence

- **Nightwire's own pipeline** keeps characters adult and non-explicit (see `docs/art-direction.md`).
- **NoobAI-XL** is fair-ai-public-license-1.0-sd, and the **AnimeSharp** upscaler is CC BY-NC-SA 4.0. Both forbid commercial use, and that covers the images they generate.

## Review before publishing

Thumbnails hide most errors, so every image passes these steps before it goes on a page. Treat a failure as a reason to keep the image off the page or re-render it, and tell the owner about any flaw that remains.

1. **Prompt, before rendering.** Plan each shot against the checklist `python -m tools.taste` prints first (the owner's recurring fix and reject notes: scale and contact, blending, camera, action, cyberpunk feel, art style, framing). Nothing requested may appear in the negatives (a design's `negative` can block a prop the shot needs). Outfit words must match the model sheet, not only the tags.
2. **Tagger.** Run `tools.design_check` for required features and forbidden tags. Its flags are prompts to look, not verdicts.
3. **Character, at full size beside the turnaround.** Check hair, face, every outfit piece, chrome on the correct side, and props.
4. **Construction, at full size.** Check hands, held objects, vehicles (wheels, forks, how a rider sits or touches it), extra limbs and merged people.
5. **Brief.** Check that the image shows what was asked, in the right place, and that it looks like Kuroshio. Look for lettering that shouldn't be there, stray people, and shots that repeat another shot.
6. **Age.** Crop every head and check each one reads as an adult. Remove anything unclear.
7. **Owner.** Publish what passed, with its remaining flaws stated.

## Fix an area or render again

Fix the area when the image is right apart from a local error: a prop, a hand, a face, a piece of clothing. Render again only when the pose, framing or place is wrong, because a full render changes everything else too.

    PYTHONPATH=. .venv/bin/python -m tools.fix_area IMAGE --shape X,Y X,Y X,Y... --prompt "what belongs there" --out FIXED.png

- **Shape.** Trace the area in the image's own pixels, following its outline. Stay inside the object's edges: the fill runs to the edge of the shape.
- **Strength (`--denoise`).** About 0.4 for hands and faces (one [NoobAI guide](https://rentry.org/fluffscaler-noob) found hands turn messy by 0.45). Test on the image and keep the lowest that works.
- **Changing what something is.** A redraw keeps the colours underneath: Kaede's bare stomach stayed skin at 0.7. Add `--fill R,G,B`, a rough coat of the new colour taken from the same image. 0.6 turned it into cloth.
- **Limit.** This changes what is already there. It failed to add new objects: a cup under Mama Sato's pour glowed or vanished over 5 tries, and a hand repaint left a flat block. A wider crop did not help. Pick a different render instead, or change the action.
- **Faces.** Repaint at 0.4 and keep the result only inside a tight oval around the head. At 0.55 faces became different people, and a wide oval changed the background.
- **Check.** The tool refuses to save if a pixel outside the mask moved, and writes `FIXED-compare.jpg`. Look at the result at normal size too: at heavy zoom a fix can look flatter than the area around it.

Then run the fix through "Review before publishing" like any new image, and keep the original beside it.

## Testing a method

Change one thing at a time on the same seeds and the same characters, and record the settings. Compare at full size. Keep a new method only if it beats the old one on the same images, and write down what would have disproved it first.

## Character sheets per outfit

`python -m tools.design_studio sheets WHO --state STATE` draws one outfit's sheet set into `design-data/WHO/wardrobe/STATE/`.
The body views are drawn first. The turnaround is then drawn **around the kept front body view**
(`views/three-quarter-front.png`): that figure is placed in the picture as the front figure and only the side and back
are drawn beside it, so they copy its hair, face, build and outfit (owner, 2026-12-04; a turnaround drawn from text
alone kept disagreeing with the other sheets). So approve the front body view before the turnaround, and to redo a
turnaround run `sheets WHO --state STATE --only turnaround --redo`.

- The first figure of the result is the kept view itself. Check the side and back at full size against it.
- Small colour slips on the two drawn figures (a hem, a stripe, a tint on black cloth) are quicker to fix by colour
  than by another seed. A missing piece of outfit from behind (Rei's fur coat) needs another seed or the Qwen angle edit.

**Hard cases use an edit model for the side and back** (owner, 2026-12-05). For the characters in
`EDITED_TURNAROUND` (`tools/design_studio.py`: Daichi, Goro, Kaede, Shinji, Old Hara, Rei) the same command asks
Qwen-Image-Edit-2511 for a side and a back view of the kept front view, pastes the three on one sheet and runs only a
light refine (0.2). The two edited views are kept in `wardrobe/STATE/angles/`; delete one to have it drawn again.
Add a character to that list when the same-canvas draw fails on a mechanical arm on one side, long hair from behind,
an unusual pose or a long coat. About 90 s per edited view, 1 minute for the sheet.

**Expressions are edits of one kept face picture** (owner, 2026-12-05): `sheets WHO --state STATE --only expressions --redo`
uses the outfit's front head angle (`headangles/front.png`, grey light; the portrait if there is none) as the neutral
panel and has the edit model change only the expression for each other panel, so every panel has the same face, hair
and collar. Approve the head angles first. A portrait in the dark kept-still look is not used: its colour wash went into
all six panels. Without either picture the panels are drawn from words as before. The edit model draws every word it
reads, so the instructions describe brows and mouth only and name only lips, teeth, brows and make-up from the
character's marks; don't add "no tears" or name a monocle to protect it, and don't add a "not ..." or an extra
"keep ..." either: each one was drawn or broke another character (decisions log, 2026-12-05). A head picture framed
down to the waist gives small faces; cut it to head and shoulders first (Asuka). About 90 s per panel; the edit model and the drawing model swap, so run expressions
for several outfits in one batch.

**The other head angles are edits of the kept front head too** (owner, 2026-12-05): `sheets WHO --state STATE --only
headangles --redo` keeps `headangles/front.png` and has the edit model's angles add-on turn it for the three-quarter,
profile, from-below and from-above heads, so all five are one drawing of the character (drawn from words they were five:
Old Hara had a white mask in one and a black one in the next). The replaced heads go to `before/headangles/`. Looking
down needs the add-on at 1.2; at 0.9 it returns a copy of the front. Plain words on top overshoot. Check each set:
the profile's direction is not controlled, a one-sided mark can vanish when the head turns (Shinji's grey eye; recolour
it afterwards, don't redraw), and a wrong front head is copied into every angle, so correct the front first (Hachi's
white shoulders and blue tie). Without a front head the five are drawn from words as before.

Looking up (from below) uses the exact angle phrase alone at strength 1.0; any sentence after it holds the head still. Looking down keeps its sentence at 1.2 (the bare phrase gives a bird's-eye view). The bare looking-up phrase sometimes invents a sky or ceiling behind the head: the tool tests the border (`ds.plain_ground`) and redraws with the next seed, then with `, plain grey background` added (naming the ground can hold the head still, so it comes second). Look at the result either way. The add-on's makers recommend 0.8 to 1.0; sources and tests are in `docs/superpowers/research/2026-12-05-head-angle-edits-and-lora-sets.md`.

A clothes swap that takes the old outfit picture as a second reference copies that picture's face and hair too: use words only for the clothes, and a second reference only when it shows the same person. Before a turnaround is built from a body view, paint out anything long and hanging the design does not have (a cable past the collar): the side and back views copy it. Extra words after the angle trigger sentence are followed (a hair bun on the back view).

Checks after an edited set (each seen more than once on 2026-12-06): a looking-down head that barely tilts (the front already looks slightly down) is redrawn at 1.4; a three-quarter head that comes back as the front is redrawn as `front-left quarter view`, or at 1.1 with "The head is turned 45 degrees to the side so the far ear is hidden behind the face."; a mark inside the eye that "Surprised" drops, an accessory a side head loses, or skin an expression pales comes back when a "Keep ..." sentence names it (name it plainly: describing a look, such as tired eyes, overdoes it); a wrong eye colour is recoloured inside the eye band, not redrawn; a small unwanted object is painted out by hand, because asking the edit model to remove it damages the picture around it. If the kept front itself has a different haircut or face from the signature head, remake the front from the signature front with a clothes-only edit before drawing anything from it. Before that, tick the front against the design's `required` list and the portrait: a mark missing on the front (Mama Sato's ear piece) is copied into every panel, and agreement between panels will not show it. A mark can be added from the portrait by passing it as a second picture to the edit node (`image2`). A blotchy wall left behind a head is replaced with `ds.flatten_background`.

A long chain must wait for the server before each job: Watchtower restarts ComfyUI and Ollama on gpu-box every Sunday at 05:00 UTC, and a chain that does not wait fails through everything left in seconds.

## Natural shots

`python -m tools.design_studio scene SLUG "PLACE AND ACTION TAGS" --name NAME --place WALLPAPER.png` puts a character in a location doing something. This is the default recipe: no skeleton, a start from the empty location at 0.8 so the figure takes the room's light, and the turnaround as reference from 35% to 75% of the steps at 0.7. `--standing` keeps the old full-body recipe. Without `--place` it starts from nothing, for rooms with no wallpaper yet.

- **Check the start image first.** Use a wallpaper with nobody in it that shows the place the prompt names. Kaede's highway came out as an alley because her start image was an alley with a figure in it.
- **Check the design's negative against the action.** Rin's blocked "monitor" and "cable", Kaede's blocked "motorcycle". Take those out for that shot.
- **Keep hands simple.** Holding something works better than a two-object action: pours failed, holding a cup worked.

## ComfyUI add-ons

Restarting the `comfyui` container reinstalls ComfyUI's Python requirements, and this can upgrade packages. Restart only when the queue is empty, and test a render afterwards.

ComfyUI-Inpaint-CropAndStitch is installed at commit 6005efc02f7745649118edd89cdd084c2b9bd3ae (v3.0.20, GPLv3), nodes only, with no bundled test files. The pinned commit is in `PINNED_COMMIT` in its folder. It has not replaced `tools.fix_area` yet: compare them on a real fix first.


## Loops from a still (no GPU)

`python -m tools.loop_still STILL` turns one approved scene still into a seamless loop on the CPU: the neon breathes,
rain falls behind and in front of the character, splashes land and fog drifts, while her hair and coat stir a little
and her face moves only as a whole (specs `docs/superpowers/specs/2026-11-25-layered-loop-design.md`,
`2026-11-27-loop-idle-design.md`).

1. The cut-out is made the first time and saved as `<still>.matte.png` (BiRefNet; models and licences in
   `tools/loop_still/MODELS.md`). Fix it by hand if needed; it is never overwritten unless `--redo-matte`.
2. For hair and coat motion, make the masks once (needs the `loops` extra; points are fractions of width,height):
   `python -m tools.loop_still.regions STILL --hair X,Y --coat X,Y --face X,Y [--coat-not X,Y]`. Check the
   overlays at full size. Without masks she holds completely still.
3. Render: `python -m tools.loop_still STILL [--fog] [--rain steady] [--no-edge-tint] [--preset NAME]` (defaults are the owner's pick, preset B: heavy rain, breathing neon, edge glow). Output in
   `design-data/loops/<still>/<preset>/`: `master.mkv` (lossless), `loop.mp4`, `preview3x.mp4`, `poster.jpg`,
   `meta.json`. It exits 1 if a check fails (face changed, stretched art, visible seam, edge halo, or a hidden
   shorter repeat, or ripples drawn on her); the numbers are in `meta.json`. `--frames-only 6` writes a few PNGs
   for a quick look.
   Realism layers, all on by default (spec `2026-11-26-loop-realism-design.md`): `--ripples` (raindrops ripple the
   street below `--ground`, so painted reflections shimmer), `--bloom` (neon glows in the wet air), `--lit-rain`
   (rain glints near lights, fades in the dark), `--car` (one headlight sweep at 45% of the loop; needs lights and
   at least about 7.5 s), `--grain` (light film grain, never on the face). Each has a `--no-` form. `--mirror` adds
   a faint reflection for a street painted dry.
   Idle layers (spec `2026-11-27-loop-idle-design.md`); `--idle` and `--drift` are off by default since the owner
   found them "very wavy" (2026-11-27), `--wet` is on: `--idle` (she breathes, shifts her weight
   and sways her head; hair and coat tips trail on springs; her face moves only as a whole, checked by `face_rigid`),
   `--drift` (a slow camera drift from a depth map; Depth Anything V2 Small runs once and saves
   `<still>.depth.png`, which can be fixed by hand; without the model or the file the drift is skipped with a
   note), `--wet` (the lights wash over her, her highlights glint, drops fall from hair and coat tips). Each has a
   `--no-` form; `--still-character` turns the idle off.
4. Blinks turn on by themselves once `<still>.blink-half.png` and `<still>.blink-closed.png` exist (RGBA, eye area
   only, drawn with `tools/fix_area.py`).
5. Watch `preview3x.mp4` back to back before showing anyone: the loop should not be noticeable.
