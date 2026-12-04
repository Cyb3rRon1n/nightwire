# Character consistency: why sheets drift and what to test (2026-12-04)

Asked by the owner after rejecting redrawn Ryo and Tomo turnarounds twice ("they do not match there other sheets - body
proportions, face, arms, or key details"): research methods to solve this and the areas likely to have the same
problem, toward ~99% on-model. Research pass by a subagent, two rounds; V = checked on the fetched page, U = unverified.
Nothing here is built or tested yet.

## Causes (verified in our code)

1. **No sheet sees another sheet.** `tools/design_studio.py` `_one_state` draws turnaround, expressions, portrait, head
   angles, body views and props each from the same text and seed. Only the colour guide is cut from the turnaround.
   Each sheet re-imagines the character, so proportions, face and arms drift between them.
2. **One broad-shouldered skeleton for everyone** (found by the cast-refresh session): `tools/poses/turnaround_masculine.png`
   puts shoulders at about 30% of body height. The body views have no skeleton, so slim characters come out stocky in
   the turnaround only. OpenPose carries only joint positions, so the build follows the skeleton (V, ComfyUI docs).

## Areas with the same problem

| Area | Same cause? | Note |
|---|---|---|
| Turnarounds vs body views, portrait, expressions, head angles | Yes, both causes | Every rejection so far |
| New outfits (signature, per state) | Yes | Each outfit's sheets are drawn the same way |
| LoRA training sets | Inherits it | Sheets that disagree teach the LoRA a blurred character |
| Kept stills and scenes | Partly | LoRA + IPAdapter, but checked against sheets that may disagree |
| Group shots | Worse | Features bleed between characters |
| Video loops (Wan 2.2) | Drift over frames | Chaining clips makes it worse |
| Player-created characters | Yes | Same sheet pipeline (creator plan) |

## Ranked tests for the 4070

1. **Approve one master first, then draw everything from it; per-character skeleton.** One full-body front view per
   outfit, owner approves it (a portrait alone does not carry build or outfit). Build the turnaround skeleton from the
   master with DWPose, or from bible numbers (shoulder and hip width, head-to-body), and use pose strength about 0.5-0.7.
   No download. U (design), fixes both verified causes.
2. **Qwen-Image-Edit-2511 + Multiple-Angles LoRA from the master** (Nunchaku INT4 + 4-step Lightning LoRA). Apache 2.0
   (V, [model card](https://huggingface.co/Qwen/Qwen-Image-Edit-2511), [LoRA](https://huggingface.co/fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA)).
   About 26 s an edit and ~4 GB VRAM with offload on a 3060 12 GB (V, one source: [note](https://note.com/catap_art3d/n/n2f7a91c89f10?hl=en)).
   The Q4_K_M GGUF is ~14 GB: too big. Not shown on anime; the angle LoRA was trained on 3D renders and one user reports
   weak results from reference sheets (U). Pass mark: face and outfit match the master on 8 of 10 angles, 3 characters.
3. **Edit as layout, NoobAI repaint**: the new angle from 2, then NoobAI img2img at 0.4-0.55 with the character LoRA and
   pose ControlNet, then the CPU colour pass. Keeps the house look. U (design).
4. **Same-canvas sheet**: all views in one picture so they share one drawing pass, then crop, face pass per crop. No new
   model. Blog figures only (U).
5. **AAR-AnimeReID as the "same character?" score** (Apache 2.0, DINOv2-large; self-reported Hit@1 79.8% vs CCIP 59.3%,
   [card](https://huggingface.co/AARecords/AAR-AnimeReID)). Trained on franchise characters, weak on multi-character
   shots. Calibrate on the owner's verdicts before it filters anything. Runs without the GPU.
6. **Crop-then-ask judge**: Qwen3-VL 8B (fits 12 GB at Q4) asked closed questions on crops ("same hair length? yes or
   no") against the master's crops. No published test of small VLMs on hair length, handedness or prosthetic arms, so
   build ours from verdicts; keep only questions that score well. Small VLMs agree too readily (U).
7. **Group shots**: regional prompting with a LoRA per character, then a masked repaint per character (U on v-pred).
8. **Video loops**: always start from the same first frame (never chain clips), frame the face larger, check sampled frames
   with 5 (U, user report).

## Which holds identity best (NoobAI v-pred, U: no benchmark exists)
A per-character LoRA trained only on fully approved pictures, then IPAdapter noobIPAMARK1 at moderate weight for outfit
and colour, then shared attention last (no v-pred evidence; copies pose, which fights a turnaround). A quick LoRA from a
few early pictures locks in their flaws.

## Skip
MV-Adapter (Apache 2.0 but ~14 GB for SDXL, made for objects, no NoobAI evidence), StoryDiffusion/Consistory nodes (no
v-pred evidence, some modes need non-commercial insightface), AnimeAdapter (no code or weights), and the already ruled out
IPAdapter Plus, PuLID, InstantID, FLUX Kontext.

## On 99%
No source reports anything near 99% for anime generation in one pass; the best anime re-ID score is ~80% on its own
benchmark. 99% is reachable only for pictures SHOWN: draw from an approved master, draw several, let a calibrated check
drop misses, owner reviews the rest. Measure it as "off-model per 100 shown" from the owner's verdicts. For arm type and
handedness no automatic check is proven, so the owner stays the last gate there. Cost: GPU time on discarded drafts.

## Test 4 result: AAR-AnimeReID vs CCIP on the owner's verdicts (2026-12-04, CPU only)
Licence confirmed Apache-2.0 (card + LICENSE; base dinov2-with-registers-large Apache-2.0). Score = cosine similarity
of the still's person crop to that outfit's turnaround figures, portrait and body views.
- **Owner-judged kept-still cards (18 kept, 17 off-model):** AAR AUC 0.75 [0.57-0.90] vs CCIP 0.56 (paired gain +0.19,
  CI 0.07-0.33). "Own character minus best other character" margin: 0.83, but chosen after looking, so optimistic.
- **Not safe as a filter yet:** letting no off-model still through passes only 22-44% of the kept ones. Use it to sort a
  batch and flag the bottom, never to drop pictures unseen.
- **Sheets (24 kept, 5 fixed):** tie with CCIP (~0.84). Old gallery verdicts (pose and scene calls) carry no identity
  signal for either (0.40-0.53).
- **To make it a filter:** ~100+ owner-judged single-character stills with kept and off ones per character, then a
  per-character threshold checked on held-out stills.
- **Speed:** 2-4 s a still on the workstation CPU, references cached per outfit.

## Turnaround test (cast-refresh session, 2026-12-04, Ryo work and Tomo offduty)
- **Picture reference only** (kept body view as a second IPAdapter, weight 0.8, 0-0.6): carries jacket colours and jeans,
  not face, hair or build. Not enough on its own.
- **Narrowed skeleton** (0.8 below the neck): fixes the stocky build. Keep.
- **Same canvas** (test 4, simple form): the kept body view pasted into the first figure's place on the turnaround canvas,
  only side and back drawn (masked latent, pose ControlNet with the narrowed skeleton, heads 0.85, usual refine). Works:
  Ryo's side and back match hair, jacket, jeans, chain, bracelets and build. Open: the feminine skeleton's back figure
  carries face points (drew a front), shoe colours drift, lettering appeared on a jacket back.

## Test 2 result: Qwen-Image-Edit-2511 angles from the kept body view (2026-12-04)
- **Setup:** the Q4_K_M GGUF (12.8 GB) + Lightning 4-step + Multiple-Angles LoRA 0.9, all already on gpu-box; no install.
  80-120 s a picture on the 4070 (offloads), 160 s after a reload. Script: one-off in the session scratchpad.
- **Likeness: strong** for Ryo work, Tomo offduty, Rin signature. Hair, outfit details (patches, chain, stripes, tabs),
  build and handedness (Rin's cigarette stays in her left hand from the back) hold. The look stays close to the house style.
- **Side and back views are the useful output.** "front view" and "front-left quarter view" barely turn from the kept
  3/4 view, so they add nothing.
- **Small faults:** tiny lettering on a jeans pocket; sneaker logos copied from the master.
- **Versus the same-canvas method** (cast-refresh session): both keep identity. Same canvas stays inside the house
  pipeline (NoobAI, LoRA, refine); Qwen needs no skeleton and handles backs well but is a second model and slower.
  Cards: test--qwen-angles-<slug>, owner to judge.

## Next areas (researcher passes, 2026-12-04 evening; nothing tested)

### Expressions, head angles, portrait from the master
- No released method targets consistent anime expression sheets locally. AnimeAdapter (arXiv 2605.20237) is still
  unreleased; the CivArchive "Expressions Sheet" LoRA is Qwen Research License (non-commercial), photo-oriented. Skip both.
- **Test 1: Qwen-Image-Edit-2511 (our working setup), one expression per call** on the approved portrait or head crop:
  "Change only the facial expression to X (eyebrows, eyes, mouth). Keep face shape, hair, accessories, colours, line
  style and framing identical." One picture per expression, then assemble the grid (no grid in one pass). [I]
- **Test 2: same, on a head-and-shoulders crop** (a face filling the frame forces less guessing). [I]
- **Head angles:** the angles LoRA (`<sks> front-right quarter view elevated shot close-up` etc.) on the head crop.
- **Maybe later:** PixelSmile LoRA (Apache 2.0, expression intensity for 2511) is human-trained; anime adapter "coming
  soon" [V https://huggingface.co/PixelSmile/PixelSmile].
- **Risk:** a face-detail pass at character-LoRA strength may pull expressions back to neutral [I].
- **Gate:** AAR-AnimeReID (our test beat CCIP), thresholds per expression; untested under strong expressions.

### Group shots (adds to 2026-12-02-group-scenes-and-minimax-h3.md)
- **New: RS MultiCharacter Sampler + Detailer** (GPL-3.0, local use fine) packages the Dec 2 "compose, then repaint per
  character" idea: up to 10 regions with a LoRA per slot via native hooks, then a detailer re-renders each person's crop
  with only their prompt and LoRA (face SEGM, denoise ~0.25) [V https://github.com/raspie10032/ComfyUI_RS_MultiCharacter_Sampler].
  Says Illustrious/SDXL; v-pred unconfirmed; warns dense layouts mix attributes; check crop-to-character assignment.
- **Region Genie** (GPL-3.0) lists NoobAI-XL and regional LoRAs with SAM regions; warns of collage seams; author says GPU
  testing incomplete [aggregator page only].
- **Qwen 2511 multi-image:** the card claims better multi-person consistency [V]; one report of drift with 3 references
  at full CFG that was clean on Lightning 4-step at CFG 1 (our setup) [V, single user, HF discussion #30].
- **Expectation:** 2 characters reliable, 3-4 with the repaint pass, 5-6 unproven. Separate bodies, no crossing props,
  ~512 px width per character [I].
- **Ranked tests:** (1) RS sampler, 1 character first to check v-pred isn't broken, then 2, 3, 4; (2) add its detailer;
  (3) Qwen 2511 with two 3/4 body views + a scene prompt; (4) Region Genie if RS misassigns.

## Tests run 2026-12-04 night (cards test--qwen-faces-tomo-kashiwagi, test--qwen-group-rin-hachi, test--qwen-angles-hoshikawa-rei)
- **Expressions from the kept portrait (Qwen 2511, one call each, "change only the facial expression ... keep ...
  identical"):** all 5 keep Tomo's face, hair and eyes; the expressions are stronger and clearer than the text-drawn
  sheet. Head angles via the angles LoRA (close-up) hold too; looking down shifts the hair parting. ~80 s each.
  Minor: grey instead of white background on head angles, manga motion lines on angry.
- **Group shot (Qwen composes Rin + Hachi from both kept views, then each half repainted with its own NoobAI LoRA at
  0.45 through a feathered half mask):** no feature swap, both lit in the scene. The repaint adds design details (Hachi's
  robot joints) and moves the look toward the house style, but did not restore Hachi's missing crop top in take 1.
  ~100 s compose + ~65 s per repaint. Needs a person mask rather than halves once characters overlap.
- **Rei back view (same-canvas drops her fur coat on 3 seeds):** Qwen keeps the coat. Fallback confirmed for that case.
- **Not installed:** RS MultiCharacter (25k lines, changes daily, prebuilt CUDA kernels loaded via ctypes; can't be vetted).
- **Same-canvas status (cast-refresh session):** 9 of 10 characters match their kept view; Rei is the exception above.
- **Hard turnaround cases for same-canvas, via Qwen side + back views (cards test--qwen-angles-<slug>):** all five pass.
  Daichi and Goro: the mechanical arm stays on their right (viewer's right from behind). Kaede's knee-length ponytail and
  Shinji's long hair keep their length from behind. Old Hara keeps the hand-at-chin pose in profile. ~85 s a picture.
  So: same-canvas as the default, Qwen for one-sided cyberware, long hair from behind, unusual poses and long coats.
