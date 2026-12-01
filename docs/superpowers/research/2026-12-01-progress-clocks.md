# Research: progress clocks (2026-12-01)

Roadmap candidate: "Progress clocks (Blades-style tension meters), worth a real research pass before committing". One
researcher pass. [V] marks what a source showed; [I] marks inference.

**Correction, same day:** the game already has pressure clocks (spec `2026-11-24-pressure-clocks-design.md`,
`narrator/clocks.py`). That's three engine-owned district clocks: they fill from fights, misses, heat and nights, ease
when leads are done, send portents and show as pips on Status, with no model calls. The roadmap's candidate line was
stale. This pass confirms that design: code owns the clocks, ticks are gated on dice and events, every fill has an
authored effect, and each clock is a named pip row.

**What would be new, if wanted (ask the owner first):**
- per-scene danger or mission clocks (4/6/8)
- a referee `clock_tick` limited to active clock ids, counted only on a miss or partial roll
- racing and linked clocks after soak data

## Sources
- **Blades in the Dark SRD** ([progress clocks](https://bladesinthedark.com/progress-clocks)) [V]:
  - Sizes: 4 for a complex obstacle, 6 for a more complicated one, 8 for a daunting one. 8 is also the long-term
    project size.
  - A danger clock ticks 1-3 segments by consequence level. Make clocks about the obstacle, not the method.
  - Types: racing clocks (Escape vs Cornered), tug-of-war clocks (fill and drain), linked clocks (one opens the next),
    and faction clocks that tick in downtime.
  - A full danger clock means the danger comes true.
- **The Sprawl:** Legwork, Action, corp and threat clocks. Missed legwork ticks Legwork; a full Legwork clock advances
  Action; a full Action clock fails the mission. These details are secondhand only (fan summaries); the official text
  wasn't fetched.
- **Cyberpunk 2077 2.0 NCPD heat** [V, official news and guides]: up to 5 stars by the minimap, with escalating
  responses (4 stars brings netrunners, 5 brings MaxTac), and it drains when you stay out of sight. It's a visible
  tug-of-war meter.
- **AI GMs** [V]: no study tests clocks in LLM games. ChatRPG (arXiv 2502.19519) and a narrative-adherence thesis
  both lean on explicit state tracking for coherence [I: a clock is exactly such external state, like Mythic's Chaos
  Factor].

## Minimal design for Nightwire [I]
- **Code owns everything but the proposal:**
  - templates (`corp_trace:6`, `alarm:4`, `debt_collector:8`), each with an on-fill effect and an optional linked
    clock
  - creating clocks from code triggers (a heist starts, a failed stealth roll, a debt falls overdue)
  - state `{id, template, filled}`, shown in every prompt
  - clamping, firing the effect, archiving
- **Referee field:** `clock_tick: {clock_id: enum of active ids | null, reason: none | failed_roll | noise |
  time_passed | ally_help}`, with "none" first and at most one per turn.
- **Code gates ticks:** a tick counts only on a missed or partial roll, or a code-timed event. The number of segments
  comes from the dice, never from the model.
- **Limits:** 1-3 active clocks, every tick logged (soak-visible), decay on scene change.
- **Pitfalls:**
  - drama bias (ticking every turn)
  - clocks stacking on one threat
  - a full clock with no authored effect
  - the narrator inventing clock fiction (feed it the name and fill level, and narrate toward the effect)
  - the debt-society spec's hidden or faked chrome lights, which conflict with an honest display (decide per clock)
- **Start with** danger and mission clocks only. Racing, linked and faction clocks wait for soak data.
- **UI:** a labelled pip row, named by its consequence ("Corp trace: they locate you").
