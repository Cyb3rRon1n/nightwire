# Review: an answer per picture, and boxes on the problem spot

Approved approach: B (owner, 2026-12-03). Short design.

## Why

Today the owner gives one answer per review card. A character card holds three portraits and about fifteen
sheets, so one bad panel ("chest too big", "arms too bulky") sends the whole card back, and the note has to say
in words where the problem is. The owner wants to answer each picture on its own, and to point at the spot that
needs fixing with a note saying what is wrong.

## Goals

- In the big viewer, every picture on a card (its own files and its compare sheets) gets Keep, Needs a fix or
  Reject, and a note.
- On a picture marked Needs a fix, the owner can drag one or more boxes over problem spots, each with its own
  short note.
- "Keep the rest" answers every picture left without an answer with Keep and saves the card.
- I can read every fix as: source file, box in that file's pixels, and note. My area-fix tool
  (`tools/fix_area.py --shape`) and the LoRA training-set builder (`tools/photo_first/lora_data.py`, which skips
  marked panels) use these directly.

## Non-goals

- My own suggested boxes, drawn dashed for the owner to keep or delete. Left for later.
- Splitting cards into one card per picture.
- Freehand or polygon outlines. Boxes only.

## Anti-goals

- Anything that reads a card's answer today breaks or changes meaning. Today's readers include the sheet and
  character gates, `kept_stills`, `taste`, shorts and lore.
- A half-answered card counts as done, or a draft gets lost when the page reloads.

## Approaches considered

- A: an answer per picture, with no boxes. The note has to describe where the problem is.
- **B: A plus boxes (picked).** The boxes feed the area fix and the training-set filter with no guessing.
- C: one card per picture. This means no page change, but about 21 cards per character and no side-by-side view.

## Design

**What gets saved:** the card's record in the existing verdict store (`/designs/api/images/<card id>`) gains a
`parts` field:

```
{"verdict": "fix", "note": "2 pictures need a fix",
 "parts": {"<picture url>": {"verdict": "keep"|"fix"|"reject", "note": "...",
                             "marks": [{"x": .41, "y": .12, "w": .10, "h": .08, "note": "chest too big"}]}}}
```

- Box positions are stored as fractions of the picture (0–1). The page shows resized JPEGs (2048 px at most), so
  fractions map back to the full-size PNG at any size.
- `parts` without a `verdict` is a draft. It is saved as the owner goes, so a reload loses nothing, but the card
  does not count as done.
- When the card is saved, its `verdict` comes from its parts:
  - every picture keep: keep;
  - every picture reject: reject;
  - any other mix: fix.

  The fix note is generated ("2 of 18 pictures need a fix"), so every existing reader keeps working unchanged.
- The server checks every incoming record:
  - `parts` holds at most 64 pictures;
  - each picture's answer is one of the three allowed;
  - each picture has at most 20 boxes, and each box lies inside the picture;
  - notes are no longer than the current limits;
  - a fix needs either its own note or at least one box with a note.

**The viewer:**

- Under the picture, a row reads: Keep · Needs a fix · Reject for *this picture*.
- K, F and R now act on the picture on screen. Shift+K is Keep the rest.
- When Needs a fix is chosen, the picture switches to marking: drag to draw a numbered box, type its note, press
  Enter. Clicking a box edits or deletes it. Pointer events make this work by mouse or touch. Click-to-zoom is off
  while marking.
- The thumbnail strip shows each picture's answer as ✓ (keep), ! (fix) or ✗ (reject). The footer counts them
  ("6 keep · 1 fix · 11 not yet") and shows the "Keep the rest" and "Save card" buttons.
- The card list is unchanged: K, F and R there still answer the whole card. A card with parts shows its counts.

**Finding the source file:** producers already know which PNG each card picture was copied from. Each card's
`extra.sources` maps picture URL to repo-relative source path.

**Reading the marks:** `python -m tools.review marks [--card ID]` lists every fix part as:
- source path;
- each box in source pixels with its note;
- a ready-made `--shape` for the area fix.

**Training-set filter:** `lora_data.py` drops any expression, turnaround or portrait panel that a fix box
overlaps, and says which ones it dropped.

## Constraints

- No new dependencies. Plain JS in `tools/review/inbox.html`, with the same look and keys as now.
- `tools/design_picks.py` runs the store on gpu-box. Its change ships with the page, by the usual rsync and a
  restart of that service. This is a UI change the owner asked for.

## Left to the builder

- The exact layout of the marking controls, box colours and numbering style.
- How a draft shows on the list.
