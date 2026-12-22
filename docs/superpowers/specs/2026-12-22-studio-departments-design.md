# Studio departments: model-sheet keeper, part checkers, one-canvas sheets

Owner request (2026-12-22): sheets still differ between angles in hair and clothes; go "hardcore nitpick mode", install
what helps, consider narrower reviewers (hair, clothes), run it like a studio with employees, and decide whether the
Studio page needs a redo. Owner approved this design in chat ("yes yes. do what you must i trust you").

## Why (measured, 2026-12-22)

- The checkers mostly work: Continuity flagged 10 of 10 views the owner rejected; Model matched 19 of 22. The lead
  (me) matched the owner on 3 of the last 20 cards: I carded sheets the panel had flagged and patched them by hand.
- Studios do not rely on one whole-picture look. They keep a written list of every detail and its side (settei call-outs),
  and an omission checker (douga kensa) goes through it drawing by drawing; colour is measured against chips.
  Sources: docs/superpowers/research/2026-12-22-studio-departments.md.
- VLMs given many pictures at once miss about half of what they find in one matched crop at a time, and score near
  chance on a character's left and right. So: parts, one at a time, and sides decided by code.
- No generator is proven to keep one-sided details across five views; drawing all views on one canvas helps, a 3D
  proxy is the only route that guarantees it. Never mirror a view.

## Goals

1. Every sheet is checked item by item against a written list, part by part, before any card.
2. No card reaches the owner while a checker holds an identity or learned flag (the lead cannot overrule).
3. Sheets are drawn with all five views together, never mirrored.
4. The Staff room shows the studio as departments; each card shows the checklist grid.

Non-goals: per-scene checks (later), 3D proxy (only if the one-canvas test fails asymmetry), a Studio home redo.

## The parts

**Model-sheet keeper (inventory).** `design-data/<slug>/inventory/<state>.json`: rows
`{id, part, item, side, colour, from}`; `part` one of hair, face, top, bottom, feet, hands, accessory; `side` in the
character's own terms (`right`, `left`, `both`, `centre`); `colour` a hex sampled from the main reference or null;
`from` = "main reference" or "owner <date>". Drafted by a subagent from the main reference and design text, checked by
the lead, and every owner catch becomes a new row. Code (`tools/inventory.py`) turns a row into the expected look per
view: whether it can be seen and on which side of the image (front/tqf: character's left = image right;
back/tqb: character's left = image left; side views: which side faces the camera is read from the picture).

**Parts cutter.** `tools/parts.py` cuts each view into part crops at native pixels from the person box the measurer
already finds: head (hair+face), top, bottom, feet, by height bands tuned on kept sheets. A body-part parser
(See-through, Apache-2.0) is added only if bands miss parts on the test.

**Code checkers (measured, not opinion).**
- Side: for each inventory row with a colour and a side, find that colour in the head crop and report the image side
  of its centroid against the head's midline; compare with the expected side. Hidden where it should be hidden.
- Colour: CIEDE2000 between each part's dominant lit colour per view and the front/main reference; flag over a
  starting threshold of 6, calibrated on owner verdicts.
- Tags: the WD tagger (already installed) on each part crop; an item tagged in one view and absent in another where the
  inventory says it should show (or the reverse) is flagged.

**Part checkers (new employees).** Hair, Clothes, Accessories. Each gets only its part's crops, each paired with the
same part cut from the main reference, and answers one closed question per inventory row per view:
`present and matches` / `missing` / `different (say how)` / `extra` / `not visible from this angle`. They never decide
left and right; the brief states each row's expected image side for that view. Blind like the other panel members.

**Gate.** `tools.review build` publishes a card only when its panel file has no open identity or learned issue from
Continuity, Model or a part checker, and no code check fails; otherwise the card is held (listed for the lead, not
shown to the owner). A card that asks the owner to settle a contradiction is marked `question` and may pass.

**One-canvas sheets.** `tools/photo_first/sheet_canvas.py`: Qwen-Image-Edit 2511 with the turnaround-sheet LoRA
(Apache-2.0) draws front, tqf, side, tqb and back from the main reference in one image; the style pass runs once over
the whole sheet (denoise 0.25-0.35, one seed); views are cut apart for checking. No mirroring anywhere.

**Studio page.** Staff room grouped into departments (Design, Drawing, Checking, Colour and finishing, Direction),
new members included; each review card gains a checklist grid (inventory rows by view: tick, cross, dash for hidden).
Home stays as it is.

## Rollout and success

Rin first (three Redos), then Tadamori, Kenji, Mei, Ide, Akira. Success: on Rin's rejected v4/v5 views the new checks
catch the misses the owner and panel named (undercut side, missing pink, sleeve hardware, knee pads, socks, trouser
colour) before any card; the next Rin card is kept.
