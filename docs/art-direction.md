# Nightwire Art Direction

Owner-approved over the Phase 19a/19b review rounds (2026-10-28/29). Use this for every new image: new NPC designs, player portraits, scene art and future studio-track sheets.

## The look

- **Model:** NoobAI-XL v-pred 1.0, Smooth Booster v3 at 0.6, Euler, CFG 4.5, 28 steps, RescaleCFG 0.6, clip skip 2 (`COMFYUI_PROFILE=noobai`).
- **Style:** anime screenshot coloring, cel shading, thick outlines, neon lights with pink rim light and cyan backlight, high contrast, bloom, night. Prompt strings live in `narrator/image_prompt.py` (scenes and portraits) and `narrator/design_sheets.py` (model sheets).
- **Locations:** the in-game neon style as rendered. The owner loves all of round 1, including the candidates not picked; keep them in `design-data/<slug>/candidates/` as alternates.

## Characters

- **Tone:** mature, adult, serious, gritty dark cyberpunk society. Techwear, LED trim, tattoos, scars, piercings, dark makeup.
- **Portraits and expressions:** the neon scene look.
- **Turnarounds and colour guides:** the same drawn look under plain, even light on mid-grey (`CHARACTER_SHEET_STYLE`), so a sheet shows the same person in true colours. Neon lighting would record the wrong hair and outfit colours.
- **Rating:** `sensitive`, so suggestive is allowed. Every character prompt negates `nude, nipples, pussy, penis, sex, explicit, loli, shota, child, petite, flat chest, young, teenage, aged down, chibi, kawaii, moe, cute, big eyes, deformed`. **No nudity.**
- **Women,** including female-presenting androids:
  - **Proportions:** idol proportions, like a K-pop idol or Chun-Li: `mature female, slender, narrow waist, large breasts, long legs, toned, beautiful face, idol`.
  - **Negatives:** `wide hips, thick thighs, plump, chubby, gigantic breasts, huge breasts, curvy`.
  - **Clothes:** sexy, revealing cyberpunk fashion, such as plunging necklines, bodysuits, slits, midriff, fishnets and thigh boots.
- **Men** (owner, 2026-12-30):
  - **Proportions:** tall, lean idol-model figure, like a K-drama lead: `mature male, tall, slim, lean, long legs, broad shoulders, handsome, idol`.
  - **Exceptions:** Captain Ide, Daichi and Goro stay big (`muscular male, broad shoulders`); Old Hara stays old.
  - **Rollout:** redrawn one at a time as drafts in free time; the current art stays in use until the owner keeps the replacement card. Each man must stay easy to tell apart from the others.
- **Always clearly adult.** Elderly characters, and anyone written as 18–19, are styled gritty and are never sexualized.
- **Tag order:** hair → face and eyes → build and proportions → outfit → signature chrome last. Chrome names its side ("mechanical right arm, human left hand"), with a matching negative ("two mechanical arms").

## AI characters

AI characters default to logic over feeling and are still learning human emotion, though each can be further along than another. Their expression sheets use restrained panels (`AI_EXPRESSIONS` in `narrator/design_sheets.py`), not full human moods.

## New character portraits (in game, and new NPCs)

- **In-game portraits** (`server/portrait.py` through `narrator/image_prompt.py`) use bust framing. Lower-body tags are dropped and the portrait negative blocks full body. Player `presentation` gives 1girl, 1boy or 1other; a tsukumogami is an android.
- **New portraits must follow this guide.** Apply the same mature tone and, for women, the idol proportions above. Phase 19c will make portraits and scenes reuse each character's approved design record (`narrator/worlds/designs/<slug>.toml`: tags and seed) so a character looks the same everywhere.
- **For a new NPC:**
  1. Write `narrator/worlds/designs/<slug>.toml` from their world card, following the rules above.
  2. Run `python -m tools.design_studio candidates <slug>`, then `gallery`, and publish it (see `docs/design-studio-resume.md`).
  3. The owner picks; then run `approve` and `sheets`.
