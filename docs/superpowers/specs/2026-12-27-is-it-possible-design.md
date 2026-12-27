# Is it possible? (owner approved the plan and the starting gear 2026-12-27)
**Problem.** Four impossible actions, tried once each on the live code: a rocket launcher, 50,000 in cash, a deed and an absent
Captain Ide were all played as real. Every character also started with an empty inventory.

**How it works** (`narrator/possible.py`), for typed actions only; suggested moves are the engine's own.
1. The model lists what the action uses: carried things, things in the place, people here, powers. It never decides.
2. The code looks each one up: inventory, chrome, what the story showed lately (not what the player said), who is present.
3. Everyday things are allowed and then carried, 3 a night. Weapons, documents, keys and large sums are never everyday.
4. Something missing: no roll, nothing changes, no picture, no after-turn check. The narrator shows the character finding out,
   names a way to get it or get by, and stops for the player.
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
