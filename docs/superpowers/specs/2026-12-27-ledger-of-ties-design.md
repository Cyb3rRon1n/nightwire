# Game sector, build 1: the ledger of ties

Status: owner approved 2026-12-27 (departments, ties, three houses, three added cards, creditors). Research:
`docs/superpowers/research/2026-12-27-game-sector.md`.

## Why
Who owes whom existed only as prose in about 20 cards and in design canon the narrator sees only in spare room. The primer
says five houses, but only Hoshikawa and Ōgane had cards. Money and a feasibility check both need to know who owes what.

## The sector
Five departments. Each owns files and a check; none is a new always-running AI.

| Department | Owns | Order |
|---|---|---|
| World office | world cards, ties, laws, classes | 1: this ledger |
| Rules and money | `engine/debt.py`, `ruleset/`, the risk check | 2: "is it possible?"; 3: small money |
| Story room | clocks, events, promises, hours | 4: three routes to every lead, NPC goals |
| Test players | soak test, Train personas | a check for each build |
| Game research | `docs/superpowers/research/` | sources before each build |

## Design
- `narrator/worlds/ties.toml`: `from`, `to`, `kind`, `strength`, `secret`, `what` (80 characters at most). Both ends must be
  full names of a district, place, faction or NPC. A bad file fails at start-up.
- `narrator/ties.py` `ties_line()`: at most 320 characters, after World notes. Ties touching two names in play first (their
  words count, not only their ends), then someone the action names, then someone here; strong before weak. No match, no line.
- "Here" is `session.present` plus the current place and district.
- Secret ties are labelled, as "Secret:" is on cards.
- The player's own debts and promises stay on `CharacterSheet` and `session.promises`: one copy of each fact.
- Houses added as faction cards: Isurugi (housing), Minagiwa (port, food, water), Asahina (trains, power). Ōgane counts as
  one of the five. The primer has 27 characters left and is unchanged.
- NPC cards added from approved canon: Ryo Hanazawa, Tomo Kashiwagi, Asuka Mibu.
- Written here, not in earlier canon: the three houses and their ties; Rin owes Ayame; Hoshikawa as creditor of Saeko,
  Mitsu, Kenji and Yuki's mother.

## Not in this build
Ties that change during play, money, class and law tables, any screen.

## Check
`python -m tools.ties_check` asks the narrator the same questions with and without the ledger and scores the answers against
it by name. It also watches for blurted secrets. Merge only if answers improve and secrets do not leak more.

## Result (2026-12-27, qwen3:8b on a processor, 3 runs)
| | Without the ledger | With it |
|---|---|---|
| Right answers | 7/24 | 19/24 |
| Secrets kept on ordinary questions | 6/6 | 6/6 |
| Errors | 0 | 0 |

Average prompt 2,090 -> 2,286 characters on the ask questions. No question got worse.

Still failing with the ledger: who pays for the Docks guard (0/3) and who Jun owes (1/3). In four of those five replies the
narrator repeats a sample line from `voices.toml` instead of answering ("Hiring? Ask the crane."). In play the engine cuts
copied sample lines; this check makes one narrator call and does not, so play may differ. Not measured here.

Limits: small sample, single questions rather than a long session, and questions written from the ledger itself.

# Follow-up: live status for the Studio's Game tab
Owner approved 2026-12-27, to keep open while playing or testing. `GET /api/status` (`server/status.py`), read-only and in
memory. Nothing is added to saves.
- `status`: `good` or `look`. `look` = a failure in the last 3 turns, or a turn running for over 5 minutes (or 2.5 times the
  usual, if longer).
- `games` (newest first, at most 5 since the server started): `place`, `night`, `time`, `here`, `running` (kind `suggestions` =
  preparing suggested moves; the next action waits), `last_turn`
  (`slow` marks it, but is not an alarm), `ties` told to the narrator (`secret` for the page to hide), `problems` (last 20,
  `alarm` or `handled`).
- A move the rules refuse ("roll first") is not a problem. Phone texts give a problem's name, never its words.
- No CORS header, so the Studio must fetch it through its own server. Like `/media`, anyone who can reach the port can read it.
- Not detected yet: invented items. That comes with the "is it possible?" check.

# Follow-up: questions get answers (2026-12-27)
4 of the 5 wrong answers in the check above were a character's own sample line, recited. When the player asks something,
`narrator/voices.py` now shows no sample line and says to answer what was asked. Same 10 questions, 3 runs, `qwen3:8b` on a
processor: right answers 19/24 -> 24/24, secrets kept 6/6 -> 6/6, replies containing a sample line 8/30 -> 0/30, 0 errors.
Strangers also no longer get a known person's first name ("Goro" while Goro Bessho exists).
Still seen: a mood word spoken aloud ("Smug.", "Smirk").
