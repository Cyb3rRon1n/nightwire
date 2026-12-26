# Captain Ide work outfit, body sheet fixes (2026-12-23 to 12-26)

Reference recipes, not imported anywhere: each one has Ide's pixel coordinates baked in. Copy one and change the
boxes when the same kind of fix comes up on another character. The general finish is `tools/pier_finish.py`.

- `fix10.py`, `fix12.py`: per-view local fixes (vest, carrier back warp, back wire loop, side lens)
- `vestwarp.py`: perspective-warp one view's vest panel onto another, masked to vest pixels
- `hairfade.py`: soften the hard hair edge on back and three-quarter back views
- `sidebelt.py`, `sidebelt2.py`: repaint a thicker belt on the side view (sidebelt2 adds the front buckle)
- `sidefirm.py`: firm up a dark side view's mid-tones, skin excluded

The tqf earpiece (rounded housing drawn at 4x) and armband crest fix are written out in the studio-checks ledger,
`.superpowers/sdd/2026-12-21-studio-checks/progress.md`, sheets 13 to 15. Lesson: draw at 4x over pixel transplants.
