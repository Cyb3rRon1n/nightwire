# Head-angle edits and LoRA training sets: what outside sources say (2026-12-05)

Two read-only research passes (researcher subagent), run while the GPU drew sheets. Official guidance is thin on both
topics; each claim is marked official or community. Reddit and Civitai threads were not reachable, so "not found" means
not seen. Tests of the findings are at the end.

## 1. Qwen-Image-Edit-2511 with the Multiple-Angles add-on
- **Strength 0.8 to 1.0, start at 0.9** (official: https://huggingface.co/fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA).
  We had been running 1.2 to 1.8 for looking up and down.
- **Closed vocabulary, 96 combinations** (official, same card): 8 views (front, front-right quarter, right side,
  back-right quarter, back, back-left quarter, left side, front-left quarter) x 4 elevations (low-angle shot -30,
  eye-level shot 0, elevated shot 30, high-angle shot 60) x 3 distances (close-up, medium shot, wide shot).
- **Keep to the exact phrase** (card; community notes https://scrapbox.io/work4ai/Qwen-Image-Edit-2511-Multiple-Angles-LoRA).
  No source says how much free text may follow it.
- **Left and right are not defined** anywhere (card maps 90 to "right side view", 270 to "left side view", nothing on
  viewer versus subject). No bug report or fix found. Mirroring the output is the only workaround, and it is wrong for
  asymmetric characters.
- **Several input pictures are supported** by the base model (official: https://huggingface.co/Qwen/Qwen-Image-Edit-2511,
  https://docs.comfy.org/tutorials/image/qwen/qwen-image-edit-2511); the ComfyUI wiring and "image 1 / image 2" wording
  were not verified. One community note says a second reference rarely works together with the angle add-on.
- **Without the Lightning add-on** (40 steps, CFG 4) is the documented alternative (ComfyUI template's "turbo off").
  Nobody has tested it for angle reliability. Not tried here: ten times the GPU time.
- No newer angle tool for 2511 found; nothing anime-specific.

## 2. Character LoRA sets on NoobAI-XL v-pred
- No official source covers character-LoRA dataset composition or NoobAI v-pred LoRA settings
  (kohya docs give only `--v_parameterization`; the model card has no LoRA guidance).
- **Close-ups about a third, body pictures two thirds** (community:
  https://civarchive.com/articles/31467/dataset-prep-for-character-loras-how-the-0-33-identity-ratio-actually-works).
  A mostly-face set keeps the face and loses build, outfit and pose. Our sets are 60 to 83% close-ups.
- **A model sheet cut into pieces is "one lighting setup, one background, one camera, one moment"** and gave a weak LoRA
  (community anecdote: https://civarchive.com/articles/33606/four-things-i-got-wrong-training-my-first-character-lora).
  Same post: whatever never varies binds to the trigger whatever the caption says; padding crops with white bars baked
  the bars in.
- **Captions hold what should be changeable** (community, Illustrious:
  https://civarchive.com/models/850658/illustrious-lora-training-guide). Outfit bleed between outfits shown in identical
  poses is reported and unresolved (https://huggingface.co/hollowstrawberry/stable-diffusion-guide/discussions/7).
- **Settings:** 30 to 60 images, 1,000 to 1,500 steps and rank 4 to 16 are the community ranges; ours sit inside them.
  Disputed: zero terminal SNR on or off (https://civarchive.com/models/916326/anynoobaifor-lora-training says off, for a
  modified epsilon model), min-SNR gamma 1 versus 5 (https://rentry.co/yahbgtr), alpha at 0.25 to 0.5 of rank.
- Nothing sourced on flip for asymmetric characters (we do not flip), on near-duplicate handling, or on objective
  overfit checks.

## Tests of the findings (2026-12-06)
- **From below, exact phrase only, strength 1.0** (Tomo, Wataru, Daichi: the three that would not look up): all three
  turn clearly and keep face, hair and clothes. The sentence we appended ("Same character, same face... head and
  shoulders...") was holding the head still. Adopted for from-below (commit 4debd36).
- **"medium shot"** draws a whole invented figure from below: not for head sheets.
- **From above, exact phrase only, strength 1.0:** Shinji still a copy; Captain Ide and Daichi become a steep bird's-eye
  view with the face half hidden. Not adopted; from-above keeps its sentence at 1.2. "elevated shot" (30 degrees) is the
  untested middle.
- **The copy measure (`nearly_same`) called two of the three good from-below heads copies**: a gentle chin-up changes few
  pixels. It no longer triggers a stronger redraw for from-below; the full-size look decides.
- **LoRA:** `lora_train.sh` takes `FACE_REPEATS` (close-ups at fewer repeats than body pictures; unset = unchanged).
  Kenji's existing set is 35 close-ups to 7 body pictures. Plan: first retrain run two ways, compared on the same
  prompts and seeds with `lora_ab.py`.
