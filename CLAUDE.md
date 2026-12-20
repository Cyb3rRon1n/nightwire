# Nightwire — instructions for AI sessions

Read `ROADMAP.md` first — it's the durable source of truth for what's decided, what's built, and why.

## The standing rule: independent research, never oracle-precedent

This project was designed by researching real, external prior art for every non-trivial decision — never by copying `oracle` (the owner's sibling D&D-flavored AI-DM project) just because oracle already does it that way. This rule was established explicitly and firmly partway through the design process, after several early decisions leaned on oracle as justification and had to be re-researched and rewritten from scratch. Keep following it:

- **Ground every design decision in real, external sources** — comparable projects (open-dungeon, dungeon-ultimate, skeinkeeper, dungeon-master-ai — **see 2026-09-15 citation-verification note below, two of these four need re-checking before citing further**), real tabletop RPG systems (Cyberpunk RED, Shadowrun, The Sprawl, CY_BORG, Neon City Overdrive), real CRPG precedent (**Baldur's Gate 3**, Solasta: Crown of the Magister, Divinity: Original Sin 2, Fallout's VATS), and **Cyberpunk 2077** specifically — it's this project's own stated aesthetic touchstone and has already overruled tabletop-only research more than once (see the Roles section of the ruleset spec for a concrete example: a tabletop-focused pass argued for 6 player roles, but checking CP2077 itself — which runs on just 3 official archetypes with no dedicated medic build — pulled the roster back down).

**Citation-verification note, 2026-09-15**: a research pass re-checking the four comparable projects above found `dungeon-ultimate` unverifiable — no real repo found under that name; either renamed/deleted/private since it was first cited, or the original citation was wrong. `dungeon-master-ai` is ambiguous — two unrelated real repos share that exact name (`katie-b-io/dungeon-master-ai`, dormant; `kiselyovd/dungeon-master-ai`, active and architecturally close to nightwire) and nothing in this project's history disambiguates which one was actually meant. `open-dungeon` and `skeinkeeper` are both confirmed real and unambiguous. Before citing `dungeon-ultimate` or `dungeon-master-ai` again for new design work, re-verify the actual source first — don't assume the name still resolves the way it used to.
- **Where oracle happens to reach the same conclusion, that's coincidence confirmed by independent research, not the reasoning.** Every spec in `docs/superpowers/specs/` documents real citations for its choices — if you're about to write "because oracle does this," stop and research the actual question instead.
- **The one explicit exception**: `ROADMAP.md`'s "Why a fresh project" section names a short list of *lessons* (not code, not architecture) knowingly carried over from oracle's own hard-won reliability testing — e.g., structured JSON output beating native tool-calling on local models. That's a disclosed, deliberate carry-over, not a precedent to extend elsewhere.

When picking up new design work (Phase 3's narrator prompt tuning, Phase 4's frontend components, later phases), the pattern that's worked well this whole project: research first (real external sources, not memory/assumption), present findings with citations, then decide — the same way every existing spec in `docs/superpowers/specs/` was built.

## Process

This project uses the `superpowers` skill set for design and implementation:
- New design work → `superpowers:brainstorming` (research → questions → approaches → design → spec)
- Turning a spec into buildable steps → `superpowers:writing-plans`
- Executing a plan → `superpowers:subagent-driven-development` (the pattern used for both Phase 1 and Phase 2a so far — fresh subagent per task, review after each, one final whole-branch review, fix real findings before merging)

Every phase so far has an implementation plan at `docs/superpowers/plans/` and a design spec at `docs/superpowers/specs/` — read both before touching a phase's code.

## Generating images

See `docs/image-generation-guide.md` (how to use ComfyUI, `tools.imagegen`, presets, GPU etiquette) and `docs/art-direction.md` (the approved look and content rules).

New or reworked characters follow `docs/character-pipeline.md`: one owner-picked main reference per character, the sheet drawn from it, locked small details checked and fixed on every view (`tools/fix_detail.py`), then retraining.

## AI Lab reviews

Every output the owner reviews goes through the review registry (`tools/review/`): add a producer in
`tools/review/producers.py` that returns `Item`s, rebuild with `python -m tools.review build`, publish with the printed
rsync. Never build a separate review page. Verdicts live in the shared store `/designs/api/images` (picks in
`/designs/api/picks`).
The owner can answer each picture on a card and box the spot to fix (`parts` in the store record); read those
with `python -m tools.review marks` (boxes in source pixels, ready for `tools/fix_area.py --shape`).
