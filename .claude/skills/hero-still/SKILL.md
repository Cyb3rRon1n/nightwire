---
name: hero-still
description: Make, check and card a Nightwire character hero still (photo → LoRA anime take → finish → review card). Use for any new or redone character still, before touching the GPU.
---

# Hero still recipe

Owner rules this follows: true to the character's kept library stills (the source of truth since 2026-12-01; the
sheets were redone to match them), no invented details, same house style for everyone, one card per shot (never
reuse a card folder name), gentle GPU. Run everything from the nightwire repo root.

## Character rules (2026-12-01)
- **No tattoos on anyone.** Every design has tattoo words in its negative; never add one back.
- **A detail that won't render the same way twice is dropped, not fought:** Yuki's and Kenji's mechanical eyes are
  gone (two plain eyes each). Other changes made to match the kept stills: Rei has tan skin, Saeko's arm is black
  chrome with a red wrist light, Jun's hair is slicked back into a low ponytail, Old Hara wears a green apron and only
  the monocle, Daichi's bomber is black. The design files and `design-data/bibles/<who>-decisions.md` hold the rest.
- **Character LoRAs (`nw_<who>`) were trained on the old sheets** and can bring back the old details: tattoos,
  mechanical eyes, Saeko's gold arm. Until they are retrained from the new sheets, check every take for them.
- **Sheets use the house drawing style:** Kaede's head angle in greyscale (`tools/poses/house_style.png`, weight
  0.4), the glossy Hachi/Kaede linework the owner picked. It's the default for `design_studio sheets --state`. A colour
  reference leaks its colours, even in "style transfer precise" mode, so keep it greyscale.

## 0. Before any GPU work
- `python -m tools.taste` (gallery likes and dislikes; read them).
- GPU idle? `ssh 192.168.10.41 nvidia-smi` — wait for its own jobs to finish. Every render goes through
  `tools/photo_first/gentle.py` (rests and the 74→62 °C cool-down).

## 1. Stage the shot
Add or copy a shot in `tools/photo_first/v11_hero.py`. **Never edit a shot that already has renders: add `<name>N`.**
- The photo prompt spells out every identity mark (glasses, stubble, undercut, which arm is chrome) and the
  wardrobe state's outfit. Nothing that isn't in the design (no coats, cigarettes or props it doesn't list).
- **Neutral or warm light on the face; coloured neon only behind the character.** A strong blue or magenta key
  light washed out Ide and Rin (2026-11-30): the face check ranked them as other people.
- Chest-up or closer for a face-led shot; hands empty unless the design holds something.

## 2. Photo and anime takes
`.venv/bin/python tools/photo_first/gentle.py tools/photo_first/v12_lora.py SHOT 0 nw_<who>.safetensors 0.8 5 6 7 8`
(0 = make three photos and keep the best: fewest pose problems, then the biggest face.)
Prefix `HOUSE=1` for the kept library look (on test, 2026-11-30): the photo is recoloured to the character's own kept
still, the approved medium-dark words and colour-wash negatives are added, and the kept still guides the style. Takes
end in `-house2.png`; card them with `--rough` and `--finished`. Without the recolouring, words alone change nothing.

## 3. Pick the take
`.venv/bin/python tools/photo_first/hero_card.py pick SHOT` scores every take (CCIP face rank against the 21-person
cast, required tags, hands, text) and prints the best one with its finish command. Then open the best take **at full
size beside the turnaround**: check the outfit, which arm, props, hands. Optional: `.venv/bin/python -m
tools.feature_check IMAGE --character WHO --state STATE` asks a local vision model yes/no for each identity mark
(Ollama qwen3-vl:4b; treat a "no" as a prompt to look).

## 4. Finish
Run the printed command (face pass at 0.6, tile 0.3, character LoRA). If the finish invents props near the hands,
use 0.45, or paste the rough's area back and run `tools/fix_area.py` on it (local fix, never a full re-render).

## 5. Card
`.venv/bin/python tools/photo_first/hero_card.py card SHOT TAKE --title ... --notes ... --own LIB.jpg --other LIB.jpg --other-label ...`
- **Refused when the finished face ranks closer to another character.** Redo the take; `--force REASON` only if
  the owner should see it anyway (the reason goes on the card).
- Pick library stills: the character's own kept still, plus a strong kept still of someone else (vary it).
- The notes say what was checked and what is still off. Plain words, no jargon.
- Then `.venv/bin/python -m tools.review build` and the printed rsync. Retire the card it replaces
  (`design-data/review/retired.txt`, one id per line).

## 6. After
`v6.v1.comfy_free()` runs at the end of each script; check the 4070 shows about 0.5 GB used. Lessons go into memory
(`nightwire_photo_first_recipe.md`).
