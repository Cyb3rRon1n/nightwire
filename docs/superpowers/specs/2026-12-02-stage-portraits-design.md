# Stage portraits (2026-12-02)

The owner said yes to mood portraits in conversation (asset-gaps follow-up, item 3). They chose a visual-novel stage
portrait over bigger line icons, and the narrator setting the mood over a referee field or word rules.

## Why
- The 40px line icon is too small to read a face. Visual novels and narrative games show the speaker large, with
  the expression changing line by line. Examples are VA-11 Hall-A and Disco Elysium's portrait panel; this is genre
  convention, since no study isolates it (`docs/superpowers/research/2026-12-01-asset-gaps.md`).
- The cast sheets already draw six faces per outfit (`narrator/design_sheets.py` EXPRESSIONS), so it needs no new
  renders.

## Design
- **Narrator:** `NarrationSegment.mood` is optional: neutral, smile, angry, surprised, sad or smirk. It's a schema
  enum, so structured output can't invent a seventh. One prompt sentence asks for it on character lines.
- **Server:** `_log_narration` logs `[mood: x]` right after the speaker's line. Every server reader already skips
  bracket lines, and the feed hides them.
- **Art:** `python -m tools.export_character_art` writes `character_art/<slug>/<mood>.jpg` (384px) per approved
  character.
  - The crops come from the first wardrobe state whose sheets are checked; no runtime outfit choice exists yet.
  - The line icon now comes from that state's house-style portrait.
  - An android (Hachi) maps the moods onto her restrained faces.
  - A character with no checked state keeps its old export.
- **Play screen:** `stageSpeaker()` finds the last NPC line since the player's latest action, with its mood
  (neutral if none). `StagePortrait` shows that face on the scene band, or over the phone's top scene image. It
  hides when the player acts or no NPC has spoken. A missing crop falls back to the line icon.

## Checked
- Tests cover the server mood line, the exporter crops, the android mapping, the checked-state rule,
  `stageSpeaker` and `npcFace`.
- Headless screenshots at 1440x900 and 390x844 on a local server with a seeded session (no model calls).

## Later
- **Per-outfit faces** once NPCs have a current outfit.
- **Soak check:** how often the narrator sets a mood, and whether it fits.
