# Proposed canon and the lorebook: the world learns from play

Status: designed 2026-12-01. The owner said yes to planning it; build it after the cast refresh. Workspace note:
`repos/.planning/self-improving-agents.md`.

## The gap
- **A player's invention is lost after the scene.** A player invents a bar, a gang, a cousin or a local custom. The
  narrator plays along that turn, but the next session has no memory of it.
- **The owner's approved character canon never reaches the game.** Nothing in `server/` or `narrator/` reads
  `Design.canon` or `bio`. They appear only on review cards.

## Research (2026-12-01, researcher subagent)
- **Mordecai** (github.com/BushidoCyb3r/Mordecai):
  - The system proposes new skills or tools, and a person approves them before they go live.
  - Trial runs become regression tests.
  - Items that keep failing get flagged.
- **Voyager** (arXiv 2305.16291): a skill joins the library only after the environment confirms it works, and is found
  later by its description.
- **SillyTavern World Info:** keyword-triggered entries with no model call. Nightwire's world bible already works this
  way (spec 2026-10-26).
- **SEP, "AI dungeon master with real memory":** a memory step proposes what to remember.
- **Letta/MemGPT:** self-edited memory is weak on small models. So in Nightwire, code does all the writes.
- **Spec 18 (referee):** qwen3:8b never fills optional fields, so new questions go to the referee as required fields.

## Design
1. **Character canon in the prompt.** When an NPC card from `select_cards` matches a design (same name or alias), add
   that design's approved `canon` facts after the card ("Known: ..."), in the order written, up to 240 characters. Canon
   only uses budget the cards leave free, so it never pushes a card out. Draft designs are skipped.
2. **Lore entries.** Add a `[[lore]]` kind to `kuroshio.toml` (name, aliases, text, `source` = owner/play). Lore is
   selected like districts, factions and places in `select_cards`: by mention, inside the existing card budget and
   4-card cap.
3. **Proposed canon from play.**
   - **The question:** a new referee text field, `new_fact`. "Did the player or the narration name something new about
     the world (a place, person, group, item or custom) that the world notes do not cover? One sentence, or empty."
   - **The check:** `ground` keeps the answer only when its key name appears in this turn's action or narration and
     matches no existing world alias.
   - **This session:** an accepted fact goes to `session.proposed_facts` with its turn and source line. It also joins
     this session's own lore at once ("yes, and"), so the session stays consistent.
   - **Everywhere:** a `lore--<hash>` review card per fact (new producer), showing the fact and the turn it came from.
     The owner keeps or rejects it. `tools/apply_lore.py` pulls kept verdicts and appends `[[lore]]` entries with
     `source = "play"`, as a commit Claude makes. A rejected fact stays in that session only.
4. **Eval.** Add a `soak_score.py` probe: a scripted turn invents a named place, a later turn mentions it, and the
   narration must stay consistent with it (no contradiction words, and the name is reused). Run the soak test
   before and after.

## Not now (bigger hardware later)
- An always-on lore-keeper or rules specialist.
- Embedding retrieval.
- Self-edited memory.

Revisit these on a bigger GPU. Measure latency first.
