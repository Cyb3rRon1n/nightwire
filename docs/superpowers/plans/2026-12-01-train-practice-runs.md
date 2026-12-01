# Plan: Train practice runs

Spec: `docs/superpowers/specs/2026-12-01-train-practice-runs-design.md`. Research:
`docs/superpowers/research/2026-12-01-train-practice-runs.md`.

**Rules for every task:**
- Write the test first, and keep the full suite green.
- No paid API. Everything runs on gpu-box.
- Check the licence of every download (MiniCheck, the player model, the judge) and tell the owner.

**When:** build after the cast refresh. Phases A to D are Nightwire code. Phase E is AI Lab in homelab-ops, with no
mature content.

## A. Shared machinery (`tools/train/`)
1. **Runs and units** (`run.py`):
   - A `Run` has a mode, a deadline and a list of units. It writes `design-data/train/<run>/manifest.json` (units
     left) and `log.jsonl` (one line per finished unit).
   - `run_until(deadline)` stops between units. Resume reloads the manifest and skips finished units.
   - Test: a fake unit list stops at the deadline. A resumed run finishes only the rest, and a crash mid-unit loses
     only that unit.
2. **The GPU lock** (`gpu.py`):
   - `idle()` is true when the ComfyUI `/queue` is empty and Ollama `/api/ps` lists nothing Train didn't load.
   - The temperature guard (74 → 62 °C) reuses `narrator.comfyui_backend.gpu_temp`. No fixed rests.
   - Test with fake HTTP: a busy queue or a foreign model blocks the start, and a hot GPU waits.
3. **Pause, stop and resume:**
   - The runner reads `design-data/train/control.json` (`pause` | `stop`) between units.
   - Pause and stop call ComfyUI `POST /free` and Ollama `keep_alive: 0` for each model Train loaded.
   - Stop-now deletes Train's queued prompt ids and interrupts Train's running one (`POST /interrupt {prompt_id}`).
     `ComfyUIBackend.run_workflow` records the prompt ids it submits.
   - Test with a fake backend: stop touches only Train's own ids, and pause then resume ends with the same log as an
     uninterrupted run.
4. **Auto-yield:**
   - Pause when the ComfyUI queue holds a prompt id that isn't Train's.
   - Pause when the game server reports a live player. A new `GET /api/live` returns the count from
     `ConnectionManager`.
   - Resume after 5 idle minutes.
   - Tests: a fake foreign job pauses the run; `/api/live` counts connections.
5. **The API** (`api.py`, FastAPI like `server/app.py`): `POST /train/api/start {mode, minutes, focus}`, `pause`,
   `resume`, `stop`, and `GET status` (time left, current unit, GPU temperature, findings so far). Test with the
   FastAPI test client.

## B. Picture practice
6. **Test shots** (`shots.py`):
   - Per character and wardrobe state: the front and three-quarter head angles and one body view, using the house
     style.
   - Order: the least recently tested first (`design-data/train/history.json`), or the owner's focus.
   - Test: the order rotates, and the focus filters.
7. **Checks and proposals:**
   - Each render gets `image_gate` (hands, people, CCIP rank) and `tools.outfit_check`.
   - An outfit flag proposes a negative word (e.g. the flagged "brown jacket"). The shot is re-rendered with it, and
     the before/after becomes a finding.
   - Only "more than 2 hands per head" drops a render; everything else ranks.
   - Test: a fake checker turns a colour swap into a proposal with its re-render.
8. **Practice and make:**
   - 4-8 takes per shot. Drop the hand failures, rank by CCIP rank, then tag flags, then outfit flags.
   - The best take becomes a finished-still finding.
   - Test the ranking.
9. **Cards:**
   - A `train` producer in `tools/review/producers.py` reads `design-data/train/*/findings.json`. Items are titled
     "From Train: ...", with before/after files and a replay command in the context.
   - At most 10 per run, worst first. Card ids are hashes of the run and finding, never reused.
   - Test in `tests/test_review_producers.py`.

## C. Game practice
10. **A reusable session player.** Move the turn loop out of `tools/soak_test.main` into `play(session, turns, ...)`.
    The soak CLI and its scores must not change. Test: the soak still writes the same row keys.
11. **Personas** (`player.py`):
    - Seven personas, each with a fixed goal: rules-lawyer, contradiction-prober, money/item abuser,
      setting-breaker, terse player, NPC interrogator, new player.
    - A small local player model (gemma3 4B or qwen3 4B; measure both) writes the next action from the persona, the
      last narration and a "don't repeat" list. It uses a different seed each run.
    - Scripted turns are mixed in for replays.
    - Sessions use a temp `JSONFileSessionStore`. **Never the real sessions folder.**
    - Test with a fake model: the persona goal appears in the prompt, repeats are refused, and the store path is
      temporary.
12. **Coverage:**
    - Each turn is tagged with place, NPCs present, referee fields answered, world cards fired and persona.
    - `coverage.json` holds the grid. The next run picks its personas and areas from the least-covered cells.
    - Test the tagging and the pick.
13. **Judges:**
    - **Code checks:** the referee schema, state invariants (money, HP, items, location), NPC fact diffs, cards never
      fired, and the `soak_score.py` probes.
    - **After the session:** MiniCheck on CPU flags unsupported lines, then gemma3:12b Q4 sees only the flagged
      pairs. It must quote both lines, and code checks the quotes exist. Ollama unloads the narrator first.
    - Test with fakes: an invented quote is dropped, and an invariant break becomes a finding with its seed and
      replay command.
14. **Game findings** go to the same `train` producer: transcript excerpt, persona, area and replay command.

## D. Learning over time
15. **The regression suite** (`design-data/train/regressions.jsonl`):
    - A kept finding becomes a replay plus the check that caught it, rerun at the start of every run.
    - Rejected findings go to a suppress list.
    - Test: a kept finding is replayed next run, and a rejected one isn't carded again.
16. **Needs code:**
    - A kept finding marked "needs code" goes to `design-data/train/needs-code.jsonl`.
    - A skill, `.claude/skills/train-fixes/SKILL.md`, gives the steps: replay, failing test, fix, suite, mark done.
    - A SessionStart hook in nightwire's `.claude/settings.json` prints "N Train fixes waiting".
    - Test the queue file and the counter script.
17. **History:**
    - The pass rate per run is keyed by suite version and model hashes (`history.json`).
    - A frozen held-out set (`heldout.json`) is never used to tune proposals.
    - 10% of judge verdicts are sampled for an owner audit card.
    - Test the sampling and the keys.

## E. AI Lab (homelab-ops `gpubox/`)
18. **The Train page** `dashboard/train/`:
    - Mode, length (15/30/60) and focus, with a Start button.
    - A live panel showing time left, the current unit, temperature and findings, with Pause, Stop and Resume.
    - The report: findings with card links, a pass-rate chart and a coverage grid.
    - Enable "Train" in the Make menu, and add the home-screen chip.
19. **Deploy:**
    - Add a `trainer` service built from the nightwire server image, with `/train/api/` proxied by nginx and the
      design-data volume mounted.
    - Live test: a 15-minute Pictures run and a 15-minute Game run, each paused, resumed and stopped once. Confirm the
      GPU frees (about 0.5 GB used) and the cards appear.

## Measure while building
- How varied the player model is (distinct actions per persona in 20 turns).
- Seconds per game turn on the 4070, to size the 30 and 60 minute runs.
- The outfit check's false alarms against past owner verdicts.
