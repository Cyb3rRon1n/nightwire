# Research department, round 1 (2026-12-26)

Scope: model-sheet consistency, reviewer noise, line weight, three-quarter turn. A researcher subagent wrote the
proposals below; the lead added the verdict. Nothing is adopted until one test card beats the v13 / pier baseline.

| # | Proposal | Pain point | Verdict |
|---|---|---|---|
| 1 | Freeze verdicts on unchanged views (cache by picture hash); calibration set with planted defects | reviewer noise | **Build next** (gate office). Their estimate: about a 63% chance per full rerun of one false 2-of-3 hold across 35 cells |
| 2 | Prop sheet per item + yes/no checklist with the reference crop beside the view crop | accessory drift, noise | Trial on Ide's head set (inventory rows already exist) |
| 3 | Reference-guided masked repaint (Qwen-Edit-2511 + crop-and-stitch, then low-denoise LoRA pass) instead of hand patches | pasted-looking fixes | Trial on the next accessory fix, A/B against the hand patch |
| 4 | Geometry-driven three-quarter views (Multiple-Angles LoRA, or 45 deg mannequin depth + NoobAI depth ControlNet) + automatic turn gate | barely turned tqf | Turn gate: build (cheap). Depth route: trial when a tqf fails on turn |
| 5 | Chief correction pass: one merged red-mark correction list per round; locked colour chart; order shape -> colour -> finish | drift, late changes | Lead already merges holds; adopt the fixed order and the red-mark overlay |
| 6 | Line and light as a separate finishing step (line-weight slider LoRA, render large + downscale, rim as composite) | heavy lines | Trial at the next character's finish (licences not checked yet) |
| 7 | See-through layer decomposition for part masks | part transplants | Park (licence not stated, 10-16 GB) |
| 8 | Second model family on flipping items instead of more sittings | noise | Park until 1 and 2 are measured |

Skip list: Qwen-Image 2.1 (research-only licence, reported), VNCCS (no licence/VRAM statement, uses 2.1), Anima
(non-commercial), image-to-3D turnarounds (lose fine accessories).

Caveats from the researcher: studio-process sources are thin (a community wiki, one feature article); no study on
repeat reliability of image-judge panels; nothing was run on our 12 GB box. NoobAI terms (Fair AI Public License
1.0-SD) were not read; check before anything is sold.

Sources: arXiv 2605.29800 (correlated judge errors), 2610.00666 (VisionQ), 2606.27226 (BinEval); Sakugabooru
pre-production design article (2017-07-21); animeanime.jp 2022-02-21 correction-pass article; Agency for Cultural
Affairs anime seminar 2025 course 6; fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA; Eugeoter/noob-sdxl-controlnet-depth;
lquesada/ComfyUI-Inpaint-CropAndStitch (GPL-3.0); shitagaki-lab/see-through.
