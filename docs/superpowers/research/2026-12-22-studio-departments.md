# Research: studio departments for cross-view consistency (2026-12-22)

Three research passes for the owner's "hardcore nitpick" request. Findings below are summaries; unverified claims are
marked as such in the source reports.

## How anime studios keep characters on model

- Checking is layered, not one supervisor: sakkan (animation director) corrects keys against the settei, sou-sakkan
  unifies faces across episodes, douga kensa (in-between checker) hunts dropped lines and missing details drawing by
  drawing, iro shitei / shiage kensa assign and inspect colours by number. Corrections go on overlay sheets, one
  colour per role. (Sakuga Blog design work; ANN ending-credits guides I and II; ANN interview with Karin Omura.)
- NAFCA animator exam instructions (primary): if a part is missing in one key, restore it from the settei; at hard
  angles always compare with the settei. Examples use leader-line call-outs and OK/NG drawings.
  https://nafca.jp/wp-content/uploads/2024/08/%E4%BD%9C%E7%94%BB%E6%B3%A8%E6%84%8F%E4%BA%8B%E9%A0%850928.pdf
- No published settei example annotating asymmetry was found; front/back flips swapping piercings is a known
  mistake class (pixiv 作画ミス, unconfirmed).
- Transferable: an inventory of every detail with the character's own side; a visibility matrix per view; an
  omission checker; colour measured against chips; every owner catch becomes a new inventory row.

## Tools for part-level comparison

- No off-the-shelf turnaround comparer exists. Build: part crops at native scale, code checks for colour and tags,
  then narrow VLM questions one part at a time.
- Candidates: See-through anime body parser (Apache-2.0; hair, face, top, bottom, legwear, footwear, handwear;
  https://github.com/shitagaki-lab/see-through), WD EVA02 tagger v3 (already used here), CIEDE2000 colour difference
  (~1 imperceptible, ~2 acceptable for photos; illustration threshold to calibrate), SAM 3 text prompts for named
  accessories (custom licence), Qwen3-VL 8B grounding as a cheap second proposer.
- VLM evidence (recent preprints, read through a summariser): packing many tiles into one call cut recall from 0.77
  to 0.47 (arXiv 2610.09313); best model 58% vs humans 98% on DiCoBench (2606.26602); open 7-8B models answer "no
  difference" wrongly 25-43% of the time (VDiff-Bench 2609.06245); left/right near chance for Qwen3-VL-8B
  (LR-Bench 2612.30357). So: Claude as judge, one part per question, sides decided by code.

## Drawing consistent turnarounds

- No benchmark shows any generator keeping one-sided details across five views from one picture.
- Cheapest first: Qwen-Image-Edit 2511 with the turnaround-sheet LoRA
  (https://huggingface.co/tarn59/character_turnaround_sheet_qwen_edit_2511, Apache-2.0), all views on one canvas;
  in-context / grid papers report better cross-panel identity (arXiv 2410.23775, 2504.11478).
- Most reliable: 3D proxy (multi-view images to a mesh, fix one-sided details once, render five angles, stylise on one
  canvas). Hunyuan3D-2mv licence excludes the EU/UK/South Korea and bars using outputs to improve other models;
  TRELLIS.2 is MIT but needs ~24 GB officially.
- Style pass: lower denoise (0.2-0.35), one seed and one reference for the whole sheet; colour fixed per masked region.
- Never mirror a view of an asymmetric character; turn off flip augmentation in LoRA training.
