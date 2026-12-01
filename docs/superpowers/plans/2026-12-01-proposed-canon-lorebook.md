# Plan: proposed canon and the lorebook

Spec: `docs/superpowers/specs/2026-12-01-proposed-canon-lorebook-design.md`. Every task is test first; the full suite must stay green.

1. **Character canon on NPC cards** (`narrator/world.py`):
   - Map each world NPC to its design by name or alias. Cards for approved designs carry their `canon` facts, newest
     first, within the 400-character cap.
   - Test (`tests/test_world.py`): an approved design's fact shows on its card. Draft designs and over-long facts are
     cut.
2. **`[[lore]]` kind** (`narrator/world.py`, `kuroshio.toml`):
   - Load `lore` entries (name, aliases, text, source).
   - `select_cards` matches them like factions, under the same cap and budget.
   - Tests: a mention selects a lore card; the card cap still holds.
3. **Referee `new_fact`** (`narrator/referee.py`):
   - Add the question, a `_TEXT_FIELDS` entry with maxLength 200, and a grounding rule (the name is in this turn's text
     and is not a known alias).
   - `apply_verdict` appends `{turn, fact, name, source_line}` to `session.proposed_facts` and adds it to the session's
     own lore.
   - Add `proposed_facts` to `Session` and `engine/persistence.py load()`.
   - Tests: an accepted fact; an invented name not in the text is ignored; a duplicate of a known alias is ignored; the
     session round-trips.
4. **Session lore in the prompt:** `select_cards` also matches `session.proposed_facts`. Test.
5. **Review producer** (`tools/review/producers.py` `lore`):
   - One `lore--<hash>` item per proposed fact across `sessions/*.json`, showing the fact, turn, source line and
     session.
   - Test in `tests/test_review_producers.py`.
6. **`tools/apply_lore.py`:**
   - Kept `lore--` verdicts become `[[lore]]` entries (`source = "play"`), skipping duplicates. Rejected facts are left
     alone.
   - Test with a fake store, like `test_apply_verdicts.py`.
7. **Soak probe:** a scripted invent-then-recall pair in `tools/soak_test.py`, scored in `soak_score.py`. Live run on
   gpu-box before and after, with the results in the PR.
8. **Docs:** a ROADMAP entry, and the self-improving note marked done for Nightwire.
