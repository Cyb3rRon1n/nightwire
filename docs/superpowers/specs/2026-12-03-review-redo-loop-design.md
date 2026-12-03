# Review: the redo loop (before and after, my boxes, a fix tracker)

Approved: owner, 2026-12-03 ("i like all", on four ideas offered after the first per-picture fixes). Short design.

## Why

The owner now marks single pictures to fix. What comes back should be quick to judge ("did it fix what I said?"),
I should be able to point at spots I suspect, and the owner should see their notes being acted on without asking.

## Goals and decisions

1. **Before and after, keeps carried over.**
   - `design_studio sheets --state … --redo` copies the sheet it overwrites to `wardrobe/<state>/before/<sheet>.png`.
   - The character card puts "Before: <label>" right after a redrawn sheet while that picture's latest answer is
     still the fix, and the redrawn sheet's label carries the note ("redrawn for: …").
   - A redraw makes a new card id (as now). Pictures the owner kept on the previous card of the same character, whose
     files haven't changed since, come pre-answered Keep (`extra.carried`), so the card opens one at a time on the
     first picture still to answer. Nothing is saved until the owner acts.
2. **Size check across sheets: not built.** Prototyped on 63 outfit sets: heads-tall (turnaround vs body views) and
   chest width per head both put the flagged Ryo and Tomo sheets inside the range of approved ones. A check that
   can't separate them would only add noise. Ruling recorded; a vision-model judge stays a research idea (ask first).
3. **My suggested boxes.** `opinions.json` entries may carry `boxes: [{url, x, y, w, h, note}]` (fractions, like the
   owner's marks). One at a time, they show dashed with "Use" (becomes the owner's own fix box with that note) and ✕
   (hidden on this device). Side by side, a picture's caption says how many spots I marked.
4. **Fix tracker on the studio home.** The build writes `review/fixes.json`: every per-picture fix or reject on a
   saved card, with the card title, picture label, note, thumbnail and the source file's time. The home page gets a
   **Fixes** menu entry and panel: waiting for a redraw, redrawn (check the new card), or done (a newer answer kept
   that picture), worked out live from the verdicts.

## Anti-goals

- A carried Keep counts as the owner's answer before they act on the new card.
- "Before" sheets leak into references, LoRA sets or the sheet checks (they live in their own `before/` folder).

## Left to the builder

Styling, wording of chips, how many fixes the panel lists.
