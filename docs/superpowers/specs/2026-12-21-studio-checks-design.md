# Studio roles and measured checkers for character sheets (design, 2026-12-21)

## Intent

Owner, 2026-12-21: "make it like a anime studio production method of going through phases or panel of judges and
reviewers, all set to watch and correct specific areas", then "take your time to research and plan it out throughly as
you are the lead animator/artist/etc. I trust your judgement." Earlier the same day: "keep improving and finding methods
to help increase accuracy and consistency for better results."

Why: the owner keeps catching mistakes that a measurement could catch before a card reaches them. On Jun's sheet alone
that day: legs cropped on some views, a back view whose head turned to the camera, a shirt the wrong colour, a chain on
one view and not another. Each costs the owner a review round. Taste (style, likeness, mood) is not the problem these
checks solve; the owner and the lead artist keep that.

## What real studios do (research, docs/superpowers/research/2026-12-21-studio-checks.md)

- One locked spec per character (settei) that everyone draws from; here: the main reference + design toml.
- The animation director (sakkan) corrects drawings against the model sheet, drawing over them; the chief animation
  director (sou-sakkan) keeps all shots uniform with each other.
- The colour designer (shikisai sekkei) sets a colour chart per character and per lighting state (night palettes are a
  filter over the base chart); a colour checker enforces it.
- Retake is a status work goes back into. The director has the final say.

## Measured evidence

- AI taste judges: tested three times, at chance (VLM 1-10 scores AUC 0.40/0.49 on 60 owner verdicts, 2026-12-07; anime
  aesthetic/realism scorers inverted, 2026-12-01; CCIP likeness put Kenji under its own same-character threshold against
  Jun, 2026-12-21). Every CPU check calibrated 2026-12-01 had AUC 0.47-0.67 against owner verdicts as a taste proxy.
- AnimeReID likeness: AUC 0.75 on 35 kept-still cards (2026-12-04), rank-only.
- Spike 2026-12-21 on Jun's own takes (10 known cases), deepghs detectors + EVA02 tagger on CPU:
  - back view faces away: face detector found 0 faces on both good backs and 1 face (0.76-0.87) on all four turned-head
    takes; tagger "facing away" 0.85-0.91 good vs 0.02-0.21 bad.
  - shirt colour: "white shirt" 0.81 / "blue shirt" 0.00 on the white take; 0.03 / 0.84 on the blue take.
  - full body: tagger "full body" 0.85-0.96 on full figures, 0.01 on the shin-cropped takes. The person box reaching
    the bottom edge does not tell (it did on cropped takes too).
- Panels of different model families beat one judge for text (Verga et al. 2024, PoLL); nothing comparable for images.

## Approaches

A. **Studio roles with measured checkers (chosen).** Fixed phases; each checker role is a measurement or a narrow tag
   check, calibrated on the owner's past verdicts before it may hold a take back. The lead artist is the animation
   director (picks, fixes, side-by-side at full size), the owner the director.
B. Panel of AI reviewers voting per area. Rejected: taste judging measured at chance three times; slow and costly. Kept
   as a later, separately calibrated second opinion on the NUC (memory: nightwire_nuc_reviewer).
C. Keep as is. Rejected: the owner keeps catching measurable mistakes.

Owner delegated the choice; A is the lead artist's call.

## Goals

1. Phases with names a reader of the pipeline doc recognises, each with an owner (person or check) and an exit test.
2. Three checkers for character sheet views, run on every take before picking and on every view on a sheet card:
   - **Model check** (sakkan's measurable part): full body in frame; figure height within a tolerance across the five
     views; back and three-quarter-back views show no face; the tagger's 1girl/1boy matches the design, and the
     person box's width-to-height ratio stays near the start image's (a squashed start image turned Ide into a thin
     woman with a bob on 2026-12-21; both numbers would have caught it); no animal ears unless the design has them.
   - **Colour check** (colour checker): for each colour word in the outfit's tags and the character's hair/skin, the
     tagger's score for that colour tag is above its floor on views where the part is visible, and contradicting colour
     tags (a "blue shirt" when the design says white) stay under their ceiling.
   - **Detail check** (sou-sakkan's measurable part): required details per outfit (existing `required_for` /
     `judge_tags`) present on every view where they can be seen; small details marked unchecked, not passed.
3. Results on the card per picture (existing `checks.json` hook) and a one-line strip in my lean ("Model ok, colour ok,
   details 11/12; flagged: tqb shows a face").
4. Calibration first: each check is scored against the owner's past sheet verdicts (about 40 per-view verdicts and 100
   card verdicts in the store, plus the labelled Jun takes). A check may hold a take back (keep it off the card) only if
   it never flagged an owner-kept view in that set; otherwise it flags only. Numbers written into the research doc.
5. Blind second reviewer (owner 2026-12-21: "should there be use of subagents per reviewer/checker to stay
   impartial?"). The measurement checkers need no separate agent: they are programs and cannot be argued into a yes.
   The judgement step can: the lead artist made the takes, and his leans ran 93% overall but 11/20 recently, too
   generous to new methods (memory: feedback_lean_calibration). So every sheet card also gets a fresh subagent that sees
   only the views, the main reference and the design toml, never the lead artist's lean, notes or method. It answers per
   view: same face, hair, clothes and colours as the reference (yes/no + what differs), anything wrong or missing, and
   whether one-sided details sit on the correct side for that view (Ide's armband is on his left arm, so a right side view
   must not show it; the edit model put it on the near arm, 2026-12-21). Its
   lean is stored beside the lead artist's (opinions.json) and the card line says where they disagree. Scored against
   owner verdicts with `tools.review agreement` like the lead artist's; dropped if it neither agrees more often nor
   catches misses the lead artist made. Same-family limit: a Claude subagent shares the lead artist's blind spots; a
   different model family (NUC) is the more independent juror later, once it passes the same calibration.
6. Retake routing: a Redo with boxes goes back to the phase the box belongs to (pose, drawing, colour, detail) and the
   card says which phase redid it.

## Non-goals

- AI judges of taste, style or likeness. Likeness ranking (AnimeReID) may be added later as rank-only.
- Region colour palettes with segmentation (studio colour chips). Later, after the tag check proves itself; colour chips
  per lighting state (day/night as a filter) belong to scene work, not sheets.
- Stills and scenes. Sheets first; the existing image_gate already covers stills.
- Deleting anything. Held-back takes stay on disk with their reasons.

## Anti-goals (would make this a failure even if it works)

- A check that quietly keeps away takes the owner would have kept.
- Cards that read like a test report. The owner reads one short line; details stay behind the picture.
- More review rounds for the owner, not fewer.

## Constraints

- CPU only for checks (the 4070 renders); the QA venv `~/.cache/nightwire-qa` has dghs-imgutils + onnxruntime.
- Fits the existing review registry: `checks.json` per card folder, `producers.py` already reads it.
- The owner reads on a phone; plain words on cards.
- GPU etiquette unchanged; no new downloads beyond imgutils models already cached (deepghs face/person/head, EVA02).
- Full pytest before commits; no AI trailers.

## Phases (the pipeline doc's steps, with studio roles)

| Phase | Studio role | Who | Exit test |
|---|---|---|---|
| 1 Main reference | director's casting | owner | Keep on a pick card |
| 2 Design | character designer (settei) | lead artist | design words match the reference at neutral light: clothes, skin, hair colours; identity questions to the owner |
| 3 Poses | layout | edit model | five views from the reference |
| 4 Drawing | key animation in house style | pier recipe from the poses | takes exist |
| 5 Checks | model, colour, detail checkers | automatic | per take: pass / flag / hold |
| 6 Correction | animation director | lead artist | best take per view at full size beside reference + pier; local fixes; checks re-run |
| 6b Review panel | layout, model, colour, continuity, acting, style checkers | one blind subagent each (see Review panel) | per-view answers; identity/learned issues hold the take |
| 7 Sheet card | director | owner | Keep / Fix / Redo |
| 8 Retake | status | back to the phase the box names | new card says what changed |
| 9 Install, retrain, old-vs-new, stills | as in docs/character-pipeline.md steps 7-10 | | |

## Review panel (owner 2026-12-21: "a very well planned or thoroughly planned process to help eliminate this small
## margin of error ... agents that thoroughly review specific things as the production process moves")

The single blind second reviewer (goal 5) becomes a panel. Each reviewer is a fresh subagent with one narrow brief and
only the inputs that brief needs; none sees the lead artist's lean, notes or method, or another reviewer's answer.
Each answers per view in a fixed form (`{view: {"ok": bool, "issues": [{"what", "where", "severity": "identity" |
"learned" | "cosmetic"}]}}`), so answers can be scored against owner verdicts with `tools.review agreement`.
Severity follows the owner's rule of 2026-12-21: only `identity` (who the character is) and `learned` (would teach the
character model something wrong) hold a take back; `cosmetic` (light-dependent colour, embroidery, which hand) is listed
on the card at most.

| Reviewer | Studio role | Gate | Sees | Asks |
|---|---|---|---|---|
| Layout | layout checker | after phase 3 (poses), before any drawing | the five pose images, the main reference | full body head to toe, one figure, right view angle, start image portrait 2:3, same height |
| Model | sakkan (model sheet) | after phase 4 | takes, main reference, design `identity`/`required` | same face, age, gender, build, hair shape as the reference; nothing grown or lost |
| Colour | colour checker | after phase 4 | takes, design colour words (true colours, phase 2) | each named colour present at neutral reading, no forbidden colour (white shirt not blue) |
| Continuity | detail / settei checker | after phase 4 and again after phase 6 fixes | takes, the locked-details list, which side each one-sided detail is on | every locked detail in every view where it should show, on the correct side; no invented extras (text, lights, props) |
| Acting | expression checker (new, docs/character-expressions.md) | expression sheets and stills | panels, the character's expression set and `never` list | each panel matches its named expression and the character's tell; no `never` face |
| Style | animation director's eye | after phase 6 | finished views, the pier picture, one kept sheet | same line weight, shading and light as the pier artist |

Measured checks (goal 1-2) run first and their numbers go to the reviewers as facts, so an agent never argues with a
measurement. Where a reviewer and a measurement disagree, the card says so. A reviewer that, after 20 owner verdicts,
neither agrees with the owner more often than the lead artist nor catches a miss of his, is dropped. The NUC's Qwen3-VL
answers the Model and Continuity briefs as a different-family juror once it passes the same bar.

Today's slips (2026-12-21) and who would have caught them: squashed start images (Layout: aspect), Ide and Akira drawn
as girls (Model: gender/age; measured 1girl tag), Tadamori young with a sword and flames (Model; Continuity: invented
props), Rin's streak cyan not pink (Colour), Mei's gold earrings (Colour/Continuity), garbled sleeve text and Akira's
boot lights (Continuity: invented extras), red soles on one view (Continuity), the armband side (Continuity: sides),
Kenji's long bangs (Model: hair shape). Each one is a test case for the reviewer that owns it.

## Decisions (lead artist's calls)

- One tool, `tools/sheet_check.py`, beside `tools/design_check.py` and reusing its tag helpers; run in the QA venv.
- Thresholds start from the Jun spike and are fixed by the calibration run, not by hand.
- Visibility: colour and detail checks skip views where the part cannot show (back views skip face and shirt-front
  words); a small per-view skip list in the tool, not per character.
- The check runs automatically in the card scripts for sheets; holding back is on only for checks that passed
  calibration.

## Settled after the builder check (lead artist's calls)

1. **Where it runs, what "hold" means.** A standalone CLI, `tools/sheet_check.py TAKE... [--design SLUG:OUTFIT]
   [--card DIR]`, run in the QA venv. Takes live where the renders put them
   (`tools/photo_first/out/v13-pier/<variant>/sheet-<who>-<outfit>-<view>/<seed>-....png`; the view is read from the
   folder name). It writes `checks.json` beside the takes ({file: {"notes": [...], "numbers": {...}, "held": bool}})
   and, with `--card`, the same per picture into the card folder for the existing hook. "Hold" only narrows what the
   lead artist picks from: held takes stay on disk, listed with reasons. When every take of a view is held, it says
   "no passing take" and the lead artist queues more seeds by hand; the tool never drives the GPU.
2. **Detail list.** Required details (`required_for`) plus the outfit's own tags, both cleaned of weights; only words
   in the tagger's vocabulary are checked, the rest listed as unchecked (Jun's "thick gold chain necklace" reaches the
   tagger as "chain necklace" / "gold chain" through a small synonym table; unmatched words stay unchecked). No design
   schema change now; a per-outfit `details` field is a later option if the outfit tags prove too loose. The card line
   counts only checked details ("details 9/10, 3 unchecked").
3. **Retake phase.** The lead artist assigns the phase when reading the owner's boxes (pose, drawing, colour, detail)
   and the next card's first line names it ("redone in Colour: shirt now white"). No review-page change, no state
   machine.
4. **Calibration rules.** A check may hold only with at least 10 owner-kept views of that view type in the
   calibration set and zero flags on them. Views on a whole-card Keep count as kept unless the owner boxed them; boxed
   views are left out. Model checks (face count, full body, height) use every style, since they do not depend on it;
   colour checks use pier-recipe views only. The face rule applies to back views only; three-quarter-back views get the
   "looking back" tag as a flag, never a hold (a cheek may show). If no check reaches the bar in the first build,
   everything is a flag, and the card says so.
5. **NUC juror (owner 2026-12-21: "if the nuc can be used. it has good hardware").** The NUC's Ollama gets Qwen3-VL
   30B-A3B (Apache-2.0, a different model family from the lead artist), next to the 4B that failed taste scoring. It
   joins the blind second reviewer as the different-family juror on the same narrow per-view questions, with negative
   controls (a view of another character, a recoloured view), and counts only after the same calibration. The NUC also
   runs the CPU checks when the workstation is busy.

## Left to the builder

- Exact tolerance for figure height across views (start: person-box height within 8% of the median).
- How to read colour words out of tags (a fixed colour vocabulary like design_check's COLOURS).
- Calibration script shape and where its numbers are printed.
