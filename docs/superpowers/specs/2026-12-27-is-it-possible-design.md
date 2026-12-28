# Is it possible? (owner approved the plan and the starting gear 2026-12-27)
**Problem.** Four impossible actions, tried once each on the live code: a rocket launcher, 50,000 in cash, a deed and an absent
Captain Ide were all played as real. Every character also started with an empty inventory.

**How it works** (`narrator/possible.py`), for typed actions only; suggested moves are the engine's own.
1. The model lists what the action uses: carried things, things in the place, people here, powers. It never decides.
2. The code looks each one up: inventory, chrome, what the story showed lately (not what the player said), who is present.
3. Everyday things are allowed and then carried, 3 a night. Weapons, documents, keys and large sums are never everyday.
4. Something missing: the engine answers at once, outside the story ("You reach for the rocket launcher, but it isn't there.
   ... What do you do instead?"). No turn is spent and the narrator never sees it. First built the other way, with the
   narrator told what was missing: in 2 of 4 full turns it played along anyway (Mama Sato took the 50,000).
5. An item the narrator gives must appear in the story it told.
Ordinary furniture is never blocked. Claims in talk ("I own this street") are lies the dice can judge, so they pass. A failed
check lets the turn go ahead.

**Starting gear** (`ruleset/gear.py`): everyone a phone, transit card and a little cash, plus three things per role. Given once
per character, also to saved ones, so a robbed player is not restocked by reconnecting.

**Sources.** Asking for a requirement and letting the player choose: [Dungeon World](https://www.dungeonworldsrd.com/gamemastering/).
Declaring gear up to a load: Blades in the Dark. Arguments fool a model that judges, 17.3% against 3.8% for neutral wording:
[arXiv 2607.02802](https://arxiv.org/html/2607.02802v1). A separate judge that sees the state, some players found it rigid:
[CriticaLLM](https://arxiv.org/html/2610.21525). Read through a summarizing fetcher. No source measured how often such a check
blocks fair play, so `tools/possible_check.py` does: 20 impossible and 20 fair actions, fixed before the first run.

**Not included:** money and prices (next), and winning by declaration ("I convince him to give me the company"), which stays with
the dice.

**Results** (`qwen3:8b`, processor only). First run: impossible 19/20 stopped, fair 18/20 allowed; all three misses were about
people who were only mentioned, now read by code. Second set, 20 actions never run before: impossible 9/10,
fair 9/10. Since fixed: lying about having something ("I bluff that I have a gun"). Still passes: "I walk straight through the
wall". The check adds about 23 s a typed turn on a processor; not yet timed on the graphics card.

**Beginner playtest, same day.** Live for under an hour, then taken back: in real play it blocked "I ask who I can trust", "I check
what I have on me" and a help question. The 60 test actions were all tricky ones. Changes: impossible feats are matched by
code, not named by the model; a thing must be in the player's own words; speech and thoughts are never checked; and "(ooc)"
now works from the web page, which wraps typed text in "> ". `possible_check --plain` holds 25 ordinary newcomer actions.
Run on the fixed check: 24/25; the miss ("I need a weapon. Where can I buy one?") is fixed since. Replaying all 85 saved answers
gives the right result for every one.
