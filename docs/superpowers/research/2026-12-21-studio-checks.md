# Studio roles and automatic checks for character sheets (research, 2026-12-21)

Question: how real anime studios split checking between roles, and which automatic checks reliably catch character
inconsistency in generated anime images. Feeds docs/superpowers/specs/2026-12-21-studio-checks-design.md.

## Anime production roles (sources below)

- **Settei / character design**: designs redrawn so animators can reproduce them from any angle; art boards per time of
  day; art designs often include a character for scale (Sakugabooru, pre-production 3).
- **Sakkan (animation director)**: corrects key drawings and layouts, closer to a "drawing director"; the key animator
  cleans up the correction (Anime Corner; Sakugabooru).
- **Sou-sakkan (chief animation director)**: uniformity across the whole series and across the individual sakkan.
- **Colour designer (shikisai sekkei)**: show palette, per-character colour chart, a chart per scene state (day, night)
  with cut ranges; night palettes often made as a filter over the base chart, hand exceptions for close-ups; a colour
  inspector checks applied colours against the charts (ANN interview with colour designer Arisa Komatsu, 2024-11-15).
- **Art director / layout / director**: approved art boards are the background reference; one-off characters checked by
  the character designer and director when time allows.
- Retakes: a workflow state handled by the sakkan and production, not a separate role. Correction-sheet conventions and
  final-say details were not verified from sources.

## Automatic checks: published evidence

- WD14 EVA02-Large tagger v3: only an aggregate F1 0.477 is published; no per-tag numbers. Calibrate per tag on own data.
- deepghs CCIP: F1 0.94 on its own test set; known to fail on look-alike characters (ours: Kenji 0.11 vs Jun, under its
  0.18 threshold). Not used for sheets.
- No head-to-head of DINOv2/CLIP vs CCIP on anime found; a film paper fine-tunes DINOv2 for characters (arXiv 2509.12204).
- VLM yes/no on crops: question-based metrics (VQAScore, TIFA, DSG, L-VQAScore) correlate better with people than
  holistic scores, but yes/no answers can follow priors (STRESS-FG): use negative controls. No Qwen-VL crop study found.
- Panels: three models from different families beat one strong judge on text tasks (Verga et al. 2024, "Replacing
  Judges with Juries", arXiv 2404.18796). No image equivalent found.
- No published QA method for turnarounds/model sheets; nearest benchmarks: ViStoryBench (arXiv 2505.24862), AnimeAgent.

## Own measurements

- 2026-12-01: every CPU check AUC 0.47-0.67 against 336 owner verdicts (taste proxy). 2026-12-04: AnimeReID AUC 0.75 on
  35 kept-still cards, rank-only. 2026-12-07: VLM taste scores AUC 0.40 / 0.49.
- 2026-12-21 CCIP on Jun's sheets: rejected and liked sheets overlap (0.04-0.09).
- 2026-12-21 spike, 10 labelled Jun takes, CPU (deepghs detectors, EVA02 tagger at 1024 px):

| take | faces | facing away | looking back | full body | white shirt | blue shirt |
|---|---|---|---|---|---|---|
| word back r1-1 (head turned) | 1 (0.76) | 0.21 | 0.11 | 0.85 | 0.26 | 0.25 |
| word back 4 (profile, cropped) | 1 (0.80) | 0.13 | 0.37 | 0.01 | 0.21 | 0.00 |
| word back 7 (faces away, cropped) | 0 | 0.85 | 0.00 | 0.01 | 0.63 | 0.00 |
| pier back 33 (good) | 0 | 0.91 | 0.00 | 0.93 | 0.69 | 0.00 |
| pier back 31 (profile) | 1 (0.79) | 0.20 | 0.63 | 0.95 | 0.07 | 0.41 |
| pier tqb 31 (turned to camera) | 1 (0.87) | 0.02 | 0.77 | 0.96 | 0.12 | 0.15 |
| pier front 31 blue shirt | 1 | 0.00 | 0.00 | 0.90 | 0.03 | 0.84 |
| pier front 31 white shirt | 1 | 0.00 | 0.00 | 0.91 | 0.81 | 0.00 |
| word front 1 (full) | 1 | 0.00 | 0.00 | 0.85 | 0.03 | 0.72 |
| word tqf 3 (shin-cropped) | 1 | 0.00 | 0.00 | 0.01 | 0.02 | 0.87 |

Reading: face count separates back views perfectly here; "full body" separates cropped takes; colour tags separate
white from blue. The person box touching the bottom edge does not detect cropping. Ten cases from one character: a
start, not a calibration.

## Sources

- Sakugabooru blog, "The pre-production of anime 3: design work" (2017-07-21)
- Anime News Network, interview with colour designer Arisa Komatsu (2024-11-15)
- Anime Corner, "The different roles of animation directors in anime"
- Sakugabooru blog, KyoAni character designers and chief supervisors roundtable (2020-07-22; snippet only)
- SmilingWolf/wd-eva02-large-tagger-v3 model card; deepghs/ccip model card
- Verga et al. 2024, arXiv 2404.18796; ViStoryBench arXiv 2505.24862; arXiv 2509.12204

## Calibration 2026-12-22

`~/.cache/nightwire-qa/bin/python tools/sheet_check.py calibrate` against the shared store: 15 owner-kept views
(hachi-both-sheets-2: 10, jun-sheet-white: 5, i.e. 3 per view type), the rest not kept (redo/reject cards). Pier-recipe
cards = name contains "pier" plus hachi-both-sheets, hachi-both-sheets-2, hachi-pier-sheet, jun-sheet-white. Counts are
over the rows each check is judged on (same filter `may_hold` uses). No view type reaches the bar of 10 kept views, so
`tools/sheet_check_holds.json` is `{}`: every check is a flag only.

```
check         eligible kept  per view (front/tqf/side/tqb/back)  flags on kept  flags on not kept
full_body                15                           3/3/3/3/3              0                  0
face_away                 3                           0/0/0/0/3              0                  2
looking_back              3                           0/0/0/3/0              1                  9  (flag only)
gender                   15                           3/3/3/3/3              0                  0
shape                     0                           0/0/0/0/0              0                  0  (flag only: not measurable on card pictures)
height                   15                           3/3/3/3/3              0                  0
ears                     15                           3/3/3/3/3              0                  0
colour                   15                           3/3/3/3/3              4                 15
detail                   15                           3/3/3/3/3             15                 34
```

Reading: `shape` needs a start image, which card pictures lack, so it is never evaluated and can never hold (rows where
a check was not evaluated never count as clean). `looking_back` is a flag only. `colour` and `detail` flag kept views
too (detail on all 15, so its vocabulary is too strict to hold anything); `face_away` catches 2 not-kept views without
touching kept ones. `full_body`, `gender`, `height` and `ears` never fire in this set. Recalibrate when more sheets
are kept.

## First run on the 2026-12-21 sheets

`sheet_check.py check` on each character's five picked views (picks file `sheet-picks-2026-12-21.json`, QA venv, no
`--card`, output to /tmp, nothing written into design-data). The owner said all seven sheets "look good", so a flag was
expected to be a false alarm (see Captain Ide below). All checks are flags only today (holds file is `{}`), so nothing was held. `calibrate` also wrote
`tools/sheet_check_quiet.json` (`looking_back`, `colour`, `detail`: they flag owner-kept views), and those stay off the
card line; they still go into checks.json for the lead artist. A detail seen on any view counts as present.

| Character | Strip line |
|---|---|
| jun-arakawa | Model ok, colour ok, details 4/9 (5 unchecked) |
| rin-kageyama | Model ok, colour ok, details 7/10 (5 unchecked) |
| kenji-moro | Model ok, colour ok, details 4/7 (4 unchecked) |
| mei-lan | Model ok, colour ok, details 8/8 (4 unchecked) |
| captain-ide | Model flagged, colour ok, details 5/9 (8 unchecked); flagged: back shows a face |
| hoshikawa-tadamori | Model ok, colour ok, details 7/9 (5 unchecked) |
| akira-sendo | Model ok, colour ok, details 6/6 (5 unchecked) |

(each also ends "; all checks are flags only" while holds is empty.) Only one flag survives the quiet list: Captain
Ide's back view "shows a face". Not a false alarm: looking at the picked back view (sheet-captain-ide-work-back/51) the
head is turned, so his glasses and nose show in profile, a true catch (the owner later answered that card Redo). The
check still holds nothing yet; it has only 3 kept back views. Detail counts depend on the tagger's strict vocabulary: a rough number, not a verdict.

## First panel scores (2026-12-22)

`python -m tools.review agreement --panel`, scored against the owner's answers on the six Redo sheets, Rin's two
retakes and Hachi's expressions. Every reviewer is still under the 20-view bar, so nothing is dropped yet.

| Reviewer | Agreed with owner | Lead artist on the same views | Caught a miss of mine |
|---|---|---|---|
| Model | 9 of 11 | 5 of 11 | 4 |
| Continuity | 5 of 5 | 0 of 5 | 5 |
| Acting | 3 of 6 | 5 of 6 | 0 |
| Style | 0 of 5 | 0 of 5 | 0 |

- Continuity and Model earned their seats: they flagged what the owner later sent back (props, colour drift between
  views, a face in the back view, invented details) on cards I leaned Keep.
- Style passed both items the owner rejected (Rin's third sheet, Hachi's Trying-to-smile). It judged each picture
  against the pier artist, not against the other pictures of the same set. The gap the owner saw was *within* a set:
  one face rounder and softer than its siblings. Model's and Continuity's questions now ask for one head and face shape
  in every view and no props on a sheet; Style needs the same "same set, same hand" question before its next run.
- The lead artist matched the owner on 3 of the last 20 cards (511 of 602 overall): I leaned Keep on sheets whose small
  differences the owner now rules learned, not cosmetic. Until the recent number recovers, a sheet card goes out with
  the lean the panel's strictest reviewer supports, not mine alone.
- The Staff room (`/review/staff/`) shows these numbers per reviewer and marks anyone overruled more often than not.
