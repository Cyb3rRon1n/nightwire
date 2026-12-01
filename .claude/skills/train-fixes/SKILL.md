---
name: train-fixes
description: Work through the Train fixes queue (design-data/train/needs-code.jsonl), the game problems the owner kept on "From Train" review cards. Use when the owner says "look at the Train fixes", or the session-start notice says fixes are waiting.
---

# Train fixes

Train's game practice (tools/train, spec `docs/superpowers/specs/2026-12-01-train-practice-runs-design.md`) finds
crashes, tool errors, impossible state and contradictions. The ones the owner kept wait in
`design-data/train/needs-code.jsonl`, one JSON line each:
`{card, run, kind, area, problem, actions, status: "open", note}`. The note is the owner's own words, so read it first.

Run from the nightwire repo root (pull the latest design-data first if the queue came from gpu-box).

## For each open item, oldest first
1. **Understand it.** Read `problem`, the owner's `note`, and the run's transcript (`design-data/train/<run>/sessions/`).
   The `actions` are the moves that led there.
2. **Reproduce it in a test,** never by trusting the card. Find the code path the problem names (the turn pipeline
   is `server/narration.py`, `narrator/`, `engine/`). Write the smallest failing test that shows it, with the
   actions as the setup where that helps. A problem that can't be reproduced gets `status: "cannot-reproduce"` and a
   one-line reason. Tell the owner; don't guess at a fix.
3. **Fix the root cause** (ponytail: one guard in the shared function beats one per caller). Run the full suite:
   `.venv/bin/python -m pytest tests/`.
4. **Close it:** set `status: "fixed"` and add `"commit": "<sha>"` on that line. The item's replay stays in
   `design-data/train/regressions.json`, so every later game run replays those moves and re-cards it if it breaks
   again.
5. Commit with a plain message naming the problem, with no AI trailer. Push only under the standing OK (nightwire:
   yes, no force-push).

## Then
- Tell the owner what was fixed, what couldn't be reproduced, and anything that needs their call.
- `python -m tools.train.learn --count` should print nothing once the queue is clear.

## Rules
- A judge's contradiction is a flag, not a fact. Check both quoted lines in the transcript before changing anything.
- Never "fix" a finding by loosening the check that caught it, unless the owner's note says the check is wrong.
