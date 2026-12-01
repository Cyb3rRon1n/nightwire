# Train: timed practice runs that find problems before players do

Status: designed 2026-12-01. The owner said yes to this design and asked for the spec after the cast refresh. Research
is in `docs/superpowers/research/2026-12-01-train-practice-runs.md`. Workspace note:
`repos/.planning/self-improving-agents.md`.

## The idea
AI Lab's "Train · coming soon" button becomes a working page. The owner picks **Pictures** or **Game** and 30 or 60
minutes (15 for a quick check). The run practises until its deadline and then reports what it found.

It never changes anything live. Every finding is a review card. The owner's keep or reject is the only thing that
makes the system better. This is the same rule as the lorebook: the system proposes, the owner approves.

**Zero tokens:** everything runs on gpu-box with local models (Ollama, ComfyUI, CPU ONNX checks). Claude is needed
only when a kept finding needs a code change (see "Needs code").

## Shared machinery
- **Units.** A run is a list of small units: one render, or one game turn. After each unit, one JSON line goes to
  `design-data/train/<run>/log.jsonl`, and `manifest.json` lists what is left. Nothing is lost mid-unit. Resume skips
  units that are done.
- **The GPU lock.** One GPU job at a time. That is a hard limit on the 12 GB 4070, where ComfyUI and the narrator
  don't fit together.
  - Train starts only when the ComfyUI queue is empty and Ollama has nothing loaded that Train didn't load.
  - The temperature guard stays: wait above 74 °C, resume at 62 °C.
  - The fixed 45-second rests go. They were for two sessions sharing the GPU, which the lock now prevents.
- **Pause:** finish the current unit, save, then free the GPU. That means ComfyUI `POST /free` and Ollama
  `keep_alive: 0`, confirmed with `/api/ps`. Resume continues from the manifest.
- **Stop now:** delete Train's queued ComfyUI jobs, then interrupt Train's running one (`POST /interrupt` with its
  `prompt_id`; checked in our ComfyUI). Then free memory and save. It never touches a job the owner started.
- **Auto-yield:** pause by itself when the owner queues a ComfyUI job, or when the game server reports a live player.
  Resume when the box has been idle again for 5 minutes.
- **Card cap:** at most 10 cards per run, worst first. The rest stay in the run report.

## Pictures
Fixed test shots per character, from the kept stills, the wardrobe states and a few staged scenes. The run picks the
characters and shots tested least recently, or the owner's chosen focus.

- **Practice** (default): render each test shot, run the checks, and turn each problem into a proposed fix.
  - A proposed fix is a design-text change, a negative word or a new seed. The run re-renders with it and makes a
    before/after card.
  - This is the check done by hand on 2026-12-01: Daichi's brown jacket, Jun's spiky hair, Old Hara's white apron,
    Rei's skin, Mama Sato's extra figure.
- **Practice and make:** render 4-8 takes per shot, drop the ones that fail the hard checks, and card the best one as
  a finished still. Kept stills join the library as now.
- **Checks rank, the owner filters.** Calibrated on 336 owner verdicts, every CPU check sits near chance (AUC
  0.47-0.67).
  - Only "more than 2 hands per head" auto-drops a render.
  - Face likeness (CCIP) and required/forbidden tags only order the takes.
  - New checks, built first:
    - **Outfit drift:** WD14 clothing and colour tags against the turnaround's, plus torso colour clusters in Lab
      against the same region of the turnaround.
    - **Heads cut off at the top edge.**
    - **Small vision model:** Qwen3-VL 4B gets yes/no questions only for flagged takes.
- **Style:** the house drawing style is on, as for the sheets.

## Game
A run plays short sessions through the real turn pipeline and narrator, like `tools/soak_test.py`, in a throwaway
session store. **Practice sessions never reach the real sessions folder**, so they can never become lore cards.

- **Players.** Scripted turns (exact replays) mix with turns from a small local player model on a different seed each
  run. It might be gemma3 4B or qwen3 4B; the narrator is unloaded between roles if both don't fit.
  - Each persona has a fixed goal and a "don't repeat these" list:
    - rules-lawyer
    - contradiction-prober (asks again about earlier facts)
    - money/item abuser
    - setting-breaker and off-script player
    - passive or terse player
    - NPC interrogator
    - brand-new player
- **Areas.** Each turn is tagged with place, NPCs present, referee fields used, world cards fired and persona. The run
  picks the areas tested least. The report shows a coverage grid.
  - Rules and referee
  - World consistency
  - NPC memory
  - New lore (the Blue Kettle probe)
  - Phone, movement and gossip
  - Tone and limits
  - First session
- **Judging, mostly code:**
  - the referee's JSON schema
  - state invariants (money, HP, items, location)
  - NPC facts that changed between turns
  - world cards that never fired
  - the existing `soak_score.py` probes
  - **Fuzzy contradictions** get two stages, both run after the session so they never share the GPU with the narrator:
    1. MiniCheck (0.4-0.8B, CPU) flags a new line that earlier lines don't support.
    2. A judge from a different model family than the qwen narrator (gemma3:12b Q4) looks only at flagged pairs. It
       must quote both lines, and code checks the quotes are real.
  - Judge findings are flags for the owner, never truth.
- Every finding keeps its seed, persona and transcript, and the card has a one-line replay command.

## Getting better over time
- **Kept finding:** it becomes a regression case: the replay plus the check that caught it. It reruns at the start of
  every run, so a fixed problem can't come back unseen.
- **Rejected finding:** it is recorded so the same false alarm is shown less often.
- **Kept fixes that are data** (design text, negatives, seeds, lore) apply through the existing tools: the design
  files, and `tools/apply_lore.py` for lore.
- **Needs code.** A kept card that needs a code change goes to `design-data/train/needs-code.jsonl`.
  - A project skill (`.claude/skills/train-fixes`) gives any Claude session the steps:
    1. Replay it.
    2. Write the failing test.
    3. Fix it.
    4. Run the suite.
    5. Mark it done.
  - A SessionStart hook prints "N Train fixes waiting" in the nightwire repo. The owner only has to say "look at the
    Train fixes".
- **Pass rate per run,** keyed by the suite version and model hashes, so changes in the models show up. It appears as
  a chart on the Train page.
- **A frozen held-out set** of shots and scripts that proposed fixes are never tuned against.
- **An audit:** the owner sees a random 10% of judge verdicts, to catch a judge that drifts.

## UI (AI Lab, homelab-ops `gpubox/dashboard`)
- **Train page.** Mode (Pictures or Game), length (15, 30 or 60 min), and focus (characters or areas, or "weakest
  first"). One Start button.
- **Live panel:** time left, current unit, GPU temperature, findings so far, and big Pause and Stop buttons. The
  Resume button shows when a run is paused.
- **A home-screen chip,** e.g. "Training · 23 min left · Pause".
- **Run report:** findings with links to their review cards, the pass-rate chart and the coverage grid.
- **Review cards** say "from Train" and use the existing registry (`tools/review`); no separate review page.
- **API:** `/train/api/` on gpu-box (start, pause, resume, stop, status), served beside the other AI Lab APIs. The
  runner is a small service on gpu-box, built from the nightwire server image.

## Not in the first build
- **A LoRA retrain mode:** measure the training time on the 4070 first.
- **A nightly schedule** (e.g. 1 hour at 2 am).
- **KTO or DPO fine-tuning** from collected preferences: waits for the 3090.

## Build order
1. **Shared machinery:** units, the manifest, the GPU lock, pause/stop/resume and the API.
2. **Picture practice** with the outfit-drift check.
3. **Game practice** with personas and the two-stage judge.
4. **The regression suite,** needs-code queue, skill and hook.
5. **The UI pages.**

Each step is test-first, with the full suite green. Measure while building:
- how varied the small player model is
- the tag checks' false-alarm rate against past verdicts
- seconds per game turn, to size the 30 and 60 minute runs
