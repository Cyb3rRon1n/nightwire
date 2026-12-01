# Research: Train practice runs (2026-12-01)

Owner idea: AI Lab "Train" runs for 30 or 60 minutes. A run either practises pictures or plays simulated game sessions, so issues are found before real players hit them. The owner approves every change, and the runtime uses no paid tokens. The spec follows after the cast refresh.

Two researcher passes. [V] marks what a source showed (often a snippet only). [I] marks inference. Items checked on our own box are marked as such.

## Verified on our box
- **ComfyUI** (`/comfy/mnt/ComfyUI/server.py` in the container):
  - `POST /interrupt` accepts `{"prompt_id": ...}`, so Train can stop only its own job.
  - `POST /queue` accepts `{"delete":[ids]}` or `{"clear":true}`.
  - `POST /free` takes `{"unload_models","free_memory"}`. It sets flags that apply after the current job, which suits a graceful pause.
- **Ollama:** version 0.40.19.
- **GPU box:** only the RTX 4070 (12 GB) is visible. It had about 10 GB in use during a ComfyUI render, so the narrator and ComfyUI can't share it. One GPU job at a time.

## Simulated players
- **[V] Prior work:**
  - RPGBench (arXiv 2502.00595): models tell good stories but keep mechanics poorly over long runs. Check mechanics in code.
  - MIMIC (2510.01635): persona traits give more diverse play.
  - TITAN (2509.22170): LLM QA agents found 4 new MMORPG bugs.
  - Text-game bug detection from player logs (2406.04482): logic, balance and memory lapses.
- **[V] Persona diversity:** flat role prompts give uncontrolled variation. See persona vectors (2609.08592) and the persona diversity limits study (2611.10508).
- **[I] Personas to use:** rules-lawyer, contradiction-prober, item or money abuser, setting-breaker or off-script player, passive or terse player, NPC interrogator, brand-new player.
  - Give each persona a fixed goal.
  - Use a seed per run, and a "don't repeat these actions" list, since small models repeat themselves.
  - Mix scripted turns (exact replays) with LLM player turns (novelty).
- **Measure ourselves:** whether a 3-4B player is varied enough. No source covers it.

## Judging
- **[V] Self-preference bias:** judges favour their own family, and rubrics don't remove it. The narrator is Qwen, so the judge must not be.
- **Stage 1, on the CPU:** MiniCheck (0.4-0.8B, arXiv 2404.10774). It scores about 74-75% balanced accuracy on LLM-AggreFact [V, vendor numbers].
  - It checks support, not contradiction. Feed earlier lines as the document and the new line as the claim. A low score means "flag", not "wrong" [I].
  - A DeBERTa MNLI model gives a true contradiction label on short pairs.
- **Stage 2, flagged items only:** an LLM judge such as gemma3:12b Q4 (fits 12 GB).
  - It must quote both lines, and code checks that the quotes exist.
  - There are no head-to-head numbers for small judges [V, gap].
- **Most checks are code:** referee JSON schema, state invariants (money, HP, items, location), NPC fact diffs, and world cards that never fired.

## Pictures
- **[V] CCIP (deepghs imgutils):** the anime identity check. It works on single-character images, and a lower difference means more alike. We already use it in `tools/image_gate.py`.
- **[I] WD14 tags:** a must-have and must-not-have gate for hair and clothing colour and extra items. It is weak on multi-character scenes.
- **[I] Best-of-N:** render 4-8, drop gate failures, then rank by CCIP plus taste. Ranking by CCIP alone breeds near-copies of the reference.
- **[V, weak] LoRA time:** roughly 15-40 min on a 4070. Measure before offering it as a run.

## Pause and resume
- **[V] Ollama:** a per-request `keep_alive` overrides the env var. `0` unloads the model; `ollama stop <model>` does the same.
- **[I] Units:** work in small atomic units (one render, one turn), with a JSONL log after each and a manifest of what remains. Resume skips finished units.
- **Stop sequence:** set the flag, delete Train's queued jobs, interrupt Train's running job, `/free`, Ollama `keep_alive 0`, then confirm with `/api/ps` and `nvidia-smi`.

## Coverage
- **[V]** There is no standard state-coverage metric for LLM games. Options are flow or transition coverage (2408.01623), intent and entity coverage (2503.05561), and semantic-category coverage (2508.20737).
- **[I] Our version:** tag each turn with location, NPCs met, referee fields used, cards fired and persona, then report the share of the grid that was hit.

## Learning over time
- **[I] Regression:** each kept or rejected card becomes a regression case (seed or script plus the expected check).
- **[I] Tracking:** record the pass rate per run, keyed by suite version and model hashes.
- **[I] Held-out set:** freeze a set that fixes never see.
- **[I] Judge audit:** the owner reviews a random 10% of judge verdicts.
- **[I] Preference data:** keep Like and Dislike verdicts as KTO data for a later fine-tune on the 3090.
- **[I] Session separation:** practice sessions are stored apart from real ones, so they never become lore cards.
- **[I] "Needs code" cards:** a queue file, a project skill (replay, failing test, fix, suite, mark done), and a SessionStart hook that prints how many fixes are waiting.

## Calibration: do our CPU image checks predict the owner's verdicts? (2026-12-01)
- **Data:** 336 image cards mapped to files (182 keep, 118 reject, 36 fix), and 268 of them scored with image_gate (CCIP, WD14, people, hands, text) plus design_check tags.
- **Boards excluded:** 50 rejects are grey-box boards, which inflate the pooled numbers, so they were left out.
- **Results without boards (68 reject vs 110 keep):**
  - Every check has an AUC of 0.47-0.67.
  - Face likeness: 0.66. Missing required tags: 0.67. Forbidden tags: 0.66.
  - "Any gate flag" scores 0.47 and wrongly flags 82 of 110 keeps.
  - Text detection fires on neon signs the owner keeps.
  - sheet_qa flagged 60% of the kept sheet sets.
- **Only safe auto-drop:** "more than 2 hands per head" (4 hits, all rejects, 0 false). It is too rare to matter.
- **Rank only:** face likeness and the tag counts.
- **Reject reasons (68 notes):** outfit drift 15, place mood 9, camera/story 8, pasted-in lighting 7, small marks 5, art style 5, pose/contact 5, scale 3, artifacts 3. Many rejects are relative ("before is good enough"), and no single-image check can predict those.
- **For Train pictures:** the checks rank candidates. The owner stays the filter, apart from the extra-hands drop.
- **New checks worth building:** a crop-then-ask outfit and mark comparison against the turnaround, contact and scale from pose keypoints against plate furniture, and a head touching the top edge.
- **Where the raw data was:** the session scratchpad (qa-calib/). It isn't kept.

## House drawing style and the outfit-drift check (2026-12-01, light researcher pass)
- **Style transfer:** InstantStyle (arXiv 2404.02733) puts style and colour in the same SDXL block (`up_blocks.0.attentions.1`) [V].
  - Block targeting can't separate drawing style from colour; only the reference or the prompt can [I].
  - Our IPAdapter_plus has "style transfer precise" (less style/composition bleed) [V, checked in the container]. Being tested.
  - Fallbacks:
    - greyscale reference (in use, weight 0.4)
    - a part-desaturated or palette-tinted reference
    - a small style LoRA trained on our own sheets with colours captioned (kohya, v-pred flags, about 1-2 h on 12 GB) [I]
- **Outfit drift:** there is no published anime clothing-consistency metric [V, absence]. A 2026 garment paper argues for VLM-based checks [V, snippet]. Cheap first version [I]:
  1. WD14 clothing and colour tags on render vs turnaround, diffed against must-have and must-not-have lists.
  2. A torso crop (imgutils detection) with dominant-colour clusters in Lab compared with the reference.
  3. Only flagged images go to a small VLM yes/no.
  - CLIP crop similarity is likely dominated by pose and identity, so skip it.
- **Tested 2026-12-01:** "style transfer precise" with end_at 0.7 and Kaede's full-colour reference still turned Nagi's black hair orange, as the research predicted. The greyscale reference (weight 0.4) stays the house style. Kenji's blue vest kept its colour under it.

## Models for Train (licence and fit pass, 2026-12-01)
- **Claim checker (CPU):** `lytang/MiniCheck-Flan-T5-Large`, 0.8B, MIT [V]. The DeBERTa/RoBERTa-Large variants are
  0.4B and MIT, if CPU latency is too high.
  - Bespoke-MiniCheck-7B is CC BY-NC and needs 15 GB on a GPU. Skip it.
  - Fallback: `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` (MIT, 0.4B, 512 tokens).
  - Measure CPU latency ourselves.
- **Judge (not Qwen):** `gemma4:12b`, about 8 GB on Ollama, Apache-2.0 per its HF card [V].
  - **Read the licence text before download.**
  - Fallbacks: `gemma3:12b` (8.2 GB, Gemma Terms) or `phi4:14b` (9.1 GB, MIT per recall).
  - `mistral-small` doesn't fit in 12 GB.
- **Player (3-4B):** `qwen3:4b` (2.5 GB, Apache-2.0) with thinking off. It keeps the player out of the judge's
  family. gemma3:4b writes better prose, but it would share the judge's family. Alternative: phi4-mini (MIT).
