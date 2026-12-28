# The first ten minutes, played as a newcomer (2026-12-27)
Ten turns on a phone-sized screen, private copy, `qwen3:8b`, voices and pictures off. Reviewed separately and blind by the
Player guide (screens) and the Sense checker (saved story and world files). One session: enough to find problems, not to
count how often they happen.

| # | Problem | Found by | State |
|---|---|---|---|
| 1 | No address where anyone can open the game: the web page is off, and its server address defaults to its own machine | lead | open, owner's decision |
| 2 | Ordinary questions refused; "(ooc)" help never worked from the page | both | fixed, PR #13 |
| 3 | On the phone, a help answer arrives below the visible part: looks like nothing happened | guide | open |
| 4 | First screen: "Session ID", "Player ID", no word on what this is | guide | open |
| 5 | No goal shown. Jun's first job waits unread in the phone, and "What am I supposed to do here?" got no answer | both | open |
| 6 | 20 point buttons, nothing explained; skipping them seems to make most rolls 10-20% | guide | open |
| 7 | "Chrome-ya" (a clinic or its doctor) told as a machine; the whole job hung on it | both | open |
| 8 | "I go and find Jun" ignored; the previous scene replayed | both | open |
| 9 | "Who has work?" moved the player across the city; absent Jun spoke | sense | open |
| 10 | Mood words spoken aloud ("smirk") | both | open |
| 11 | Engine text stored as Tomoe's memory; duplicate and finished objectives stay active | sense | open |
| 12 | A crane jam mentioned as known, never told; its objective appears from nowhere | sense | open |
| 13 | Phone layout: little room for story, suggestions cut off, top bar runs off the edge, "Roll initiative" and "Dev" always there | guide | open |
| 14 | While waiting, little sign the message was received | guide | open |
| 15 | Voice and name can mismatch the person (Tomoe, a man, gets a woman's name and voice) | sense | open, voice ids not checked |

Works well: tappable suggestions, readable story text, clear sense of place, the refusal for a thing you don't have.

## After the fixes (same day)
Easy start (PR #14) covers 3, 4, 5, 6, 13 and 14; story sense (PR #15) covers 7-12 and the name half of 15. Three more
private games were played on the processor (10, 5 and 7 turns): "I go and find Jun" reached his karaoke box, "Who has
work?" was answered in Ikebe Low by someone who was there, and no clinic was told as a machine. The games also turned up
goals that vanished or were notes, a repeated suggestion, and an opening inside a building the game did not know about;
those are fixed and tested, but the last three fixes (a lone "Neutral.", notes as goals, Jun's job pushed out by a sixth
goal) were not replayed. Nobody has yet finished Jun's whole job in a test game. Voice ids are still unchecked, and 1 is
the owner's decision.
