import copy
import json
import random
import re
import uuid
from collections import Counter

import httpx
import ollama

from engine.character import is_tsukumogami
from narrator import ooc
from narrator.ooc import answer_ooc, is_ooc, quick_answer, unwrap
from narrator.risk import ANSWER, INSTRUCTION as RISK_INSTRUCTION, NO_ROLL, asks, assess, cut_at_outcome, leaked_outcome, outcome_redo
from engine.chrome import change_humanity, usable_overclocks
from engine.debt import repo_target_name, tick_debt
from engine.phone import add_contact, find_contact, phone_of, post
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.client import NarrationSegment, NarratorClient, _NoTool
from narrator.image_backend import ImageBackend
from narrator.image_prompt import resolve
from narrator.movement import outside, FERRY_NOTE, destination, ferry, home, known_place, places_in, seek, skip, there, visit, wanders
from narrator.place_art import district_art, location_art
from narrator.referee import goes_to_sleep, run_referee
from narrator.suggestions import LOOK_AROUND, check_chips, suggest
from narrator.tools import TOOL_REGISTRY, RequestRoll, execute_tool, roll_check
from narrator.tts_backend import TTSBackend
from narrator.voice_assignment import assign_voice
from narrator.answers import answer, only_words
from narrator.memory import not_a_stranger, not_the_players, their_own
from narrator.mysteries import asked
from narrator.voices import keep_signatures, voice_block
from narrator import craft, people, risk, speakers, tongue
from narrator import aims, promises
from narrator.promises import business_line, call_in
from narrator import clock, clocks, director, gossip, memory, mysteries, pets, places, possible, ratings
from narrator import apart, byline, calls, climb, crimescene, episode, felt, first_job, found, hands, kindness, loot, makeover, meal, missing, own, room, table
from narrator.promises import FIRST_JOB, in_scene
from narrator.cast import absent_speakers, keep_away_keepers, note as note_cast, present_line, refresh as refresh_cast
from narrator.souls import souls_line
from narrator.ties import pick_ties, ties_text
from narrator.world import kuroshio, locals_line, select_cards
from server import status
from server.phone_turns import MAX_TEXT, handle_text
from ruleset.attributes import Attribute
from ruleset.cyberware import CHROME, humanity_tier, selfhood_tier
from ruleset.difficulty import STAKES, difficulty_for
from ruleset.skills import SKILLS, roll_attribute


# Verbatim recent narrative gets this fraction of num_ctx (in estimated
# tokens), leaving room for the system prompt (now including the world
# primer), party roster, NPC memory, world cards, the action text, and
# response generation. Lowered from 0.65 by Phase 14 to fund the world
# primer + cards while keeping generation headroom roughly where it was
# (~1,400 vs ~1,550 tokens at num_ctx=8192 - chars/4 ESTIMATES, not
# measurements; Phase 13 measured nearer 3.4-3.8 chars/token, so real
# headroom is lower - see the Phase 14 spec).
# 0.55 until 2026-12-29: a long live game measured 8,222 tokens (rules ~2,030, the rest 6,190 at 3.6 chars each), and
# Ollama then silently keeps only half of the prompt: the rules go, the story copies itself, replies are cut off.
_VERBATIM_BUDGET_FRACTION = 0.42
# The hard limit behind it, whatever else a turn adds: rules + turn + the longest reply (num_predict 800) fit num_ctx.
_REPLY_TOKENS = 850
_RULES_TOKENS = 2150  # server/__main__.build_system_prompt: 8,464 characters, about 2,030 tokens
_CHARS_PER_TOKEN_MEASURED = 3.5
# No tokenizer dependency - this is a "getting close to budget" trigger,
# not an exact accounting requirement.
_CHARS_PER_TOKEN_ESTIMATE = 4
# Hysteresis: only re-fire compaction once at least this many additional
# lines have been excluded since the last firing, not on every turn that
# excludes anything at all. Without this, steady-state play (each turn
# appending ~2+ lines past the budget threshold) triggers a full LLM
# summarization call on nearly every single turn.
_RECOMPACT_LINE_THRESHOLD = 8
# ponytail: caps the full-rebuild summarization input so its own prompt
# can't silently exceed num_ctx and self-truncate (the same failure class
# this phase exists to fix, just at a higher threshold). 24000 chars is
# Task 4's own live-verified session size, not a tuned ceiling - if a
# session needs to run meaningfully longer than ~2x that, this needs
# either a higher live-verified cap or a switch to incremental (not
# full-rebuild) summarization, which the design spec explicitly deferred.
_MAX_SUMMARIZE_INPUT_CHARS = 24000
# A separate, smaller reserved slice of num_ctx - not renegotiating
# _VERBATIM_BUDGET_FRACTION. 5% at num_ctx=8192 is ~410 tokens (~1,640
# chars), conservative against the ~1,940 tokens of generation headroom
# Phase 11's own final review measured. A starting value, not tuned.
# World cards (Phase 14): ~490 tokens at num_ctx=8192, enough for the
# 4-card cap at the 400-char card limit. A starting value, not tuned.
_WORLD_BUDGET_FRACTION = 0.06
# A single NPC entry can never exceed 1,110 chars (name<=100 + ": " + up
# to 5 facts<=200 each + 4 "; " separators - see narrator/tools.py's
# _MAX_FACTS_PER_NPC), safely below this budget even at num_ctx=6144's
# documented fallback (1,228 chars) - so one oversized entry can never
# starve the whole selection window. This only holds as long as those
# write-time caps and this read-time budget stay in this relationship;
# don't change one without checking the other.


def _cap_for_summarization(excluded: list[str]) -> list[str]:
    total = 0
    capped: list[str] = []
    for line in reversed(excluded):
        total += len(line) + 1
        if total > _MAX_SUMMARIZE_INPUT_CHARS:
            break
        capped.append(line)
    capped.reverse()
    return capped


def _select_verbatim_narrative(narrative: list[str], num_ctx: int) -> list[str]:
    budget_chars = int(num_ctx * _VERBATIM_BUDGET_FRACTION * _CHARS_PER_TOKEN_ESTIMATE)
    selected: list[str] = []
    total = 0
    for line in reversed(narrative):
        total += len(line) + 1
        if total > budget_chars:
            break
        selected.append(line)
    selected.reverse()
    return selected


_PROSE_TURNS = 3
_SPEECH = re.compile(r"^[^:\n]{1,30}: ")
_ROLL_LINE = re.compile(r" rolls .+ vs .+: ")  # the engine's own dice line (_roll_line): kept whole
_FIRST_SENTENCE = re.compile(r"^.*?[.!?…](?:\s+|$)")


def _trim_prose(lines: list[str], session: Session) -> list[str]:
    """Actions and dialogue stay; the narrator's own prose stays only for the last few turns, minus each
    turn's opening sentence, so it has nothing to copy (soak run 5: 10 repeated openings in 33 turns)."""
    actors = tuple(f"{pid}: " for pid in session.characters)
    starts = [i for i, line in enumerate(lines) if line.startswith(actors)] if actors else []
    keep_from = starts[-_PROSE_TURNS] if len(starts) >= _PROSE_TURNS else 0
    out, opened = [], False
    for i, line in enumerate(lines):
        if actors and line.startswith(actors):
            out.append(line); opened = False
        elif _SPEECH.match(line) or _ROLL_LINE.search(line):
            out.append(line)
        elif i >= keep_from:
            if not opened:
                opened = True
                line = _FIRST_SENTENCE.sub("", line, count=1)
            if line.strip():
                out.append(line)
    return out


_RECENT_OPENINGS = 5


def _opening_key(text: str) -> str:
    return " ".join(text.lower().split())[:40]


def _opening(response) -> str | None:
    """The first 40 characters of the reply's opening narrator prose, or None when it opens with dialogue."""
    first = next(iter(response.narration), None)
    return _opening_key(first.text) if first is not None and first.speaker == "narrator" and first.text.strip() else None


def _recent_openings(session: Session) -> set[str]:
    """The opening prose of the last few turns, as _opening keys (the soak test's repeated_opening, per turn)."""
    actors = tuple(f"{pid}: " for pid in session.characters)
    lines = [line for line in session.log if not line.startswith("[")]
    found: list[str] = []
    for i, line in enumerate(lines):
        if actors and line.startswith(actors):
            prose = next((l for l in lines[i + 1:] if not l.startswith(actors) and not _SPEECH.match(l)
                          and not _ROLL_LINE.search(l)), None)
            if prose:
                found.append(_opening_key(prose))
    return set(found[-_RECENT_OPENINGS:])


# The quote must open after a space and start a sentence, so "Names in Ikebe don't sell" stays whole.
_PROSE_THEN_QUOTE = re.compile(r"^(?P<prose>[^\"‘“]{12,}?[.!?,:;—-])\s+['\"‘“](?P<said>[A-Z…].+?)['\"’”]?\s*$", re.S)


def _speech_and_story(text: str) -> list[tuple[bool, str]]:
    """Hachi: You're early." She glances at you. "The tide is high. (live, 2026-12-29): one line holding her words and the
    story between them. [(spoken, text)], or [] when it is plain speech, a quoted word in it included."""
    t = text.strip()
    if m := re.match(r"^['‘](.+[.!?])['’]\s+([A-Z][^'‘’]*[.!?])$|^['‘](.+?[.!?])['’]\s+((?:He|She|They)\b.+[.!?])$", t):
        said, story = (g for g in m.groups() if g)
        return [(True, said), (False, story)]
    if m := re.match(r"^([A-Z][^\"“”]*?[.!?,])['’]\s+((?:He|She|They)\s[a-z](?:(?!\s['‘][A-Z]).)+)$", t, re.S):  # it never opened the quote (live, 2026-12-30)
        return [(True, m[1]), (False, m[2])]
    parts = [p.strip() for p in re.split(r'["“”]', t)]
    if parts[0] == "":  # it opened with a quote mark
        parts = parts[1:]
    if parts and parts[-1] == "":
        parts = parts[:-1]
    if len(parts) < 2 or any(not re.match(r"[A-ZŌ'‘]", p) or not re.search(r"[.!?…,]['’]?$", p) for p in parts):
        return []
    first = not speakers.is_story(parts[0])  # 'He tilts his head. "Or maybe..."': there the story comes first
    return [((n % 2 == 0) == first, p) for n, p in enumerate(parts)]


def _last_speaker(session: Session) -> str | None:
    """Whoever spoke last in this place."""
    for line in reversed(session.log[-60:]):
        if line.startswith("[moved: "):
            return None
        if not line.startswith("[") and _SPEECH.match(line) and not _is_player_voice(session, who := line.split(": ", 1)[0]):
            return who
    return None


_PHONE_COPY = re.compile(r"\bYour phone (?:lights up|buzzes|pings|vibrates)[.:]\s+[A-Z][\w ]{1,24}:\s*(?:[\"“'‘].*?(?:[\"”]|[.!?…]['’](?=\s|$)|$)|$)\s*", re.S)


def _split_prose_from_speech(response, session: Session) -> None:
    """A speech line that opens with stage directions and then a quote: the directions go to the narrator
    (playthrough 2026-11-07: "scarred ganger: The blade is already in his hand... 'You think...'")."""
    out = []
    for seg in response.narration:  # the engine writes the phone; copied, Tomoe read Jun's message aloud and Jun was drawn there (live, 2026-12-31)
        seg.text = _PHONE_COPY.sub("", seg.text).strip()
    response.narration[:] = [seg for seg in response.narration if seg.text] or response.narration
    for seg in response.narration:
        if seg.speaker != "narrator" and (parts := _speech_and_story(seg.text)):
            out += [NarrationSegment(speaker=seg.speaker if said else "narrator", text=text) for said, text in parts]
            continue
        m = _PROSE_THEN_QUOTE.match(seg.text) if seg.speaker != "narrator" else None
        if m and m["said"].strip():
            out.append(NarrationSegment(speaker="narrator", text=m["prose"].strip()))
            seg.text = m["said"].strip()
        out.append(seg)
    # And the other way round: her words inside the story's own paragraph (the owner's game, 2026-12-29).
    lines, last, before = [], _last_speaker(session), ""
    for seg in out:
        parts = speakers.split(seg.text, session, before, last) if seg.speaker == "narrator" else []
        if seg.speaker == "narrator" and not parts:
            seg.text = speakers.not_from_a_player(seg.text, session, before, last)
        who = last or (session.present[0] if len(session.present) == 1 else None)
        if seg.speaker == "narrator" and not parts and who and (speakers.is_speech(seg.text) or speakers.calls_player(session, seg.text)):
            parts = [(who, seg.text)]
        lines += [NarrationSegment(speaker=who, text=text) for who, text in parts] or [seg]
        last = next((x.speaker for x in reversed(lines) if x.speaker != "narrator" and not _is_player_voice(session, x.speaker)), last)
        before = f"{before}\n{seg.text}"
    response.narration[:] = [seg for seg in lines if seg.text.strip()] or lines


_STORY = {"system", "narration", "story", "scene", "engine", "gm", "game master"}


def _not_for_the_player(response, session: Session) -> None:
    """The storyteller played both sides: fourteen lines of Mama Sato and "You: I'll pay the price." (live, 2026-12-29).
    The talk ends where the player's second invented line would be; _log_narration leaves the first one out."""
    talked = False
    for n, seg in enumerate(response.narration):
        if seg.speaker.strip().lower() in _STORY:
            seg.speaker = "narrator"  # "System: You open the container." (live, 2026-12-29)
        if seg.speaker.strip().lower() == "you" and re.match(r"You\b", seg.text) and not re.search(r"\b(?:I|me|my)\b", seg.text):
            seg.speaker = "narrator"  # "You step onto the pier." is the story, not speech
        if not _is_player_voice(session, seg.speaker):
            talked = talked or n > 0 and any(_is_player_voice(session, x.speaker) for x in response.narration[:n])
        elif talked:
            del response.narration[n:]
            session.log.append("[cut: words put in the player's mouth]")
            return


_EMPHASIS = re.compile(r"\*([^*\n]+)\*")
_CHILD_FIRST = re.compile(r"^(?:Ah[.…,]*\s*)?Child,\s*")
_CHILD_AFTER = re.compile(r",\s*child(?=[.?!,…])")


_TOOL_LINE = re.compile(r"^\s*(?:" + "|".join(TOOL_REGISTRY) + r")\b\s*[:(]", re.I)


def _drop_tool_lines(response) -> None:
    """Soak 2026-11-18: the narrator "said" its own tool call ("request_roll: request_roll (melee, normal stakes)")."""
    response.narration[:] = [seg for seg in response.narration
                             if seg.speaker.strip().lower() not in TOOL_REGISTRY and not _TOOL_LINE.match(seg.text)]


# The model writes the face it picked into the words: "smirk You're not the first to ask" (playtest 2026-12-27).
_MOOD = r"(?:neutral|smile|angry|surprised|sad|smirk)s?"
_FACE = re.compile(rf"^\s*[\[(]?{_MOOD}[\])]?[\s:.,;—-]+(?=[\"'‘“]?[A-Z])|^\s*(?:Smirk|Smile|Neutral)s?\s*[.:,—-]+\s+(?=[\"'‘“]?[A-Z])|^\s*(?i:{_MOOD})\s*[.:,;—-]+\s*(?=[\"'‘“])|^\s*{_MOOD}\s+—\s*(?=[a-z])|^\s*(?i:[\[(]?{_MOOD}[\])]?[\s:.,;—-]*)+$")


# In 32 of 183 spoken lines, from ten different people (every saved game, 2026-12-29). Nobody has an appointment.
_YOURE_LATE = re.compile(r"^\s*(?:[\w ]{1,20}[.,]\s+)?you['’]re (?:late|early)(?: again)?(?:, [\w ]{1,20})?[.!]\s+(?=\S)", re.I)
_LATE_ONLY = re.compile(r"(?:[\w ]{1,20}, )?you['’]re (?:late|early)(?: again)?(?:, [\w ]{1,20})?[.!]", re.I)
_LATE_QUOTED = re.compile(r"(?<=['\"‘“])you['’]re late[.!]\s+(?=\w)", re.I)  # the narrator quoting it
# "I walk up to the first person I see and ask" got no answer: nobody with a name was there (beginner game, 2026-12-31).
_SOMEBODY = re.compile(r"\b(?:first|next|nearest|closest|some|any|a|an) (?:person|passer-?by|stranger|local|man|woman|kid|worker|vendor)\b|\b(?:someone|somebody|anyone|anybody|a passer-?by)\b", re.I)
# In 54 of 2,601 lines, from everybody in the city (every saved game, 2026-12-31): "You're not the first to sit here. But you're the first to listen."
_NOT_THE_FIRST = re.compile(r"(?:^|(?<=[.!?…] ))(?:[A-Z]\w+, )?(?:you['’]re|you are) not the (?:first|only)\b[^.!?…]*[.!?…]+(?:\s+(?:but |just )?(?:you['’]re|you['’]ll be|you are) (?:just )?the (?:first|only|one)\b[^.!?…]*[.!?…]+)?\s*(?:but (\w))?", re.I)
# The game never asks a player's gender: "You're just a boy with a broken nose" (live, 2026-12-29).
_BOY = re.compile(r"(\byou(?:['’]re| are)\s+(?:\w+\s+){0,3}?a\s+(?:\w+\s+)?|,\s+)(?:boy|girl)\b(?=[^\w'’-])", re.I)
# A place card read out to the player, its notes included (live, 2026-12-29).
_STAGE_NOTE = re.compile(r"\s*\b(?:Hazard|Hook|Secret|Wants|Voice|Can):\s[^.!?]*[.!?]?")
# In every opening of five new games (2026-12-29).
_LONG_SHADOWS = re.compile(r"(?:,\s*(?:their|its|his|her|the) (?:\w+ ){1,3}?|,?\s*)\bcasting long(?:, \w+)? shadows(?: (?:over|across|on|onto|against|along|down|through|that|which|of|from)\b[^,.;!?—]*)?(?:, all \w+ed\b[^,.;!?—]*)?", re.I)
# 'Three jobs, one tonight.' in stray quotes; an apostrophe inside a word is no quote.
_WRAPPED = re.compile(r"\s*['‘]((?:(?<=\w)['’](?=\w)|[^'‘’])+)['’]\s*")
_MOOD_NOTE = re.compile(r"^\W*Mood:\s*\w+[.,;]?\s*", re.I)  # "Okiku: Mood: sad. You think..." (test game 2026-12-29)
_LOOSE_FACE = re.compile(r"(?:(?<=[.!?…] )|^)(?:(?:[Ss]mirk|[Nn]eutral)(?:\.\s*|\s+(?=(?:You|I|We|He|She|They|The)\b))|(?:Sad|Angry|Surprised|Neutral) (?:eyes|face)\.\s*|Smile\.(?:\s+|$))")  # "A risk is taken. Smirk."
_FACE_NOTE = re.compile(r"^\s*(?:(?:Smirk|Neutral),\s+[a-z][^.!?…]*|(?:Smile|Sad|Angry|Surprised),\s+(?!(?:smile|child|stranger)\b)[a-z]+(?: and [a-z]+)?)[.!?…]\s*")  # "Smirk, warm and knowing." (live, 2026-12-30)
_FACE_WORD = re.compile(r"\s*(Smile|Smirk),\s+")  # "Smile, child. You're late.", said with a smile (live test 2026-12-28)
_SMILE_CHILD = re.compile(r"\s*(?:Smile|Smirk), child[.,!]?\s+")  # she copied it from her own last line, whatever her mood
_QUOTED = re.compile(r"[\"“]([^\"”]{8,})[\"”]")


def _drop_echo(response, action: str | None) -> None:
    """The question said back instead of answered: "What is good tonight? Always." (live test 2026-12-28). A line with
    nothing else in it goes, so the answer redo sees nobody spoke."""
    said = [s.strip() for q in _QUOTED.findall(action or "") for s in _SENTENCE.split(q)]
    # Their own name or words in someone else's mouth: Old Hara's "Hello. I am Ruth." (live, 2026-12-29).
    mine = {" ".join(_words(s)) for s in said if len(_words(s)) >= 3 and set(_words(s)) & {"i", "i'm", "i'll", "i've", "i'd", "my", "me"}}
    whole = {" ".join(_words(q)) for q in re.findall(r"[\"“]([^\"”]+)[\"”]", action or "")}  # "Yes.", and Mama Sato said "Yes." (live, 2027-01-02)
    for seg in response.narration:
        if seg.speaker != "narrator":
            left = [s for s in _SENTENCE.split(seg.text.strip()) if " ".join(_words(s)) not in mine]
            seg.text = "" if " ".join(_words(seg.text)) in whole else " ".join(left)
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()] or response.narration
    questions = {_opening_key(s) for s in said if s.endswith("?")}
    if not questions:
        return
    words = set(re.findall(r"[a-z']+", " ".join(questions))) | {"i", "me", "my", "you", "your", "am", "are", "is"}
    kept = []
    for seg in response.narration:
        parts = _SENTENCE.split(seg.text.strip())
        # "Your nephew?" to "How is your nephew?" is the question too.
        left = [s for s in parts if _opening_key(s) not in questions
                and not (s.endswith("?") and set(re.findall(r"[a-z']+", s.lower())) <= words)]
        if seg.speaker != "narrator" and len(left) < len(parts):
            seg.text = " ".join(left)
            if len(seg.text.split()) < 3:
                continue
        kept.append(seg)
    response.narration[:] = kept or response.narration


# "It's two ōgane for the trip": Ōgane is a company (live, 2026-12-28).
_HOUSE_AS_MONEY = re.compile(r"\b(\d+|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty) [ōo]gane\b(?! (?:guards?|patrols?|officers?|men|cops?|trucks?|vans?|drones?))", re.I)


# "Hachi: The tide's gone out.' Her status light flickers" (live, 2026-12-31): the voice read the description aloud.
_RUNS_ON = re.compile(r"['‘\"“]?((?:[^'‘’\"“”]|(?<=\w)['’](?=\w))+[.!?…,])['’”\"]\s+((?:She|He|They|Her|His|Their|The)\b.+)", re.S)


# Hachi's card: she hides it with shame. She told two strangers at once (two players, 2026-12-31).
_WHAT_SHE_IS = re.compile(r"\b(?:I['’]?m|I am)\s+(?:not (?:an? )?(?:human|person|alive|real)|an? (?:android|machine|robot))\b|\b(?:this|my) (?:rented )?shell\b", re.I)


_TELLS_ON_HER = re.compile(r"\b(?:Hachi|[Ss]he|[Hh]er)\b[^.!?]*\b(?:android|robot|not (?:quite |entirely |fully )?human|too human|(?:isn['’]t|is not) human|synthetic (?:skin|body))\b|"
                           r"\b(?:android|machine|robot)\b[^.!?]*\bpretending to be\b|\bpretending to be human\b|(?:Hachi|[Ss]he)(?:['’]s| is) (?:an? )?(?:android|machine|robot)\b|"
                           r"\b[Hh]er (?:own )?rented (?:shell|body)\b|\b(?:mechanical|artificial|synthetic|inhuman)\b in (?:her|Hachi['’]s) (?:gaze|eyes?|voice|face|movements?)\b|\b(?:[Ss]he|Hachi) (?:does(?:n['’]t| not)|never) (?:speaks?|talks?|mentions?|says?)\b[^.!?]*\b(?:debt|shell|installments?|payments?)\b|\b(?:[Ss]he|Hachi)\b[^.!?]*\b(?:seen as|pass (?:as|for)|be) (?:ordinary|human)\b|" + promises.HER_SECRET.pattern)  # "Hachi's shell is two payments behind", in the first minute (live, 2027-01-02)


_IS_A_LEAD = re.compile(r"\bNo payment is named\b[^.]*\.|,? (?:but|and) (?:his|her|their|the) silence is a lead\b", re.I)  # a rule read out, twice in one evening (live, 2026-12-31)
_GAME_TALK = re.compile(r"\b(?:better|good|bad|lucky|your|next|that) (?:dice )?roll\b|\b(?:skill check|hit points|difficulty class|saving throw)\b", re.I)
_GOT_THERE = re.compile(r"\b(?:reach(?:es)?|makes? it to|pulls? (?:yourself|themselves|herself|himself) (?:up )?(?:onto|over)|(?:is|are|stands?) (?:now )?(?:at|on)) the (?:top|roof(?:top)?|ledge|summit)\b")


def _not_there_yet(response, name: str) -> None:
    """"You reach the top, and the world falls away." Then the dice: a fall; and "You reach the top" once more after it (live, 2026-12-31)."""
    for seg in response.narration:
        if seg.speaker == "narrator" and _GOT_THERE.search(seg.text):
            seg.text = " ".join(s for s in _SENTENCE.split(seg.text) if not (re.match(rf"(?:You|{re.escape(name)}|They|She|He)\b", s) and _GOT_THERE.search(s) and "almost" not in s))
    left = [seg for seg in response.narration if seg.text.strip()]
    if not left and response.narration:
        response.narration[0].text = "The way up is still ahead, wet and steep."
    response.narration[:] = left or response.narration[:1]


def _split_run_on(response) -> None:
    out = []
    for seg in response.narration:
        seg.text = re.sub(r"[\"”]?\s*\n+\s*(?:Mood:\s*)?(?:smirk|neutral|angry|sad|happy|surprised)\s*$", "", seg.text, flags=re.I)  # his face, on a line of its own (live, 2026-12-31)
        if seg.speaker != "narrator" and (m := _RUNS_ON.fullmatch(seg.text.strip())):
            rest = copy.copy(seg)
            seg.text, rest.speaker, rest.text = m[1], "narrator", m[2]
            out += [seg, rest]
        else:
            out.append(seg)
    for n, seg in enumerate(out):  # 'A good broth,' / his voice low. / 'I'll take one.' (live, 2026-12-31)
        if seg.speaker != "narrator" and seg.text.rstrip().endswith(","):
            seg.text = seg.text.rstrip()[:-1] + "."
            if n + 1 < len(out) and out[n + 1].speaker == "narrator" and re.fullmatch(r"\s*[a-z][^.!?]{0,50}[.!?]?\s*", out[n + 1].text):
                out[n + 1].text = ""
    response.narration[:] = [seg for seg in out if seg.text.strip()] or out


def _tidy(response) -> None:
    """Markdown emphasis shows as asterisks in the feed; "child" is Mama Sato's word, and the prompt rule alone
    didn't keep it from the ganger, Old Hara and Hachi (playthroughs 2026-11-07)."""
    _split_run_on(response)
    said = response.narration  # "...who lights them: Kenji Moro." and then "Kenji Moro." again (live, 2026-12-31)
    response.narration[:] = [seg for i, seg in enumerate(said) if not (i and seg.speaker != "narrator" and seg.speaker == said[i - 1].speaker and len(seg.text.split()) <= 4 and seg.text.strip(" .!") in said[i - 1].text)]
    for seg, after in zip(response.narration, response.narration[1:]):  # "Tomoe: She waves a ladle." and then her words as story (live, 2026-12-31)
        if seg.speaker != "narrator" and after.speaker == "narrator" and re.match(r"(?:He|She|His|Her)\s", seg.text) and "?" not in seg.text and (
                re.match(r"You[^.!]{3,70}\?", after.text) or speakers.is_speech(after.text)):
            seg.speaker, after.speaker = after.speaker, seg.speaker
    for seg in response.narration:
        if "narrator" in seg.speaker.lower():  # "man in rain, narrator" spoke (test game 2026-12-29)
            seg.speaker = "narrator"
        seg.speaker = next((n.name for n in kuroshio().npcs if n.name.lower() == seg.speaker.strip().lower()), seg.speaker)  # "mei lan"
        if seg.speaker != "narrator":
            seg.text = re.sub(r"^(?:Smile|Smirk|Frown|Neutral)\s+(?=[A-Z])", "", seg.text)  # the mood, said: "Smile Noodles for the dog? Sure." (live, 2027-01-02)
        if seg.speaker != "narrator" and (m := re.fullmatch(r"\s*['‘\"“](.+)['’\"”]\s*", seg.text, re.S)) and not re.search(r"[\"“”]|(?:^|\s)['‘]\w.*[.!?,]['’](?:\s|$)", m[1]):
            seg.text = m[1]  # Hachi: 'It's a good name for a boat.' (live, 2027-01-02)
        if seg.speaker != "narrator" and speakers.is_story(seg.text):
            seg.speaker = "narrator"
        if seg.speaker != "narrator" and seg.mood:  # "Sad. The one who runs the lanterns...", said with a sad face
            seg.text = re.sub(rf"^\s*{seg.mood}\s*[.:]\s+(?=\S)", "", seg.text, flags=re.I)
        seg.text = _LOOSE_FACE.sub("", _MOOD_NOTE.sub("", seg.text))
        seg.text = _EMPHASIS.sub(r"\1", seg.text)
        seg.text = _FACE_NOTE.sub("", _FACE.sub("", seg.text))
        seg.text = _STAGE_NOTE.sub("", _LONG_SHADOWS.sub("", seg.text)).strip()
        if seg.speaker != "narrator" and re.fullmatch(r"(?:Smile|Eyes|Voice|Hands?|Jaw|Lips|Shoulders|Gaze)\s+(?!is\b|are\b)\w+,\s+(?:(?!\b(?:I|you|me)\b)[^.!?])+\.?", seg.text.strip()):
            seg.text = ""  # "street vendor: Smile tight, eyes flicking to the man." (live, 2027-01-01)
        if seg.speaker != "narrator" and re.fullmatch(r"\W*(?:grinning|smiling|smirking|laughing|nodding|shrugging|sighing)\W*", seg.text, re.I):
            seg.text = ""  # "Kenji Moro: grinning" (live, 2027-01-01)
        if seg.speaker != "narrator":
            seg.text = _BOY.sub(r"\1kid", _YOURE_LATE.sub("", seg.text))
        if seg.speaker == "narrator" and _TELLS_ON_HER.search(seg.text):  # "A machine, but pretending to be something else." (live, 2026-12-31)
            seg.text = " ".join(s for s in _SENTENCE.split(seg.text) if not _TELLS_ON_HER.search(s))
        if seg.speaker != "narrator" and _GAME_TALK.search(seg.text):  # "And a better roll next time." (live, 2026-12-31)
            seg.text = " ".join(s for s in _SENTENCE.split(seg.text) if not _GAME_TALK.search(s))
        seg.text = _IS_A_LEAD.sub("", seg.text)
        if seg.speaker == "Hachi":
            seg.text = " ".join(s for s in _SENTENCE.split(seg.text) if not _WHAT_SHE_IS.search(s))
        if seg.speaker != "narrator" and re.match(r"['‘](?!\w{1,3}\b['’]?\s)", seg.text) and not re.search(r"['’](?!\w)", seg.text[1:]):
            seg.text = seg.text[1:]  # "Mitsu: 'You laugh like you've got something to hide." (live, 2026-12-31)
        if seg.speaker != "narrator" and (whole := _WRAPPED.fullmatch(seg.text)):
            seg.text = whole[1]
        rest = _NOT_THE_FIRST.sub(lambda m: (m[1] or "").upper(), seg.text)
        if len(_words(rest)) >= 3 or seg.speaker != "narrator" and not rest.strip() and len(response.narration) > 1:  # nothing else said: no answer, asked again
            seg.text = rest
        seg.text = _HOUSE_AS_MONEY.sub(r"\1 thousand yen", seg.text)
        if seg.speaker != "narrator" and (face := _SMILE_CHILD.match(seg.text) or _FACE_WORD.match(seg.text)) and (
                face.re is _SMILE_CHILD or seg.mood == face[1].lower()):
            seg.text = seg.text[face.end():face.end() + 1].upper() + seg.text[face.end() + 1:]
        if seg.speaker != "narrator" and "sato" not in seg.speaker.lower():
            seg.text = _CHILD_AFTER.sub("", seg.text)
            if _CHILD_FIRST.match(seg.text):
                rest = _CHILD_FIRST.sub("", seg.text)
                seg.text = rest[:1].upper() + rest[1:]
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()] or response.narration


_RECENT_LINES = 40
_COPIED_MAX = 60


def _copies(text: str, line: str) -> bool:
    """Five words in a row from it."""
    runs = lambda s: {tuple(w[n:n + 5]) for w in [_words(s)] for n in range(len(w) - 4)}  # noqa: E731
    return bool(runs(text) & runs(line))


def _drop_decided(response, decided: str) -> None:
    """The game says this itself, right after: Nell read her glass was not filled again twice (test game 2026-12-29)."""
    kept = [(seg, " ".join(x for x in _SENTENCE.split(seg.text) if not _copies(x, decided) and x.strip().lower() not in decided.lower())) for seg in response.narration]
    if any(text.strip() for _, text in kept):  # all of it copied: the game keeps quiet instead (narrator/climb.py)
        for seg, text in kept:
            seg.text = text
        response.narration[:] = [seg for seg in response.narration if seg.text.strip()]


def _said_before(session: Session, who: str, line: str) -> bool:
    return any(_copies(line, l) for l in session.log[-60:] if l.startswith(f"{who}: "))


_QUOTE_SHUTS = re.compile(r"[.!?…,]['’\"”](?=\s|$)")


def _retold(session: Session, who: str, sentence: str) -> bool:
    """The same remark in other words, from the same person a moment ago: Mama Sato's "don't think I don't know about the
    status light on that robot", then "about that blinking status light on your robot" (live, 2027-01-01)."""
    gist = lambda s: {w for w in _words(s) if len(w) > 3}  # noqa: E731
    now = gist(sentence)
    just = [l.split(": ", 1)[1] for l in session.log if l.startswith(f"{who}: ")][-3:]
    return len(now) >= 4 and any(len(now & gist(x)) >= max(4, 0.8 * len(now)) for l in just for x in _SENTENCE.split(l))


def _drop_repeated_lines(response, session: Session) -> bool:
    """Drops reply lines (prose or speech) that copy a recent story line word for word (playthrough 2026-11-07:
    Old Hara's whole speech before and after the roll, a ganger's threat across 4 turns). Keeps at least one line."""
    # An opening remark heard a moment ago, from anyone ("You're late again": Mei Lan's, then the stranger's and Mama
    # Sato's, live 2026-12-29), any names aside.
    names = {w for c in session.characters.values() for w in _words(c.name)}
    # "But the debt's still here", then "the chat's", "the drink's" and "the light's": one mould, four people (live, 2026-12-29).
    bare = lambda s: re.sub(r"\bthe \w+(?:'s| is| are) still\b.*", "the thing's still", " ".join(w for w in _words(s) if w not in names))  # noqa: E731
    before = {bare(x) for l in [l for l in session.log if not l.startswith("[")][-_RECENT_LINES:]
              if _SPEECH.match(l) for x in _SENTENCE.split(l.split(": ", 1)[1])}
    # The speaker's own short sentences too: Saeko's "But the debt's still here. What do you want?" twice (live, 2026-12-29).
    # From anyone: the storyteller hands one person's lines to the next ("What is still owed?", "Smile, stranger").
    own = {(bare(_LOOSE_START.sub("", x))) for l in [l for l in session.log if not l.startswith("[")][-_RECENT_LINES // 2:]
           if _SPEECH.match(l) for x in _SENTENCE.split(l.split(": ", 1)[1])}
    for seg in response.narration:
        if seg.speaker != "narrator":
            parts = _SENTENCE.split(seg.text)
            lately = {" ".join(_words(x)) for l in [l for l in session.log if l.startswith(f"{seg.speaker}: ")][-3:] for x in _SENTENCE.split(l.split(": ", 1)[1])}
            old = [len(_words(x)) == 2 and len(parts) > 1 and " ".join(_words(x)) in lately  # "That's something.", four lines running (Old Hara, live 2027-01-02)
                   or len(_words(x)) >= 3 and bare(_LOOSE_START.sub("", x)) in own or _retold(session, seg.speaker, x) for x in parts]
            for order in (range(1, len(parts)), range(len(parts) - 2, -1, -1)):  # "Sit. Eat." goes with "Then we'll talk."
                for n in order:
                    old[n] = old[n] or (len(_words(parts[n])) < 3 and old[n - order.step])
            new = [x for x, gone in zip(parts, old) if not gone]
            if len(new) < len(parts):
                rest = _LOOSE_START.sub("", " ".join(new))
                seg.text = rest[:1].upper() + rest[1:] if len(_words(rest)) >= 3 else ""
        parts = _SENTENCE.split(seg.text)
        if seg.speaker != "narrator" and len(parts) > 1 and len(bare(parts[0]).split()) >= 3 and bare(parts[0]) in before:
            rest = _LOOSE_START.sub("", " ".join(parts[1:]))
            seg.text = rest[:1].upper() + rest[1:] if len(_words(rest)) >= 3 else ""  # "Always." alone says nothing
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]
    if not response.narration:
        return True
    # Live 2026-12-28: "You're late. Again. Sit." and next turn "You're late again. Sit.": too short for every check below.
    said = {(l.split(": ", 1)[0], " ".join(_words(l.split(": ", 1)[1]))) for l in
            [l for l in session.log if not l.startswith("[")][-_RECENT_LINES:] if _SPEECH.match(l)}
    fresh = [seg for seg in response.narration if seg.speaker == "narrator" or len(_words(seg.text)) < 3
             or (seg.speaker, " ".join(_words(seg.text))) not in said]
    if not fresh:
        return True
    response.narration[:] = fresh
    recent = {_opening_key(line.split(": ", 1)[1] if _SPEECH.match(line) else line)
              for line in [l for l in session.log if not l.startswith("[")][-_RECENT_LINES:]}
    kept = [seg for seg in response.narration if _opening_key(seg.text) not in recent]
    response.narration[:] = kept or response.narration[-1:]
    # Cast probe 2026-11-20: the wake-up turn opened with three sentences lifted from the middle of the sleep turn,
    # which no whole-line check sees. Short sentences ("Nothing happens.") may honestly recur, so 5+ words only.
    # Soak 2026-11-21: speech too, and near copies: a quote mark, a new start ("The screen flickers, and for a moment,
    # you see a face—half-formed, shifting like smoke"), or twice in one reply. So a sentence also goes when it shares
    # an 8-word run (w-shingling, Broder 1997) with recent story or with what this reply already said. The player's
    # own lines are left out: restating the action is fine.
    actors = tuple(f"{pid}: " for pid in session.characters) or ("\0",)
    keys: set[str] = set()
    runs: set[tuple[str, ...]] = set()
    wholes: set[str] = set()  # whole lines of 5+ words: "Records go missing. Old paper, damp walls." has no long sentence

    def remember(sentence: str) -> None:
        words = _words(_LOOSE_START.sub("", sentence))
        if len(words) >= 5:
            keys.add(" ".join(words))
        runs.update(_runs(_words(sentence)))

    # Soak 2026-11-22: Wataru's turn-11 line came back word for word on turns 23, 24 and 26, past the recent window.
    # 8-word runs are cheap, so they look much further back than whole-line openings do.
    # Soak 2026-11-22 turn 25: engine [notes] filled the window and a turn-7 line came back; count story lines only.
    for line in [l for l in session.log if not l.startswith(("[", *actors))][-_RUN_LINES:]:
        body = _SPEECH.sub("", line, count=1)
        if len(_words(body)) >= 5:
            wholes.add(" ".join(_words(body)))
        for sentence in _SENTENCE.split(body):
            remember(sentence)
        keys.update(_tags(_SENTENCE.split(body)).values())
    # This turn's voice sample lines (narrator/voices.py) count too: a copy goes even on first use.
    sample_runs = {run for text in session.voice_lines for s in _SENTENCE.split(text) for run in _runs(_words(s))}
    sample_keys = {" ".join(_words(s)) for text in session.voice_lines for s in _SENTENCE.split(text)
                   if len(_words(s)) >= 5}
    sample_tags = {key for text in session.voice_lines for key in _tags(_SENTENCE.split(text)).values()}
    sample_keys |= sample_tags  # a short-sentence tag from a sample counts as a sample copy (review)
    keys |= sample_keys
    sample_wholes = {" ".join(_words(text)) for text in session.voice_lines if len(_words(text)) >= 5}
    wholes |= sample_wholes
    runs |= sample_runs
    cut_samples = []
    texts = []
    for seg in response.narration:
        kept = []
        whole = " ".join(_words(seg.text))
        if whole in wholes:  # soak 2026-11-22: Wataru's short-sentence sample line came back 13 turns later
            if whole in sample_wholes:
                cut_samples.append(seg.text)
            texts.append("")
            continue
        sentences = _SENTENCE.split(seg.text)
        tags = _tags(sentences)
        tagged = {k: key for (i, j), key in tags.items() if key in keys for k in range(i, j + 1)}  # sentence -> its row
        keys.update(tags.values())
        in_quote = False
        for n, sentence in enumerate(sentences):
            if in_quote:  # its first half was a sample line and went: "I tell them: soon.'" was left lying in the story (live, 2026-12-31)
                shut = _QUOTE_SHUTS.search(sentence)
                in_quote, sentence = not shut, sentence[shut.end():].strip() if shut else ""
                if not sentence:
                    continue
            words = _words(_LOOSE_START.sub("", sentence))  # "And the price is always the same" is the same line
            if n in tagged or " ".join(words) in keys or _runs(_words(sentence)) & runs:
                if " ".join(words) in sample_keys or _runs(words) & sample_runs:
                    cut_samples.append(sentence)
                elif tagged.get(n) in sample_tags and tagged[n] not in cut_samples:
                    cut_samples.append(tagged[n])
                in_quote = bool(re.search(r"(?:^|\s)['‘\"“]\w", sentence)) and not _QUOTE_SHUTS.search(sentence) and any(
                    _QUOTE_SHUTS.search(s) for s in sentences[n + 1:])
                continue
            kept.append(sentence)
            remember(sentence)
        text = " ".join(kept)
        if kept and kept[0] != sentences[0] and (rest := _LOOSE_START.sub("", text)):
            text = rest[0].upper() + rest[1:]
        texts.append(text)
    for text in session.voice_lines:  # soak 17: remembered (even when the whole reply was the copy), so narrator/voices.py stops showing it
        t_runs = {r for s in _SENTENCE.split(text) for r in _runs(_words(s))}
        t_keys = {" ".join(_words(s)) for s in _SENTENCE.split(text)} | {" ".join(_words(text))} \
            | set(_tags(_SENTENCE.split(text)).values())
        if text not in session.copied_lines and any(
                " ".join(_words(c)) in t_keys or _runs(_words(c)) & t_runs for c in cut_samples):
            session.copied_lines = [*session.copied_lines, text][-_COPIED_MAX:]
    if not any(t.strip() for t in texts):
        return True  # everything repeated: the caller redoes once, and a stale line beats an empty turn
    session.log += [f"[sample line cut: {sentence[:60]}]" for sentence in cut_samples]
    for seg, text in zip(response.narration, texts):
        seg.text = text
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]
    return False


# What is left when the sentence before it was cut: "But the coffee... it's a start" (live, 2026-12-28).
_LOOSE_START = re.compile(r"^(?:(?:But|And|So|Or|Because)\b,? |Again\. )+")


def _already_here(response, session: Session) -> None:
    """ "You arrive at Hachi's pier" a turn after arriving (live, 2026-12-28, three times): no move this turn, no arrival."""
    start = max((i for i, l in enumerate(session.log) if l.startswith("[action source")), default=0)
    if not session.location or not response.narration or any(l.startswith("[moved:") for l in session.log[start:]):
        return
    place = re.sub("['\u2019]", "['\u2019]", re.escape(session.location))
    first = response.narration[0]
    first.text = re.sub(rf"^You (?:arrive at|arrive on|return to|approach|step into|step onto|walk into|enter|reach) (?=(?:the )?{place})",
                        "You're at ", first.text, flags=re.I)


_RUN = 8
_RUN_LINES = 150  # log lines whose 8-word runs a new sentence may not copy


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace("\u2019", "'"))  # curly and straight apostrophes match


def _tags(sentences: list[str]) -> dict[tuple[int, int], str]:
    """Rows of 2+ short sentences (under 5 words each, 5+ words together), by first and last index: a spoken tag
    like "Sit. Eat. Then we'll talk." (soak 19) that no single sentence is long enough to match."""
    short = [0 < len(_words(s)) < 5 for s in sentences]
    out = {}
    for i in range(len(sentences)):
        for j in range(i + 1, len(sentences)):
            if not short[j] or not short[i]:
                break
            words = [w for s in sentences[i:j + 1] for w in _words(s)]
            if len(words) >= 5:
                out[(i, j)] = " ".join(words)
    return out


def _runs(words: list[str]) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + _RUN]) for i in range(len(words) - _RUN + 1)}


# Small models reuse one sensory detail turn after turn (8-turn replay 2026-11-19: "scent of soy sauce", "hum of the
# city"); listing them in the prompt made it worse (3/8 vs 1/8), so the engine cuts the sentence instead.
_SENSE = re.compile(r"\b(scent|smell|stench|aroma|odou?r|reek|tang|hum|buzz|drone|thrum|whir+|hiss|glow|flicker|"
                    r"drip|patter|rumble|haze|neon) of (?:the |a |an )?([a-z]+)", re.I)
_SENTENCE = re.compile(r"(?<=[.!?…])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+")


def _senses(text: str) -> set[str]:
    return {f"{a.lower()} of {b.lower()}" for a, b in _SENSE.findall(text)}


def _drop_repeated_senses(response, session: Session) -> None:
    """Cuts a narrator sentence whose sensory phrase the narrator already used in the last few turns. Keeps at
    least one line."""
    actors = tuple(f"{pid}: " for pid in session.characters)
    lines = [l for l in session.log if not l.startswith("[")]
    starts = [i for i, l in enumerate(lines) if actors and l.startswith(actors)]
    recent = lines[starts[-_PROSE_TURNS]:] if len(starts) >= _PROSE_TURNS else lines
    used = set().union(*(_senses(l) for l in recent if not l.startswith(actors) and not _SPEECH.match(l)))
    if not used:
        return
    texts = [" ".join(s for s in _SENTENCE.split(seg.text) if not _senses(s) & used) if seg.speaker == "narrator"
             else seg.text for seg in response.narration]
    if not any(t.strip() for t in texts):
        return  # everything repeated: a stale line beats an empty turn
    for seg, text in zip(response.narration, texts):
        seg.text = text
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]


_PLAIN = set("a an the and or but of to in into on at for from with as is are was were be you your you're he she they it its his her "
             "their i i'm me my want know step sit stand edge here there waiting moment what do have".split())


_SIMILE = re.compile(r"(?P<lead>\s*[—,]\s*|\s+)like an? (?P<of>(?:[\w'’-]+ ){0,2}?[\w'’-]+)(?= (?:in|of|that|who|waiting|wrapped|on|at|with|to|from|it|you|about|against|beneath|under|left)\b|[,.;—!?]|$)(?P<rest>[^,.;—!?]*(?:, or [^,.;—!?]*)?)")
_IS_LIKE = re.compile(r"\b(?:feels?|looks?|sounds?|smells?|seems?|tastes?|is|are|was|were|more|less|just|not|it|nothing|something|much)$", re.I)


def _drop_similes(response, session: Session) -> None:
    """"Like a heartbeat", 38 times in a hundred games and four times in one evening (2026-12-31): a comparison is used once a game."""
    key = lambda m: m["of"].lower().split()[-1]  # noqa: E731
    used = {key(m) for l in session.log if not l.startswith("[") and not _SPEECH.match(l) for m in _SIMILE.finditer(l)}

    def once(m: re.Match) -> str:
        if key(m) in used and not _IS_LIKE.search(m.string[:m.start()]):
            return ""
        used.add(key(m))
        return m[0]
    for seg in response.narration:
        if seg.speaker == "narrator":
            seg.text = _SIMILE.sub(once, seg.text)


def _drop_refrains(response, session: Session) -> None:
    """Sentences built on a phrase the story has worn out. "The truth is waiting. The debt is still owed. The weight of
    the city." fed on itself for six turns (live, 2026-12-29): the storyteller copies what it reads. Four words in a row
    from two earlier lines, or a whole short sentence of the narrator's. Also a note of the game's own, read out as
    prose. Keeps at least one sentence; names stay, so an arrival is still told."""
    grams = lambda t, n=4: {tuple(w[i:i + n]) for w in [_words(t)] for i in range(len(w) - n + 1)}  # noqa: E731
    players = tuple(f"{i}: " for i in session.characters)
    lines = [l for l in session.log if not l.startswith("[") and not l.startswith(players)][-_RECENT_LINES:]
    worn = Counter(g for l in lines for g in grams(l.split(": ", 1)[1] if _SPEECH.match(l) else l))
    short = {" ".join(_words(_LOOSE_START.sub("", x))) for l in lines if not _SPEECH.match(l) for x in _SENTENCE.split(l)}
    notes = set().union(*(grams(f["text"] if isinstance(f, dict) else f, 7) for fs in session.npc_memory.values() for f in fs))
    texts = []
    for seg in response.narration:
        story, kept = seg.speaker == "narrator", []
        for s in _SENTENCE.split(seg.text):
            words = _words(_LOOSE_START.sub("", s))  # "And the truth is waiting." is the same sentence
            stale = story and (3 <= len(words) <= 6 and " ".join(words) in short or grams(s, 7) & notes) \
                or len(words) >= (4 if story else 5) and not re.search(r"(?<=[a-z,] )[A-ZŌ]\w{2,}", s) \
                and any(worn[g] >= 2 and set(g) - _PLAIN for g in grams(s))
            if not stale:
                kept.append(s)
                worn.update(grams(s))
                if story:
                    short.add(" ".join(words))
        texts.append(" ".join(kept))
    if not any(t.strip() for t in texts):
        return  # a stale line beats an empty turn
    if texts != [" ".join(_SENTENCE.split(seg.text)) for seg in response.narration]:
        session.log.append("[worn phrases cut]")
    for seg, text in zip(response.narration, texts):
        seg.text = text
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]


_BACK_TO = re.compile(r"^(?:And |But )?(?:she|he|they|it|that|this)(?:['’]s|['’]re|['’]ll)?\b|^And if you\b", re.I)


_COMMON = _PLAIN | set("if looking tell i'll i’ll you'll you’ll you’re i’m it’s what’s i've i’ve got one who not don't don’t need find how when where".split())


def _not_borrowed(session: Session, who: str, text: str, action: str) -> str:
    """The text without sentences somebody else just said. Jun, Mama Sato and Ayame Tsuda herself all told Wren to "ask
    about the Tsuda girl" (live, 2026-12-29): the storyteller hands one person's hint to the next. What the player asks
    about may be answered in anyone's words."""
    grams = lambda t: {g for w in [_words(t)] for i in range(len(w) - 3) if len(set(g := tuple(w[i:i + 4])) - _COMMON) >= 2}  # noqa: E731
    asked, others = set(_words(action)) - _COMMON - set(_words(who)), set()  # naming her is not asking about her
    for line in [l for l in session.log if not l.startswith("[")][-_RECENT_LINES:]:
        if _SPEECH.match(line) and not _is_player_voice(session, line.split(": ", 1)[0]) and not line.startswith(f"{who}: ") \
                and line.split(": ", 1)[0] not in session.characters:
            others |= grams(line.split(": ", 1)[1])
    kept, gone = [], False
    for s in _SENTENCE.split(text):
        # what hangs on a cut sentence goes with it: "She's the one who owes me nothing."
        gone = any(not set(g) & asked for g in grams(s) & others) or gone and bool(_BACK_TO.match(s))
        if not gone:
            kept.append(s)
    return " ".join(kept)


async def _own_words(response, session: Session, client, action: str, told: str = "") -> None:
    """`told`: who is giving a mystery's answer this turn; those words are written for them and stay."""
    for seg in response.narration:
        if seg.speaker in ("narrator", told) or _is_player_voice(session, seg.speaker):
            continue
        left = _not_borrowed(session, seg.speaker, seg.text, action)
        if left.strip() == " ".join(_SENTENCE.split(seg.text)).strip():
            continue
        if len(_words(left)) < 4 or left.rstrip().endswith("?"):  # nothing of an answer left: ask that person alone
            new = _not_borrowed(session, seg.speaker, await answer(client, session, seg.speaker, action), action)
            left = new or left or seg.text
        session.log.append(f"[borrowed words cut: {seg.speaker}]")
        seg.text = left


def _not_late(text: str) -> str:
    """Last of all: a sentence in front of it may have been cut since _tidy."""
    kept = [s for s in _SENTENCE.split(text) if not _LATE_ONLY.fullmatch(s.strip())]
    return " ".join(kept) if kept else text


def _prose(response) -> str:
    return " ".join(seg.text for seg in response.narration)


def _someone_speaks(response) -> bool:
    return any(seg.speaker != "narrator" or re.search(r"[\"“‘]\w|(?:^|\s)'\w", seg.text) for seg in response.narration)


_ASKS_NAMED = re.compile(r"\bI (?:ask|answer|say (?:\w+ )?to|talk to|speak (?:to|with))\s", re.I)
_SHOWS_NAMED = re.compile(r"\bI (?:\w+ly )?(?:show|offer)\s", re.I)
_ABOUT_TO_SPEAK = re.compile(r"\b(?:turns|leans|looks|steps)\b[^.!?]*\b(?:her|his) voice\b[^.!?]*[.,:]?$|['’]s voice cuts\b[^.!?]*[.,:]?$", re.I)


def _left_unsaid(session: Session, action: str, response) -> str | None:
    """Who should have spoken: "I ask Wataru Ono if he is hungry" and a passer-by answered; "she turns to you, her voice low" and
    there it ended (live, 2026-12-31)."""
    spoke = {seg.speaker for seg in response.narration if seg.speaker != "narrator"}
    if _ASKS_NAMED.search(action):
        who = mysteries.asked(session, action, going=True)
        if who in session.present and spoke and not any(speakers.known(s) for s in spoke):
            return who
        # "Yes." and "No." to Hachi, and she only looked at the conveyor belt (live, 2027-01-02).
        told = re.match(r"\W*I (?:say (?:\w+ )?to|answer) ([^:,.\"“]+)", action, re.I)
        here = next((n for n in session.present if told and speakers.known(n) and told[1].strip() in (n, n.split()[0])), None)
        if here and not spoke and not any(re.search(r"[\"“‘]\w", seg.text) for seg in response.narration):
            return here
    elif m := _SHOWS_NAMED.search(action):  # "I show Mama Sato my folding knife", and only Tomoe had something to say (live, 2027-01-01)
        who = next((n for n in session.present if speakers.known(n) and re.search(rf"\b{re.escape(n)}\b", action[m.end():])), None)
        if who and who not in spoke and not any(who in seg.text and re.search(r"[\"“‘]\w", seg.text) for seg in response.narration):
            return who
    last = response.narration[-1].text.strip() if response.narration else ""
    if not spoke and _ABOUT_TO_SPEAK.search(_SENTENCE.split(last)[-1]) and not re.search(r"[\"“‘]", last):
        here = [n for n in session.present if speakers.known(n)]
        return next((n for n in here if n in " ".join(seg.text for seg in response.narration)), here[0] if len(here) == 1 else None)
    return None


def _drop_opening(response) -> None:
    first = response.narration[0]
    rest = _FIRST_SENTENCE.sub("", first.text, count=1)
    if rest.strip():
        first.text = rest
    elif len(response.narration) > 1:
        response.narration.pop(0)
    # else: the opening is the whole story; a repeat beats an empty turn


# The Scene line sits outside every num_ctx budget, and location / mood /
# objectives are model-written with no length limit (objectives only
# grow), so cap them on the read side: per-field chars, newest objectives.
_SCENE_FIELD_MAX_CHARS = 120
_SCENE_MAX_OBJECTIVES = 5


_CREW_ENTRY_MAX_CHARS = 200


_SAEKO = (("final notice", "Thursday was yesterday. Don't make me come find you."),
          ("remote-throttled", "We switched off your {chrome}. Pay and it comes back."),
          ("comes for", "My crew is on the way."))


def _saeko_text(session, player_id, character, event) -> None:
    for key, template in _SAEKO:
        if key in event:
            chrome = CHROME[character.throttled].name if character.throttled else ""
            add_contact(session, player_id, "Saeko Kirigaya", "creditor", pace=-1)
            turn = phone_of(session, player_id)["turn"]
            post(session, player_id, "Saeko Kirigaya", "Saeko Kirigaya", template.format(chrome=chrome), turn)
            return


def _crew_line(session: Session) -> str:
    entries = []
    for c in session.characters.values():
        if not c.chrome and c.humanity == 100 and c.installments_owed <= 0 and not is_tsukumogami(c):
            # Said, not left out: with nothing here the narrator invented a debt (playthrough 2026-11-07).
            entries.append(f"{c.name}: no chrome, owes nothing")
            continue
        if is_tsukumogami(c):
            tier = selfhood_tier(c.humanity) + (", gone dark" if c.gone_too_far else "")
            entry = f"{c.name}: selfhood {c.humanity} ({tier})"
        else:
            entry = f"{c.name}: humanity {c.humanity} ({humanity_tier(c.humanity)})"
        if c.bodiless:
            entry += ", bodiless: living in a nearby machine"
        if c.chrome:
            entry += ", chrome: " + ", ".join(CHROME[i].name for i in c.chrome)
        if c.installments_owed > 0:
            entry += f", owes {c.installments_owed}, repo clock {c.repo_clock}/6"
        if c.throttled:
            entry += f", throttled: {CHROME[c.throttled].name}"
        if c.pending_repo:
            entry += f", repo crew coming for: {repo_target_name(c.pending_repo)}"
        entries.append(entry[:_CREW_ENTRY_MAX_CHARS])
    return "Crew: " + "; ".join(entries) if entries else ""


def _scene_line(session: Session) -> str:
    parts = []
    if session.location:
        parts.append(session.location[:_SCENE_FIELD_MAX_CHARS])
    if session.scene_mood:
        parts.append(f"mood: {session.scene_mood[:_SCENE_FIELD_MAX_CHARS]}")
    if session.active_objectives:
        recent = session.active_objectives[-_SCENE_MAX_OBJECTIVES:]
        parts.append("objectives: " + "; ".join(o[:_SCENE_FIELD_MAX_CHARS] for o in recent))
    return "Scene: " + " · ".join(parts) if parts else ""


def _voice_line(session: Session) -> str:
    """Who "you" is (CPU soak 2026-11-18 mixed "Rin" and "you"): one player is "you", as single-player CRPG narrators
    (Baldur's Gate 3) and text games do; a shared crew feed names everyone, as a table GM does."""
    names = [c.name for c in session.characters.values()]
    if len(names) == 1:
        return f'Narrate in second person: call {names[0]} "you", never by name. When people speak they may say "{names[0]}".'
    return f'Narrate in third person: call each player character by name ({", ".join(names)}), never "you".' if names else ""


def _build_messages(session: Session, action_text: str, num_ctx: int, voices: str | None = None) -> list[dict]:
    # apply_character_update's player_id is trusted as-is (it legitimately
    # targets a different character than the actor, e.g. damage to a
    # teammate) - but the model was never told what real player_ids exist,
    # so on an early turn (nothing in the log yet to infer one from) it
    # invents a plausible-looking placeholder like "player" instead of the
    # real "p1", and the update silently fails validation. Grounding every
    # turn in the real roster fixes the root cause without narrowing who a
    # future multi-target tool call can address.
    roster = ", ".join(f"{c.player_id} ({c.name})" for c in session.characters.values())
    party = f"Party (use these exact player_ids): {roster}\n\n" if roster else ""
    # [start_combat: {...}]-style lines are tool-execution annotations for the
    # UI, not narrative fact - feeding them back verbatim let the model read
    # its own acknowledgment ("combat start requires...") as evidence combat
    # was actually ongoing, and re-trigger the tool turn after turn.
    narrative = _trim_prose([line for line in session.log if not line.startswith("[")], session)
    verbatim = _select_verbatim_narrative(narrative, num_ctx)
    parts = []
    if session.narrative_summary:
        parts.append(f"Summary of earlier events: {session.narrative_summary}")
    if verbatim:
        parts.append("Recent events:\n" + "\n".join(verbatim))
    # Scene + world notes go last, right before the action - content
    # nearest the end of the prompt carries the most weight (Phase 14
    # spec, SillyTavern World Info insertion-depth precedent).
    scene = _scene_line(session)
    if scene:
        parts.append(scene)
    crew = _crew_line(session)
    if crew:
        parts.append(crew)
    voice = _voice_line(session)
    if voice:
        parts.append(voice)
    parts += [eye for c in session.characters.values() if (eye := craft.line(c))]
    parts.append(present_line(session))
    business = business_line(session)
    if business:
        parts.append(business)
    liked, liked_lines = ratings.example_block(session)
    if liked:
        parts.append(liked)
        # The repeat cut treats the example as already said, so a copy of it is cut like a copied voice line.
        session.voice_lines = [*session.voice_lines, *(t for t in liked_lines if t not in session.voice_lines)]
    avoid = ratings.avoid_line()
    if avoid:
        parts.append(avoid)
    if wants := aims.line(session):  # what each player came for (narrator/aims.py)
        parts.append(wants)
    pacing = director.pacing_line(session)
    if pacing:
        parts.append(pacing)
    if voices is None:  # _run_turn picks once per turn, so a redo keeps the lines the kept reply saw (review 2026-11-22)
        voices = voice_block(session, action_text)
    if voices:
        parts.append(voices)
    here = places.line(session, " / ".join(c.name for c in session.characters.values()))
    if here:
        parts.append(here)
    if pressure := clocks.line(session):  # pressure clocks: shown ones in this district only
        parts.append(pressure)
    remembered = memory.recall_block(session, action_text)  # late, next to the action (Lost in the Middle)
    if remembered:
        parts.append(remembered)
    heard = gossip.heard_lines(session)  # second-hand, so the narrator hedges (Ryan et al.)
    if heard:
        parts.append(heard)
    parts.append(clock.line(session))  # the night clock: the engine owns time, the narrator is told it
    if usual := clock.whereabouts(session, action_text):
        parts.append(usual)
    if session.pending_world_events:
        parts.append("World event: " + " ".join(session.pending_world_events))
    world_budget = int(num_ctx * _WORLD_BUDGET_FRACTION * _CHARS_PER_TOKEN_ESTIMATE)
    scan_text = " ".join([action_text, *session.pending_world_events])
    cards = select_cards(kuroshio(), session, scan_text, world_budget)
    locals_ = locals_line(kuroshio(), session)
    if cards or locals_:
        parts.append("World notes:\n" + "\n".join([*cards, *([locals_] if locals_ else [])]))
    ties = status.told[session.session_id] = pick_ties(session, scan_text)  # the ledger (narrator/ties.py)
    if ties:
        parts.append(ties_text(ties))
    if inner := souls_line(session.present):
        parts.append(inner)
    def content() -> str:
        context = "\n\n".join(parts) + "\n\n" if parts else ""
        return f"{party}{context}Player action: {action_text}"

    room = (num_ctx - _REPLY_TOKENS - _RULES_TOKENS) * _CHARS_PER_TOKEN_MEASURED
    if verbatim and (over := len(content()) - room) > 0:  # the oldest lines go first; the last few always stay
        at = parts.index("Recent events:\n" + "\n".join(verbatim))
        while over > 0 and len(verbatim) > 6:
            over -= len(verbatim.pop(0)) + 1
        parts[at] = "Recent events:\n" + "\n".join(verbatim)
    return [{"role": "user", "content": content()}]


async def _maybe_compact(session: Session, narrator_client: NarratorClient) -> None:
    narrative = [line for line in session.log if not line.startswith("[")]
    verbatim = _select_verbatim_narrative(narrative, narrator_client.num_ctx)
    excluded_count = len(narrative) - len(verbatim)
    if excluded_count < session.narrative_summary_line_count + _RECOMPACT_LINE_THRESHOLD:
        return
    excluded = narrative[:excluded_count]
    try:
        session.narrative_summary = await narrator_client.summarize("\n".join(_cap_for_summarization(excluded)))
        session.narrative_summary_line_count = excluded_count
    except (ValueError, TypeError, httpx.HTTPError, ollama.ResponseError, ConnectionError, KeyError) as e:
        session.log.append(f"[summary error: {e}]")


def _hold_roll(session: Session, player_id: str, tool_args: dict, capped: bool = False) -> str | None:
    # Two-step rolls (Phase 16): don't roll yet - the player rolls next, then
    # the narrator resolves knowing the result. Server-authoritative actor,
    # same as before: never the model's own player_id.
    tool_args["player_id"] = player_id
    try:
        request = RequestRoll(**tool_args)
    except (ValueError, TypeError) as e:
        session.log.append(f"[tool error: {e}]")
        return str(e)
    character = session.characters.get(player_id)
    if character is None:
        session.log.append(f"[tool error: unknown player_id: {player_id!r}]")
        return f"unknown player_id: {player_id!r}"
    if character.bodiless and SKILLS[request.skill].governing_attribute in (Attribute.BODY, Attribute.REFLEXES):
        message = f"{character.name} has no body"
        session.log.append(f"[tool error: {message}]")
        return message
    pending = request.model_dump()
    pending["attribute"] = roll_attribute(request.skill, request.attribute).value  # no Stealth (Presence)
    # A chip's stakes were capped when the chip was made (narrator/suggestions.py): its promise stands.
    effective, difficulty = (request.stakes, STAKES[request.stakes]) if capped else difficulty_for(
        request.stakes, session.recent_stakes)
    session.recent_stakes = (session.recent_stakes + [effective])[-6:]
    pending["difficulty"] = difficulty.name.lower()
    pending["dc"] = difficulty.value
    pending["name"] = character.name
    session.pending_rolls[player_id] = pending
    session.log.append(f"[roll pending: {json.dumps(pending)}]")
    return None


_SING = re.compile(r"\b(?:to|you|her|please|she)\s+(?:\w+\s+)?sings?\b|\bsing\s+(?:for|me|us|something)\b|\bfor a song\b", re.I)


async def handle_action(
    session: Session,
    narrator_client: NarratorClient,
    store: JSONFileSessionStore,
    image_backend: ImageBackend,
    tts_backend: TTSBackend,
    player_id: str,
    message: dict,
) -> None:
    chip = None
    if message.get("chip") is not None:
        chip = next((c for c in session.suggestions.get(player_id, []) if c["id"] == message["chip"]), None)
        if chip is None:
            raise ValueError("those options have expired")
        said = chip["text"]
        message = {**message, "text": f'> You say "{said[1:-1]}"' if said.startswith("“") else said}
    action_text = message.get("text")
    if not isinstance(action_text, str) or not action_text.strip():
        raise ValueError("missing 'text' in action message")
    if len(action_text) > 1000:
        raise ValueError("action text too long")
    character = session.characters.get(player_id)
    if character is not None and chip is None:
        said, speech = unwrap(action_text)
        way = None if speech else skip(said) or there(said, session, player_id)
        if way == "":
            session.log += [f"[ooc question: {character.name}: {said.strip()}]", "[ooc: Where to? Write the name of the place, or tap it on the map.]"]
            return
        action_text = f"> {way}." if way else action_text
    if chip is None and not is_ooc(action_text):
        typed, speech = unwrap(action_text)
        emoji = not speech and tongue.in_emoji(typed)
        other = not emoji and tongue.foreign(typed, tongue.lately(session, player_id))
        plain = await tongue.english(narrator_client, typed) if other or emoji else typed if speech else tongue.without_emoji(typed)
        plain = plain if speech else tongue.bare(session, player_id, plain) or tongue.spell_out(plain)  # "Hola" is a hello too
        if plain != typed:
            session.log.append(f"{tongue.MARK}{player_id}: {typed.strip()}]" if other else f"[in plain words: {typed.strip()}]")
            action_text = action_text.replace(typed, plain, 1)
    cut = apart.enter(session, player_id, unwrap(action_text)[0])
    stood = {"place": session.location, "present": list(session.present)}
    if character is not None and first_job.decline(session, player_id, action_text) and (re.match(r"\W*(?:I )?(?:text|message|call|phone)\b", action_text, re.I)
                                      or "Jun Arakawa" not in session.present and first_job.only_no(unwrap(action_text)[0])):
        # Said by phone, and Jun has answered: "Jun Arakawa isn't here" stood right under his own text (live, 2027-01-02).
        session.log.insert(len(session.log) - 1, f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]")
        return
    taken = character is not None and not is_ooc(action_text) and first_job.accept(session, player_id, unwrap(action_text)[0])
    if taken and "Jun Arakawa" not in session.present and not destination(action_text):
        session.log.insert(len(session.log) - 1, f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]")
        return
    if character is not None and chip is None and not is_ooc(action_text):
        aims.hear(session, player_id, unwrap(action_text)[0])
        missing.hear(session, player_id, unwrap(action_text)[0])
    if character is not None and not is_ooc(action_text) and (asked := room.invite(session, player_id, action_text)) and asked[1]:
        session.log += [f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]", f"[phone: {asked[0]}: {asked[1]}]"]
        return
    if character is not None and not is_ooc(action_text) and (mail := calls.family(session, player_id, action_text) or ooc.texts(session, player_id, unwrap(action_text)[0])):
        who, words = mail
        await handle_text(session, narrator_client, player_id, {"to": who, "text": words[:MAX_TEXT]})
        reply = next((m for m in session.phone[player_id]["threads"][who][-1:] if m["sender"] == who and m["text"]), None)
        session.log.append(f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]")
        session.log.append(f"[phone: {who}: {reply['text']}]" if reply else f"[ooc: Sent. {who.split()[0]} will answer on your phone as the story goes on.]")
        memory.remember(session, who, f"{character.name} told them by text: {words[:140]}", memory.NOTABLE)
        if reply:
            reply["read"] = True  # it stands right here
        return
    if character is not None and not is_ooc(action_text) and (line := calls.office(action_text)):
        session.log += [f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]", f"[phone: {line[0]}: {line[1]}]"]
        return
    quick = quick_answer(session, player_id, action_text) if character is not None and chip is None else None
    if quick is not None:
        session.log.append(f"[ooc question: {character.name}: {unwrap(action_text)[0].strip()}]")
        session.log.append(f"[ooc: {quick}]")
        return
    if is_ooc(action_text):
        # Out of character (dry run 2026-11-06): a help-desk answer, kept out of the story and the narrator's context.
        who = character.name if character else player_id
        session.log.append(f"[ooc question: {who}: {unwrap(action_text)[0].strip()}]")
        session.log.append(f"[ooc: {await answer_ooc(narrator_client, action_text)}]")
        return
    if player_id in session.pending_rolls:
        raise ValueError("roll first")
    arrival = ""
    if chip is not None and (back := aims.back_to(session, player_id, action_text)):
        arrival = f"\n\nEngine: {character.name} has left {session.location} and is at {back} now. Start there; the last scene is over."
        session.location = back
        session.log.append(f"[moved: {back} (action)]")
        session.pending_chrome_offers.pop(player_id, None)
    opened = own.opens(session, player_id, action_text) if not unwrap(action_text)[1] else ""
    own.rename(session, player_id, action_text)
    looking = crimescene.looks(session, action_text)
    rejoin = apart.join(session, player_id, action_text)
    visiting = None if opened or looking or unwrap(action_text)[1] else calls.visit(session, player_id, action_text)
    going = None if opened or looking else rejoin or (calls.HOME if visiting and session.location != calls.HOME else None) or own.going(session, player_id, action_text) or destination(action_text) or found.going(session, action_text) or found.heads(session, action_text)
    crossing = None if going or opened or looking else ferry(action_text, session.location)
    going = going or crossing
    own_room = home(action_text, character.lifepath) if character is not None and not going and not opened and not looking else None
    if own_room and (bed := climb.home(session, player_id)):
        own_room = bed[0]
    going = going or own_room or (None if opened or looking else visit(action_text, session.location))
    if not going and not opened and not looking and not unwrap(action_text)[1]:
        going = first_job.from_afar(session, player_id, unwrap(action_text)[0]) or seek(unwrap(action_text)[0], session)
        if not going and not session.in_combat and not episode.on(session):
            going = outside(unwrap(action_text)[0], session.location)
    notices = makeover.noticed(session, player_id)
    restyled = "" if unwrap(action_text)[1] or opened or looking else makeover.hear(session, player_id, unwrap(action_text)[0], going or session.location)
    handover = "" if unwrap(action_text)[1] else first_job.step(session, player_id, unwrap(action_text)[0], going or session.location)
    trade = opened or restyled or ("" if going or handover else own.serves(session, player_id, unwrap(action_text)[0])) or (
        "" if handover or character is None else missing.step(session, player_id, unwrap(action_text)[0], going or session.location)) or (
        "" if handover or unwrap(action_text)[1] or going and going != session.location else hands.gives(session, player_id, unwrap(action_text)[0]))
    gone = not handover and first_job.speaks_of_case(session, action_text)
    if chip is None and character is not None and not handover and not gone and not trade and not climb.tries(session, player_id, action_text) and not episode.risky(session, action_text, player_id):  # a chip is the engine's own offer; a typed action may invent things
        typed, speech = unwrap(action_text)  # words said or thought claim nothing: a lie is for the dice
        needs = possible.Needs() if speech or looking else await possible.check(narrator_client, session, player_id, pets.without(typed),
                                                                     moved=going is not None)
        if given := "" if speech or looking else hands.gone(session, player_id, typed):
            needs.missing[:] = [given]
        if needs.missing:  # answered like a rules question: no turn spent, and nothing for the narrator to play along with
            session.log.append(f"[not possible: {' '.join(needs.missing)}]")
            session.log.append(f"[ooc question: {character.name}: {typed.strip()}]")
            session.log.append(f"[ooc: {possible.answer(needs.missing, typed)}]")
            return
        possible.keep_everyday(session, player_id, needs.everyday)
    session.suggestions.pop(player_id, None)
    session.log.append(f"[action source: {'chip' if chip else 'typed'}]")
    if character is not None:
        for event in tick_debt(character):
            session.pending_world_events.append(event)
            session.log.append(f"[torite: {event}]")
            _saeko_text(session, player_id, character, event)
    # The engine moves the player before the narrator runs, so a narrator timeout can't lose the move (soak run 5).
    if going and going != session.location:
        if session.location:  # the playtest's narrator went on with the scene the player had just left
            arrival = f"\n\nEngine: you have left {session.location} and arrive at {going} now. Start there; the last scene is over."
        if own_room:
            place = bed[1] if (bed := climb.home(session, player_id)) else f"their own small room in the {going}: a bed, a few things of their own, the city outside"
            arrival += (f"\n\nEngine: this is where {character.name} sleeps: {place}. They are alone; nobody else speaks. Show one small thing that is theirs.")
        if crossing:
            arrival += f"\n\n{FERRY_NOTE}"
        session.location = going
        session.log.append(f"[moved: {going} (action)]")
        promises.arrived(session, going)
        session.pending_chrome_offers.pop(player_id, None)  # the seller stayed behind
    if trade:
        arrival += f"\n\n{trade}"
    if broke := first_job.tamper(session, player_id, unwrap(action_text)[0]):
        arrival += f"\n\n{broke}"
    if handover:
        arrival += f"\n\n{handover}"
    elif gone:
        arrival += f"\n\nEngine: {_PAID_ALREADY} Nobody else is carrying it, and nothing changes hands now."
    if handover:
        chip = None
        must_roll, no_roll, roll_skill = False, True, None
    elif chip is not None and chip["skill"]:
        must_roll, no_roll, roll_skill = True, False, None
    elif chip is not None:
        must_roll, no_roll, roll_skill = False, True, None
    else:
        risky, roll_skill = await assess(narrator_client, action_text) if character is not None else (None, None)
        must_roll, no_roll = risky is True, risky is False
        # "I ask Mei Lan who hacked Mitsu's feed" rolled Hacking, and lost twice (beginner replay, 2026-12-30): a plain question is no gamble.
        if must_roll and asks(action_text) and (plain := mysteries.telling(session, action_text, going=bool(arrival))) and plain.who:
            must_roll, no_roll, roll_skill = False, True, None
    if not handover and (chip is None or not chip["skill"]) and aims.risky(session, action_text):
        must_roll, no_roll, roll_skill = True, False, roll_skill or "stealth"
    if trade and not (chip and chip["skill"]):
        must_roll, no_roll = False, True  # their own counter is no gamble
    if felt.over(session) and not session.in_combat and not going:
        if risk._BLOW.search(action_text):
            must_roll, no_roll = False, True
    decider = chip if chip is not None and chip["skill"] else None
    if climb.risky(session, player_id, action_text):
        must_roll, no_roll = True, False
        decider = decider or climb.roll(session, player_id, action_text, roll_skill)  # a suggestion rolls what it promised
    elif climb.tries(session, player_id, action_text):
        must_roll, no_roll = False, True
    if skill := episode.risky(session, action_text, player_id):
        must_roll, no_roll = True, False
        decider = decider or episode.roll(session, character, action_text, roll_skill)
    scene = climb.prepare(session, player_id) or episode.prepare(session, action_text, player_id) or crimescene.prepare(session, action_text)
    if scene:
        must_roll, no_roll = False, True
    touched = table.touched(session, player_id, action_text) if not going else None
    if friend := touched or table.spoken_to(session, player_id, action_text):
        must_roll, no_roll = False, True  # two players talking is no gamble, and nobody else's question
    aside = table.touch_note(session, player_id, friend) if touched else table.between_players(session, player_id, friend) if friend else ""  # not in arrival: that being empty means nobody went anywhere
    aside += possible.grand(unwrap(action_text)[0]) + apart.note(session, player_id, cut) + loot.note(session, player_id) + ("" if restyled else notices + makeover.where(session, unwrap(action_text)[0]) + makeover.advice(session, player_id, unwrap(action_text)[0]))
    if not session.in_combat and not trade and not handover:
        aside += "" if not visiting and room.inside(session, player_id) else calls.at_home(session, player_id, visiting)  # Mom may sit in the player's room, too
        aside += pets.note(session, player_id, unwrap(action_text)[0])
        if pets.wishes(unwrap(action_text)[0]):
            must_roll, no_roll = False, True  # "can we find a dragon" was a Perception roll, and no dragon (live, 2027-01-02)
    at_home = not trade and not handover and not opened and not visiting and not session.in_combat and not unwrap(action_text)[1] and (own_room or not (going and arrival)) and room.note(session, player_id, action_text, arriving=bool(own_room))
    if at_home:
        if not own_room:
            room.alone(session, player_id, action_text)
        aside += at_home
    kind = "" if trade or handover or opened else kindness.note(session, player_id, unwrap(action_text)[0])
    aside += kind or ("" if trade or handover or opened or at_home or calls.with_family(session, player_id) or not (session.present or meal.tune(session, action_text) or meal.made(session, action_text)) else meal.note(session, player_id, action_text))
    if not unwrap(action_text)[1] and goes_to_sleep(session, unwrap(action_text)[0]):  # "They don't sleep. They wait.", and then the new night (live, 2027-01-02)
        aside += f"\n\nEngine: {character.name} falls asleep in this scene and sleeps until the next evening. End there; nothing wakes them."
    aside += "" if must_roll or handover or opened or session.in_combat or unwrap(action_text)[1] else promises.keep(session, player_id, unwrap(action_text)[0])
    if taken and "Jun Arakawa" in session.present and not going:
        must_roll, no_roll = False, True
        aside += f"\n\nEngine: {character.name} {first_job.TAKEN}. Jun is pleased and doesn't show it. He says: \"{first_job.AGREED}\""
    if felt.over(session) and not session.in_combat and not going:
        aside += f"\n\n{felt.OVER_NOW}"
    if rejoin:
        aside += f"\n\nEngine: {character.name} finds their friend here, where the friend's scene was going on. Show them meeting in one sentence."
        cut = ""  # the scene left behind needs no title
    if cut and not going:  # "Meanwhile, in Ikebe Low." for somebody who is just leaving it (live, 2027-01-01)
        session.log.append(cut)
    aside += "" if handover or opened else byline.note(session, player_id, action_text)
    aside += table.still_failed(session, player_id) if not going and not trade and not handover else ""
    told = scene or (None if must_roll or handover or trade or friend else mysteries.telling(session, action_text, going=bool(arrival)))
    if told is None and not friend and not handover and not trade and not (chip and chip["skill"]) and (
            told := mysteries.offer(session, action_text, going=bool(arrival))):
        must_roll, no_roll = False, True  # asking for work is no gamble: a thief lost the roll and got no job (test game 2026-12-29)
    if told:
        arrival += f"\n\n{told.note}"
    song = bool(_SING.search(action_text)) and ("Mei Lan" in session.present or bool(re.search(r"\bmei\b", action_text, re.I)))
    if song:
        must_roll, no_roll = False, True
    elif not told and not friend and not must_roll and not handover and not trade and asks(action_text):
        arrival += f"\n\n{ANSWER}"
    care = felt.wants_care(session, player_id, action_text, session.location)
    if care:
        must_roll, no_roll = False, True
        arrival += f"\n\n{felt.care_note(character.name)}"
    if song:
        arrival += ("\n\nEngine: Mei Lan sings now, no price asked. Describe her voice and the room while she sings. She says nothing "
                    "this turn: the words of the song are added after yours.")
    await _run_turn(
        session, narrator_client, store, image_backend, tts_backend, player_id,
        prompt_text=f"{action_text}{arrival}{aside}\n\n{RISK_INSTRUCTION}" if must_roll else f"{action_text}{arrival}{aside}",
        actor_line=f"{player_id}: {action_text}", allow_roll=True, referee_action=action_text, must_roll=must_roll,
        no_roll=no_roll, roll_skill=roll_skill, chip_roll=decider if must_roll else None,
        handover=handover, told=told,
    )
    if own_room and session.location == own_room:
        session.present = missing.along(session)  # "the last time you saw Hachi", thought in bed, put her in the bedroom (live, 2026-12-31)
        missing.came_home(session, player_id)
    if care:
        felt.heal(session, player_id)
    if song:
        felt.sing(session)
    felt.beaten(session, player_id)
    apart.settle(session, player_id, stood, action_text)


# Role words that mark an unnamed extra (playthrough 2026-11-07: "scarred ganger" became a phone contact).
_EXTRAS = {"ganger", "gangers", "guard", "guards", "enforcer", "enforcers", "man", "woman", "boy", "girl", "kid",
           "vendor", "bartender", "clerk", "doorman", "cop", "officer", "stranger", "worker", "dockworker", "biker",
           "voice", "crowd", "driver", "thug", "goon", "customer", "patron", "drunk", "nurse", "medic", "bouncer"}


def _is_a_name(speaker: str) -> bool:
    """A named person ("Kuroda", "Mama Sato"), not an extra ("scarred ganger", "The Doorman")."""
    words = speaker.strip().split()
    return bool(words) and all(w[:1].isupper() for w in words) and not any(w.lower() in _EXTRAS for w in words)


_IMAGE_EVERY = 6


def _image_allowed(session: Session) -> bool:
    """New scene images only where no approved art exists, and at most one per _IMAGE_EVERY player turns
    (playthrough 2026-11-07: six off-style images in 14 turns, one of them a "clinic" that looked like a spaceship)."""
    if location_art(session.location):
        return False
    actors = tuple(f"{pid}: " for pid in session.characters)
    turns = 0
    for line in reversed(session.log):
        if line.startswith("[image: "):
            return turns >= _IMAGE_EVERY
        if actors and line.startswith(actors):
            turns += 1
    return True


def _is_player_voice(session: Session, speaker: str) -> bool:
    s = speaker.strip().lower()
    return s == "you" or any(s in (c.name.strip().lower(), c.player_id.strip().lower()) for c in session.characters.values())


async def _log_narration(session, response, store, tts_backend, player_id) -> str:
    """Logs and voices the response's segments; returns the narration text that was kept."""
    texts: list[str] = []
    prose = " ".join(seg.text for seg in response.narration if seg.speaker == "narrator")
    for i, segment in enumerate(response.narration):
        if not _FACE.sub("", segment.text).strip():  # later cuts can leave the face alone: "Neutral." (test game 2026-12-27)
            continue
        if segment.speaker != "narrator" and _is_player_voice(session, segment.speaker):
            session.log.append(f"[voice filtered: {segment.speaker}]")
            continue
        line = segment.text if segment.speaker == "narrator" else f"{segment.speaker}: {segment.text}"
        if segment.speaker != "narrator" and _is_a_name(segment.speaker):
            known = phone_of(session, player_id)["contacts"]
            if not find_contact(known, segment.speaker) and not pets.is_one(session, segment.speaker):  # a robot dog has no phone; "Saeko" is Saeko Kirigaya, not a stranger
                add_contact(session, player_id, segment.speaker.strip())
        texts.append(line)  # with the speaker, so the referee can tell narration from what NPCs say
        session.log.append(line)
        if segment.speaker != "narrator" and segment.mood:  # the stage portrait's face; readers skip bracket lines
            session.log.append(f"[mood: {segment.mood}]")
        log_index = len(session.log)
        sure = None if segment.speaker == "narrator" else speakers.gender(session, segment.speaker, prose)
        voice = assign_voice(session, segment.speaker, sure or segment.gender, tts_backend.voices, sure=bool(sure))
        try:
            relative_path = f"audio/{session.session_id}/{log_index}-{i}.wav"
            output_path = store.directory / relative_path
            words = None
            if hasattr(tts_backend, "perform"):
                part = speakers.cast(segment.speaker)
                try:
                    audio_bytes, words = await tts_backend.perform(segment.text, part.get("voice", voice), part.get("speed", 1.0))
                except ValueError as e:  # an older speech server: the plain voice still reads it
                    session.log.append(f"[audio note: {e}]")
                    audio_bytes = await tts_backend.synthesize(segment.text, voice)
            else:
                audio_bytes = await tts_backend.synthesize(segment.text, voice)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(audio_bytes)
            if words:  # the page lights up each word as it is read
                output_path.with_suffix(".json").write_text(json.dumps(words))
            session.log.append(f"[audio: {relative_path}]")
        except (ValueError, TypeError, OSError) as e:
            session.log.append(f"[audio error: {e}]")
    return "\n".join(texts)


def _in_fiction_refusal(session, response, player_id, allow_roll) -> str | None:
    """The engine refusal worth a redo: a bodiless character asked to roll a physical skill."""
    if not allow_roll or response.tool != "request_roll":
        return None
    character = session.characters.get(player_id)
    if character is None or not character.bodiless:
        return None
    try:
        request = RequestRoll(**{**response.tool_args, "player_id": player_id})
    except (ValueError, TypeError):
        return None
    if SKILLS[request.skill].governing_attribute in (Attribute.BODY, Attribute.REFLEXES):
        return f"{character.name} has no body"
    return None


# Mei Lan was asked who taught her to sing and offered neon ink (live, 2026-12-28): an offer answers someone who asks.
_CHROME_TALK = re.compile(r"chrome|cyber|implant|augment|upgrade|install|\bbuy|\bsell|for sale|on offer|neon ink|\bparts?\b|\bware\b", re.I)


def _apply_tool(session, response, player_id, allow_roll, roll_skill: str | None = None, scene: str = "",
                story: str | None = None) -> None:
    """Runs the narrator's tool call; an engine refusal is logged as a tool error."""
    if response.tool is None:
        return
    tool_args = dict(response.tool_args)
    # A move needs the place named in the action or the narrator's own prose, as for the referee (soak 2026-11-21
    # turn 8: update_world took Rin out of the izakaya to Ikebe Low while she was talking to Mama Sato).
    where = tool_args.get("location") if response.tool == "update_world" else None
    if where and wanders(scene.partition("\n")[0], session.location, known_place(where)):
        session.log.append(f"[update_world: location {where} is another district and the action did not ask to move, ignored]")
        tool_args["location"] = where = None
    if where and known_place(where) not in (session.location, *places_in(
            "\n".join(line for line in scene.splitlines() if not _SPEECH.match(line)))):
        session.log.append(f"[update_world: location {where} not in the scene, ignored]")
        tool_args["location"] = None
    if tool_args.get("add_objectives"):  # "Daichi Tanabe: the alley" is a note, not something to do (test game 2026-12-27)
        tool_args["add_objectives"] = [o for o in tool_args["add_objectives"] if ":" not in o]
        if aims.calm(session):  # an evening of looking around isn't handed errands (the owner's game, 2026-12-29)
            tool_args["add_objectives"] = [o for o in tool_args["add_objectives"] if aims.took_up(o, scene.partition("\n")[0])]
    if tool_args.get("remove_objectives"):
        tool_args["remove_objectives"] = [o for o in tool_args["remove_objectives"] if in_scene(o, scene)]
    if story is not None and tool_args.get("add_inventory"):  # only what the story showed, not what the player claimed
        invented = [i for i in tool_args["add_inventory"] if not possible.shown(str(i), story)]
        if invented:
            session.log.append(f"[not possible: {', '.join(map(str, invented))} never appeared in the story]")
            tool_args["add_inventory"] = [i for i in tool_args["add_inventory"] if i not in invented]
    if response.tool == "request_roll":
        if allow_roll:
            if roll_skill:
                tool_args["skill"] = roll_skill  # the risk check's pick (narrator/risk.py)
            _hold_roll(session, player_id, tool_args)
        else:
            session.log.append("[roll skipped: another roll asked during a roll result]")
        return
    try:
        if response.tool == "offer_chrome" and scene and not _CHROME_TALK.search(scene.partition("\n")[0]):
            session.log.append("[offer_chrome: nobody was talking about chrome, ignored]")
            return
        result = execute_tool(session, response.tool, tool_args)
        session.log.append(f"[{response.tool}: {result}]")
    except (ValueError, TypeError) as e:
        session.log.append(f"[tool error: {e}]")


async def _again(client: NarratorClient, messages: list[dict], first):
    """Ask once more for something better. If that reply is cut off or never comes, the first one stands: a whole turn was
    lost over a redo (test night 2026-12-29). Not for refusals: there the first reply must never be shown."""
    try:
        return await client.respond(messages)
    except (ValueError, httpx.HTTPError, ConnectionError, ollama.ResponseError):
        return first


async def _run_turn(
    session: Session,
    narrator_client: NarratorClient,
    store: JSONFileSessionStore,
    image_backend: ImageBackend,
    tts_backend: TTSBackend,
    player_id: str,
    prompt_text: str,
    actor_line: str | None,
    allow_roll: bool,
    referee_action: str | None = None,
    must_roll: bool = False,
    no_roll: bool = False,
    roll_skill: str | None = None,
    chip_roll: dict | None = None, unhurt: bool = False, decided: str = "", handover: str = "", told: "mysteries.Telling | None" = None,
    plain: str = "",  # said by the engine when the storyteller only repeats itself
) -> None:
    # Events are shown once, but only dropped after the narrator actually
    # responded; events queued during the turn survive to the next one.
    call_in(session)  # before shown_events, so a promise called in is shown this turn
    # Only the turn the player acted in: a roll's follow-up turn re-sends the same text (review 2026-11-23).
    mark = len(session.log)
    if actor_line is not None and referee_action and (waited := clock.wait(session, referee_action)):  # before shown_events: a daybreak shows now
        session.pending_world_events.append(waited)
    # The wait's clock lines go after the actor line, so a wait across daybreak stays in the night it began
    # (review 2026-11-24: the recap filed "I wait until evening" under the next night).
    wait_lines, session.log[mark:] = session.log[mark:], []
    health_before = c.health if (c := session.characters.get(player_id)) else 0
    points_before = c.unspent_skill_points if c else 0
    shown_events = list(session.pending_world_events)
    if referee_action:
        prompt_text += table.note(session, player_id)
        by_themselves = told is None and not handover and not must_roll and not session.in_combat and table.alone(session, player_id, referee_action)
        prompt_text += table.ALONE if by_themselves else ""
    came = session.location != session.cast_location
    refresh_cast(session, referee_action or prompt_text)  # the action may already have moved the player
    if came:
        apart.meet(session)
    voices = voice_block(session, prompt_text)
    messages = _build_messages(session, prompt_text, narrator_client.num_ctx, voices)
    prompt_used = messages[0]["content"]  # what a rating of this turn is saved with (redos only add an engine note)
    response = await narrator_client.respond(messages)
    del session.pending_world_events[:len(shown_events)]

    # The narrator's roll doesn't matter on a chip turn, so neither does its refusal.
    refusal = None if chip_roll else _in_fiction_refusal(session, response, player_id, allow_roll)
    if refusal is None and must_roll and response.tool != "request_roll":
        # Risky (narrator/risk.py) but resolved without a roll: redo once, nothing logged yet. A second miss stands.
        session.pending_world_events[:0] = shown_events
        retry_prompt = f"{prompt_text}\n\nEngine: you resolved it without a roll. Narrate only the set-up and call request_roll."
        messages = _build_messages(session, retry_prompt, narrator_client.num_ctx, voices)
        response = await _again(narrator_client, messages, response)
        del session.pending_world_events[:len(shown_events)]
    elif refusal is None and no_roll and response.tool == "request_roll":
        # Plainly not risky but the narrator asked for a roll (live: "what's good tonight?" -> Persuasion): redo once.
        session.pending_world_events[:0] = shown_events
        messages = _build_messages(session, f"{prompt_text}\n\n{NO_ROLL}", narrator_client.num_ctx, voices)
        response = await _again(narrator_client, messages, response)
        del session.pending_world_events[:len(shown_events)]
        if response.tool == "request_roll":  # the check said plain: no roll, whatever the narrator wants (playthrough)
            response.tool_call = _NoTool()
    if refusal is not None:
        # Redo once (Phase 18), decided before anything is logged or voiced: the
        # refused narration is never shown; narrate again with the refusal as fact.
        session.pending_world_events[:0] = shown_events
        retry_prompt = f"{prompt_text}\n\nEngine: {refusal}. That does not happen - narrate the attempt failing or not being possible."
        messages = _build_messages(session, retry_prompt, narrator_client.num_ctx, voices)
        response = await narrator_client.respond(messages)
        del session.pending_world_events[:len(shown_events)]

    if prompt_text.startswith("Engine: opening scene"):  # strangers only; Daichi had a line in 5 of 160 openings (2027-01-01)
        for seg in response.narration:
            if any(seg.speaker == n.name for n in kuroshio().npcs):
                seg.speaker = "stranger"

    # Beginner playtest 2026-12-27: "Who has work?" in Ikebe Low walked the player to the docks, where Jun and Hachi
    # answered. Redo once; after that their lines are dropped below and the move is refused in _apply_tool.
    if referee_action and session.location:
        absent = absent_speakers(session, referee_action, [s.speaker for s in response.narration])
        moved = response.tool_args.get("location") if response.tool == "update_world" else None
        # Asked where to buy a coat, he named the shop: an answer, not a walk. It was thrown away twice (live, 2027-01-02). _apply_tool refuses the move.
        told_where = re.search(r"\bwhere\b", referee_action, re.I)
        if absent or not told_where and wanders(referee_action, session.location, known_place(moved)):
            session.pending_world_events[:0] = shown_events
            gone = f"{' and '.join(absent)} {'is' if len(absent) == 1 else 'are'} not here and can't speak. " if absent else ""
            redo = (f"{prompt_text}\n\nEngine: the player is still at {session.location} and did not leave. {gone}"
                    "Answer the action here, with who and what is here.")
            session.log.append(f"[stay redo: {', '.join(absent) or moved}]")
            response = await _again(narrator_client, _build_messages(session, redo, narrator_client.num_ctx, voices), response)
            del session.pending_world_events[:len(shown_events)]

    opening = _opening(response)
    if opening and opening in _recent_openings(session):
        # Soak run 5: 10 of 33 turns reused an earlier opening. Redo once; a second repeat loses that sentence.
        session.pending_world_events[:0] = shown_events
        redo = (f"{prompt_text}\n\nEngine: don't open with \"{opening}...\" - that opening was already used. "
                "Start with what the action causes.")
        response = await _again(narrator_client, _build_messages(session, redo, narrator_client.num_ctx, voices), response)
        del session.pending_world_events[:len(shown_events)]
        if _opening(response) in _recent_openings(session):
            _drop_opening(response)

    cut = None
    rolling = chip_roll is not None  # the outcome check guards a chip's set-up even when the narrator asked no roll
    if allow_roll and refusal is None and (response.tool == "request_roll" or rolling):
        # The set-up must stop before the dice decide (narrator/risk.py): redo once, then cut at the outcome.
        action = referee_action or prompt_text
        quote = await leaked_outcome(narrator_client, action, _prose(response))
        if quote:
            session.pending_world_events[:0] = shown_events
            redo = f"{prompt_text}\n\n{outcome_redo(quote)}"
            retry = await _again(narrator_client, _build_messages(session, redo, narrator_client.num_ctx, voices), response)
            del session.pending_world_events[:len(shown_events)]
            if retry.tool == "request_roll" or rolling:   # a redo that drops the roll keeps the first set-up
                response = retry
            quote = await leaked_outcome(narrator_client, action, _prose(response))
            if quote and cut_at_outcome(response, quote):
                cut = quote

    for seg in response.narration:
        seg.speaker = speakers.whole_name(session, seg.speaker)
    _split_prose_from_speech(response, session)
    _not_for_the_player(response, session)
    _drop_tool_lines(response)
    _tidy(response)
    spoke = [seg.speaker for seg in response.narration if seg.speaker in session.present]
    first = response.narration[0].model_copy() if response.narration else None
    if _drop_repeated_lines(response, session):
        # Soak 2026-11-22 turn 33: the roll's whole outcome was Wataru's line from turn 30. Redo once for new words,
        # keeping this turn's tool decision; a second all-repeat stands.
        session.pending_world_events[:0] = shown_events
        redo = f"{prompt_text}\n\nEngine: that reply only repeated earlier lines word for word. Say what happens now, in new words."
        retry = await _again(narrator_client, _build_messages(session, redo, narrator_client.num_ctx, voices), response)
        del session.pending_world_events[:len(shown_events)]
        _split_prose_from_speech(retry, session)
        _not_for_the_player(retry, session)
        _drop_tool_lines(retry)
        _tidy(retry)
        session.log.append("[repeat redo]")
        if not _drop_repeated_lines(retry, session):
            response.narration[:] = retry.narration
        else:  # soak 2026-11-22 turn 26: both copied turns 24-25 and all three lines stood; keep one stale sentence
            first = response.narration[0] if response.narration else first
            if plain:
                response.narration[:] = [NarrationSegment(speaker="narrator", text=plain)]
            elif first:
                first.text = _SENTENCE.split(first.text.strip())[0]
                response.narration[:] = [first]
    if allow_roll and refusal is None and (response.tool == "request_roll" or rolling) or "failed and stays failed" in prompt_text:
        _not_there_yet(response, session.characters[player_id].name if player_id in session.characters else "You")
    if referee_action:
        table.keep_to_turn(session, player_id, referee_action, response.narration)
        if "you have left" in prompt_text or "has left" in prompt_text:
            table.left_behind(session, referee_action, response.narration)
        if by_themselves:
            table.leave_be(session, response.narration)
        table.no_guessed_gender(session, response.narration)
        if friend := table.touched(session, player_id, referee_action) or table.spoken_to(session, player_id, referee_action):
            table.only_the_room(session, player_id, friend, response.narration)
            if table.touched(session, player_id, referee_action):
                table.show_touch(session, player_id, referee_action, response.narration)
            spoke = []
    _drop_echo(response, referee_action)
    _drop_refrains(response, session)
    _drop_similes(response, session)
    for seg in response.narration:
        seg.text = (seg.text if _is_player_voice(session, seg.speaker) else speakers.she_or_he(their_own(session, seg.speaker, seg.text), session)) if seg.speaker != "narrator" else not_the_players(session, seg.text)
    for seg in response.narration if referee_action else []:  # a line lost here is asked for again below
        if seg.speaker != "narrator":
            seg.text = people.own_name(session, seg.speaker, not_a_stranger(session, seg.speaker, seg.text), referee_action)
            if missing.words_from_a_pet(session, seg.speaker, seg.text):
                seg.text = ""
            if not only_words(seg.text.lstrip("'‘\"“ "), referee_action):  # "Tetsu: 'You hit him again." (live, 2026-12-31)
                seg.text = ""
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]
    if plain and felt.OVER in prompt_text and not felt.DOWN_NOW.search(" ".join(seg.text for seg in response.narration if seg.speaker == "narrator")):  # told it was over, and he only tightened his grip (live, 2026-12-31)
        response.narration[:] = []
    if plain and len(_prose(response).split()) < 8:  # "Something is still running." was the whole fight (live, 2026-12-31)
        response.narration[:] = []
    if makeover.NOBODY_ELSE in prompt_text and makeover.SHOP not in " ".join(seg.text for seg in response.narration):
        response.narration.append(NarrationSegment(speaker="narrator", text=makeover.SIGN))
    if plain and not response.narration:
        response.narration.append(NarrationSegment(speaker="narrator", text=plain))
    if referee_action and not re.search(r"\b(?:go|walk|head|return|travel|come back|run)\b", referee_action, re.I):
        _already_here(response, session)
    if decided:
        _drop_decided(response, decided)
    if spoke and not decided and ANSWER not in prompt_text and referee_action and not _someone_speaks(response):
        # Their only line was an old one and went: they still say something, in new words.
        if (line := await answer(narrator_client, session, spoke[0], referee_action)) and not _said_before(session, spoke[0], line):
            response.narration.append(NarrationSegment(speaker=spoke[0], text=line))
            _tidy(response)
            session.log.append(f"[answered: {spoke[0]}]")
    if referee_action and not must_roll and not told and response.tool != "request_roll":
        silent = _left_unsaid(session, referee_action, response)
        if silent and (line := await answer(narrator_client, session, silent, referee_action)) and not _said_before(session, silent, line):
            response.narration[:] = [seg for seg in response.narration if seg.speaker == "narrator" or speakers.known(seg.speaker)]
            response.narration.append(NarrationSegment(speaker=silent, text=line))
            _tidy(response)
            session.log.append(f"[answered: {silent}]")
    if kindness.MARK in prompt_text:
        trouble = prompt_text.split(kindness.MARK + ": ", 1)[1].split(". ", 1)[0]
        for seg in response.narration:
            if seg.speaker == "narrator" or _is_player_voice(session, seg.speaker):
                continue
            seg.text = kindness.only_theirs(seg.text)
            if speakers.known(seg.speaker) and asks(referee_action or "") and kindness.them(session, trouble):
                seg.text = ""  # "I ask what she will do tomorrow", and Mama Sato told of her own plans (live, 2027-01-02)
            if not speakers.known(seg.speaker):
                name = kindness.whose(session, trouble, seg.speaker)
                seg.speaker, seg.text = name or seg.speaker, seg.text if name else ""
        who = kindness.them(session, trouble) or next((seg.speaker for seg in response.narration if seg.text.strip() and seg.speaker != "narrator" and not speakers.known(seg.speaker)), "stranger")
        response.narration[:] = [seg for seg in response.narration if seg.text.strip()]
        if not _someone_speaks(response):
            if line := await answer(narrator_client, session, who, referee_action or "", card=f"An ordinary person of this city, unhappy tonight: {trouble}. You talk plainly about that and nothing else."):
                response.narration.append(NarrationSegment(speaker=who, text=line))
    if session.location == calls.HOME and calls.with_family(session, player_id):
        for seg in response.narration:
            seg.text = calls.homely(seg.text, referee_action or "") or ("" if seg.speaker == "narrator" else "Eat something first. It's still warm.")
    if room.MARK in prompt_text:
        room.quiet(session, player_id, response, referee_action or "")
        guest = next((n for n in session.present if room.welcome(session, player_id, n, referee_action or "")), None)
        if guest and not _someone_speaks(response) and (line := meal.only_dinner(await answer(narrator_client, session, guest, referee_action or "", note=room.GUEST), session.present)):
            response.narration.append(NarrationSegment(speaker=guest, text=line))
        if not response.narration:
            response.narration.append(NarrationSegment(speaker="narrator", text=room.QUIET))
    if meal.calm(prompt_text):
        ask, plain = meal.word(prompt_text)
        here = [*session.present, *re.findall(r"\w+", session.location or "")]
        for seg in [*response.narration]:
            seg.text = meal.only_dinner(seg.text, here)
            if seg.text or seg.speaker == "narrator":
                continue
            seg.text = meal.only_dinner(await answer(narrator_client, session, seg.speaker, referee_action or "", note=ask), here)
            if not seg.text:
                seg.text = plain if plain not in "\n".join(session.log[-40:]) else ""
        response.narration[:] = [seg for seg in response.narration if seg.text.strip()] or [NarrationSegment(speaker="narrator", text="The last note hangs in the rain. Somebody claps, once, and then someone else." if meal.TUNE in prompt_text else "You look at it for a while. It is yours, and it is done." if meal.ART in prompt_text else "The bowl is warm in your hands. Nobody wants anything from you.")]
    if kindness.CARE in prompt_text:
        for seg in response.narration:
            if seg.speaker != "narrator":
                seg.text = kindness.no_business(seg.text) or seg.text
    if (known := memory.told_name(session, referee_action or "")) and not any(known[1] in seg.text for seg in response.narration):
        response.narration[:] = [*(seg for seg in response.narration if seg.speaker != known[0]), NarrationSegment(speaker=known[0], text=f"{known[1]}. You told me.")]
    if first_job.TAKEN in prompt_text:  # in his own words it was "a dimly lit corridor"
        response.narration[:] = [*(seg for seg in response.narration if seg.speaker != "Jun Arakawa"), NarrationSegment(speaker="Jun Arakawa", text=first_job.AGREED)]
    if (word := promises.kept_to(prompt_text)) and not any(seg.speaker == word[0] and promises.about_it(seg.text, word[1]) for seg in response.narration):
        if (line := await answer(narrator_client, session, word[0], referee_action or "", note=f"They promised you: {word[1]}. They did it, just now. You are glad, in your own way: say so to them, and that they kept their word. No price, no business, no question.")) and promises.about_it(line, word[1]):
            response.narration[:] = [*(seg for seg in response.narration if seg.speaker != word[0]), NarrationSegment(speaker=word[0], text=line)]
            session.log.append(f"[answered: {word[0]}]")
    if makeover.COUNTER in prompt_text and not _someone_speaks(response) and (line := await answer(narrator_client, session, makeover.TAILOR, prompt_text[prompt_text.index(makeover.COUNTER):][:400])):
        response.narration.append(NarrationSegment(speaker=makeover.TAILOR, text=line))
    if ANSWER in prompt_text and not _someone_speaks(response):
        who = asked(session, referee_action or "", going=False) or people.the_one_here(session, referee_action or "")
        if (who in session.present or who in session.people) and (line := await answer(narrator_client, session, who, referee_action or "")) and not _said_before(session, who, line):
            response.narration.append(NarrationSegment(speaker=who, text=line))
            _tidy(response)
            session.log.append(f"[answered: {who}]")
    if ANSWER in prompt_text and (session.present or _SOMEBODY.search(referee_action or "")) and not _someone_speaks(response):
        # Live check 2026-12-28: "Who was at this crane tonight?" and Hachi only stood there. Redo once for the answer.
        session.pending_world_events[:0] = shown_events
        redo = f"{prompt_text}\n\nEngine: nobody answered. The one who was asked speaks now, with something they have not said before."
        if _SOMEBODY.search(referee_action or ""):
            redo += (" It is an ordinary person of the street, called by what they look like (\"woman with a red umbrella\"), nobody with a name. "
                     f"They answer plainly. On their mind tonight: {people.mind(session, referee_action)}.")
        retry = await _again(narrator_client, _build_messages(session, redo, narrator_client.num_ctx, voices), response)
        del session.pending_world_events[:len(shown_events)]
        _split_prose_from_speech(retry, session)
        _not_for_the_player(retry, session)
        _drop_tool_lines(retry)
        _tidy(retry)
        _drop_echo(retry, referee_action)
        session.log.append("[answer redo]")
        if not _drop_repeated_lines(retry, session) and _someone_speaks(retry):
            response.narration[:] = retry.narration
    if (came := own.guest(session, player_id)) and response.tool != "request_roll" and not any(seg.speaker == came[0] for seg in response.narration):
        if line := await answer(narrator_client, session, *came):
            if not any(came[0].split()[-1] in seg.text for seg in response.narration):
                response.narration.append(NarrationSegment(speaker="narrator", text=f"{came[0]} takes the seat at the end, off duty."))
            response.narration.append(NarrationSegment(speaker=came[0], text=line))
            _tidy(response)
            session.log.append(f"[answered: {came[0]}]")
    _drop_repeated_senses(response, session)
    if len(response.narration) > 1:  # "Something waiting." was all that was left of a paragraph (live, 2026-12-31)
        response.narration[:] = [seg for seg in response.narration if seg.speaker != "narrator" or len(seg.text.split()) > 2] or response.narration
    response.narration[:] = [seg for _, seg in keep_away_keepers(session, [(s.speaker, s) for s in response.narration])]
    if not any(seg.text.strip() for seg in response.narration):
        session.log.append(f"[empty reply: tool {response.tool}]")  # soak 2026-11-19 turn 2: cause not yet seen

    if referee_action:
        await _own_words(response, session, narrator_client, referee_action, told.who if told else "")
    for seg in response.narration if told and told.who and told.line else []:  # "singer" gave Mei Lan's job, and became Rika (live, 2026-12-30)
        if seg.speaker not in ("narrator", told.who) and _copies(seg.text, told.line):
            seg.speaker = told.who
    if not mysteries.spoken(session, told, [(s.speaker, s.text) for s in response.narration]):
        # The narrator dodged again: the asked person says it in the words written for them.
        if not told.who and not told.exact:  # what is really there replaces the guess: "You find it in the scrap. The berth is empty."
            response.narration.clear()
        elif told.lead:  # an invented mechanic handed out Goro's job in his own workshop (live, 2026-12-30)
            response.narration[:] = [seg for seg in response.narration if seg.speaker == "narrator" or (seg.speaker != told.who and speakers.known(seg.speaker))]
        elif told.solves or not told.event:  # Jun made up a job of his own first (test game 2026-12-29)
            response.narration[:] = [seg for seg in response.narration if seg.speaker != told.who]
        response.narration.append(NarrationSegment(speaker=told.who or "narrator", text=told.line))
        mysteries.record(session, told)
    if told and told.exact:  # "A machine dragged the body here" was added to the wheel marks (live, 2026-12-30)
        lead_in = next((s for seg in response.narration if seg.speaker == "narrator" and not _copies(seg.text, told.line) for s in _SENTENCE.split(seg.text)[:1]), "")
        response.narration[:] = [NarrationSegment(speaker="narrator", text=t) for t in (lead_in, told.line) if t.strip()]
    if told and told.last:  # the knives lay on the table right after he said they were pawned (night test 2026-12-29)
        at = next((i for i, seg in enumerate(response.narration) if seg.speaker != "narrator" or _copies(seg.text, told.line)), len(response.narration))
        card = next((p.card for p in kuroshio().places if p.name == session.location), "")  # it read the place's own card out (live, 2026-12-29)
        shown = [seg for seg in response.narration[:at] if not (told.scene and _copies(seg.text, card))] or ([NarrationSegment(speaker="narrator", text=told.scene)] if told.scene else [])  # his one line, and no room around it
        response.narration[:] = [*shown, NarrationSegment(speaker=told.who, text=told.line)]
    if not handover:
        for seg in response.narration:
            seg.text = first_job.not_yet(session, seg.text) if seg.speaker == "narrator" else seg.text
    for seg in response.narration:
        if _PAID_ALREADY in prompt_text and re.search(r"\b(?:give|hand|pay)\b", referee_action or "", re.I):
            seg.text = first_job.no_second_pay(seg.text) if seg.speaker == "narrator" else seg.text
        seg.text = first_job.no_price(handover or FIRST_JOB in session.active_objectives, seg.speaker, seg.text)
    first_job.no_push(referee_action or "", response.narration)
    response.narration[:] = [seg for seg in response.narration if seg.text.strip()]
    keep_signatures(session, response.narration)
    for seg in response.narration:
        seg.text = aims.at_ease(session, seg.text)
        seg.text = _not_late(seg.text if seg.speaker != "narrator" else _LATE_QUOTED.sub("", seg.text))
    if told is None:
        mysteries.honest(session, response.narration)
    promises.set_cold_aside(session)
    if handover:
        response.narration[:] = [NarrationSegment(speaker=who, text=text)
                                 for who, text in first_job.told_right(session, handover, [(s.speaker, s.text) for s in response.narration])]
    if actor_line is not None:
        session.log.append(actor_line)
    session.log += wait_lines
    if refusal is not None:
        session.log.append(f"[redo: {refusal}]")
    if cut is not None:
        session.log.append(f'[set-up cut: "{cut}"]')
    narration_text = await _log_narration(session, response, store, tts_backend, player_id)
    found.describe(session, narration_text)
    scene = f"{referee_action or prompt_text}\n{narration_text}"
    # Only a turn the player acted in can be rated: not the opening scene (its "action" is an engine note), and not a
    # turn whose narration was all cut, which would leave the previous turn's buttons under it (review 2026-11-22).
    if narration_text and (actor_line is not None or referee_action):
        ratings.note_turn(session, prompt_used, referee_action or prompt_text, narration_text)
    else:
        ratings.clear_turn(session)
    if chip_roll is not None:
        if response.tool == "request_roll":
            response.tool_call = _NoTool()
        _apply_tool(session, response, player_id, allow_roll, scene=scene, story=narration_text)
        _hold_roll(session, player_id, {"skill": chip_roll["skill"], "attribute": chip_roll["attribute"],
                                        "stakes": chip_roll["stakes"], "reason": chip_roll["text"]}, capped=True)
    else:
        if no_roll and response.tool == "request_roll":  # a redo (opening, refusal) may bring the roll back
            response.tool_call = _NoTool()
        _apply_tool(session, response, player_id, allow_roll, roll_skill, scene, narration_text)  # a refusal on the redo is only logged

    # Referee (Phase 18): not on the setup turn that opened a roll - the outcome
    # isn't known yet - nor when every segment was voice-filtered.
    if player_id not in session.pending_rolls and narration_text:
        first_job.after(session, player_id, narration_text, handover)
        await run_referee(session, narrator_client, player_id, referee_action or prompt_text, narration_text)
        kindness.warms(session, player_id, prompt_text)
    if unhurt and c and c.health < health_before:  # a lie that failed took fifteen health (playbook games, 2026-12-30)
        c.health = health_before
    felt.body(session, player_id, health_before, points_before)
    refresh_cast(session, referee_action or prompt_text)  # update_world or the referee may have moved them
    note_cast(session, [(seg.speaker, seg.text) for seg in response.narration])
    if byline.MARK in prompt_text and referee_action and (work := byline.publishes(session, player_id, referee_action)):
        felt.say(session, f"{work[0].upper()}{work[1:]}: it is out, and the city has it.")
    if room.MARK in prompt_text and referee_action:
        for thing in room.keep(session, player_id, referee_action):
            felt.say(session, f"In {'your' if len(session.characters) == 1 else session.characters[player_id].name + chr(8217) + 's'} room now: {thing}.")
        room.alone(session, player_id, referee_action)
    if narration_text and (actor_line is not None or referee_action):
        director.tick(session, player_id, health_before)
        episode.tick(session, player_id, referee_action or "", [r.get("outcome", "") for r in director._rolls_this_turn(session)])
        crimescene.tick(session, player_id, referee_action or "")
        if session.night > 1 and session.episode.get("ending") and not session.episode.get("after"):  # the evening after: the city goes on
            session.episode["after"] = True
            _offer_first_job(session, player_id)
        aims.tick(session, player_id, referee_action or "", [r.get("outcome", "") for r in director._rolls_this_turn(session)])
    ratings.maybe_checkin(session)

    generated_image = False
    # The model is told "never two turns in a row" but has no way to enforce
    # its own rule across separate calls - live probing found it violated
    # this on 3/3 consecutive turns in one run. Server-side cooldown backs
    # the rule structurally instead of trusting prompt compliance alone,
    # same pattern as request_roll's forced player_id / apply_character_update's
    # roster grounding.
    if response.image_request is not None and not session.last_turn_had_image and _image_allowed(session):
        character = session.characters.get(player_id)
        reference_paths = []
        if character is not None and character.portrait_path is not None:
            reference_paths.append(str(store.directory / character.portrait_path))
        image_prompt, image_negative = response.image_request.prompt, None
        if getattr(image_backend, "wants_tags", False):
            # Phase 19a: tag while the narrator model is still loaded; unload comes next.
            image_prompt, image_negative, source = await resolve(
                narrator_client, "scene", response.image_request.prompt)
            session.log.append(f"[image prompt ({source}): {image_prompt}]")
        # Best-effort VRAM headroom before generating - freeing the narrator/TTS
        # backends' own resident weights matters most on small cards, but a dead
        # TTS/narrator backend must never block the actual image generation it
        # has nothing to do with.
        try:
            await narrator_client.unload()
        except (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
            pass
        try:
            await tts_backend.unload()
        except (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError):
            pass
        try:
            start = district_art(session.location) if getattr(image_backend, "wants_tags", False) else None
            if start is not None:  # a place without its own art starts from its district's (owner 2026-11-07)
                image_bytes = await image_backend.generate_scene(image_prompt, reference_paths, negative=image_negative,
                                                                 start_image=start.read_bytes())
            elif image_negative is None:
                image_bytes = await image_backend.generate_scene(image_prompt, reference_paths)
            else:
                image_bytes = await image_backend.generate_scene(image_prompt, reference_paths, negative=image_negative)
            relative_path = f"images/{session.session_id}/{len(session.log)}.png"
            output_path = store.directory / relative_path
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(image_bytes)
            session.log.append(f"[image: {relative_path}]")
            generated_image = True
        except (ValueError, TypeError, OSError, httpx.HTTPError, RuntimeError) as e:
            session.log.append(f"[image error: {e}]")
    session.last_turn_had_image = generated_image
    if not generated_image:
        await _maybe_compact(session, narrator_client)


# Playthrough 2026-11-07: a natural-10 punch read as "he's not down, just shaken".
_OUTCOME_GUIDE = {
    "clean_success": "It works, fully and visibly: show what the character gets.",
    "complication": "It works: first show what the character gets, plainly, then what it costs.",
    "failure": "It fails, and something changes for the worse.",
}
_OUTCOME_TEXT = {
    "clean_success": "a clean success",
    "complication": "success with a complication",
    "failure": "a failure",
}


def _label(name: str) -> str:
    return name.replace("_", " ").capitalize()


def _roll_line(pending: dict, result: dict, stat: str = "humanity") -> str:
    # A visible story line (not bracketed), so later turns' prompts keep it -
    # the narrator remembers how the dice actually fell.
    die, attr_mod, skill_mod = result["die_result"], result["attribute_mod"], result["skill_mod"]
    bonus = result.get("overclock_bonus", 0)
    total = die + attr_mod + skill_mod + bonus
    who = pending["name"]
    if "overclock" in result:
        who += f" overclocks {CHROME[result['overclock']].name} (−{result['humanity_loss']} {stat}) and"
    formula = f"{die} {attr_mod:+d} {skill_mod:+d}" + (f" {bonus:+d}" if bonus else "")
    line = (
        f"{who} rolls {_label(pending['skill'])} ({_label(pending['attribute'])}) "
        f"vs {_label(pending['difficulty'])}: {_OUTCOME_TEXT[result['outcome']]} "
        f"({formula} = {total} vs {result['dc']})"
    )
    if die in (1, 10):
        line += f" — a natural {die}"
    return line + "."


def resolve_roll(session: Session, player_id: str, overclock: str | None = None) -> dict:
    pending = session.pending_rolls.get(player_id)
    if pending is None:
        raise ValueError("no roll pending")
    character = session.characters.get(player_id)
    if character is None:
        raise ValueError(f"unknown player_id: {player_id!r}")
    if overclock is not None and overclock not in {o["id"] for o in usable_overclocks(character, pending["skill"])}:
        raise ValueError(f"can't overclock {overclock!r} on this roll")
    result = roll_check(character, pending["attribute"], pending["skill"], pending["difficulty"], overclock)
    session.pending_rolls.pop(player_id, None)  # only after a successful roll
    if overclock is not None:
        before = character.humanity
        session.pending_world_events.extend(change_humanity(character, -random.randint(1, 6)))
        result["humanity_loss"] = before - character.humanity
    session.log.append(_roll_line(pending, result, "selfhood" if is_tsukumogami(character) else "humanity"))
    rolled = {**result, **pending}
    session.log.append(f"[roll: {json.dumps(rolled)}]")
    return rolled


_PAID_ALREADY = "Jun already has the sealed case and has paid."
# Where a new character starts, by lifepath (spec 2026-11-07-story-thread-design.md, section 2).
_START = {"streetkid": "Ikebe Low", "corpo": "Tenjō Heights", "nomad": "Kuroshio Docks", "tsukumogami": "Ring Line"}
# 137 of 157 games began "The air smells of...", 30 with the same drunk (counted 2027-01-01). The first line is half the first impression.
_FIRST_SIGHTS = (
    "a vending machine drops two cans instead of one", "a busker stops to tune a string, and the crowd waits", "two strangers share one umbrella without a word",
    "a delivery robot is stuck at a kerb and keeps apologising to it", "an old man is feeding a cat that clearly has three other dinners tonight",
    "somebody drops a bag of coins and everyone bends down to help", "the wind takes a hat, and a whole row of people reach for it",
    "a street lamp comes back on after being dead for weeks, and people look up", "a couple argue quietly over which train was the last one",
    "a noodle cook hums along with a song from a passing car", "a single glove hangs on a railing, waiting for its owner", "rain starts, and all the awnings open at once",
)
_FIRST_JOB = ("{first}, it's Jun. Heard you're new on the board. Courier job tonight: pick up a sealed case from Hachi "
              "at the Kuroshio Docks and bring it to my karaoke box in Hanabira-chō. Cash on delivery. Don't open it.")
_FIRST_OBJECTIVE = FIRST_JOB


async def open_scene(session: Session, narrator_client: NarratorClient, store: JSONFileSessionStore,
                     image_backend: ImageBackend, tts_backend: TTSBackend, player_id: str) -> None:
    """A new character's first scene, so the game never starts on an empty screen (playthrough 2026-11-07): an
    arrival in their lifepath's district, then Jun's first job by text, which becomes the first objective. Players
    who join a game already under way just join the scene."""
    c = session.characters[player_id]
    night = c.aim if c.aim in episode.nights() else ""
    c.aim = "" if night else c.aim  # one night, then the game as it always was
    if any(not line.startswith("[") for line in session.log):
        episode.welcome(session, player_id)
        return
    session.location = session.location or _START.get(c.lifepath, "Ikebe Low")
    start = session.location
    prompt = (f"Engine: opening scene. {c.name}, a {c.lifepath} {c.role}, is in {session.location} at night. In about "
              "150 words, start them in the middle of something small and sensory - no recap, no backstory. They are "
              "in a public spot among strangers: they enter no building and meet nobody with a name yet. Nobody asks them for "
              "anything or offers work, no phone rings and no voice calls them, and nothing is hidden, sealed or strange. End "
              f"on a moment where they can act. Begin with this, in your own words: {random.choice(_FIRST_SIGHTS)}. "
              "Do not begin with the air or a smell. No roll.")
    for again in (True, False):
        try:
            await _run_turn(session, narrator_client, store, image_backend, tts_backend, player_id, prompt_text=prompt,
                            actor_line=None, allow_roll=False, no_roll=True)
            break
        except Exception as e:  # a new player must never start on an error (live test 2026-12-28): a plain opening instead
            session.log.append(f"[opening error: {type(e).__name__} {e}]")
            if again and "Timeout" in type(e).__name__ and all(line.startswith("[") for line in session.log):
                continue  # it was still loading
        session.log.append(f"Rain on {session.location}. Neon shakes in the puddles, somebody laughs behind a shutter, "
                           "and the smell of grilled squid drifts past. Nobody here knows your name yet. Your phone buzzes.")
    # An opening's own errand ("Meet someone at the Loop") and move would compete with the first job (live, 2026-12-29).
    session.location, session.active_objectives = start, []
    if night:
        episode.begin(session, night)
        return
    if c.aim:  # they said what they came for: no courier job on top
        aims.hello(session, player_id)
        return
    _offer_first_job(session, player_id)


def _offer_first_job(session: Session, player_id: str) -> None:
    c = session.characters[player_id]
    add_contact(session, player_id, "Jun Arakawa", "fixer")
    post(session, player_id, "Jun Arakawa", "Jun Arakawa", _FIRST_JOB.format(first=c.name.split()[0]),
         phone_of(session, player_id)["turn"])
    # Said in the story too: in the playtest the job sat unread in the phone and nobody knew the goal.
    session.log.append(f"[phone: Jun Arakawa: {_FIRST_JOB.format(first=c.name.split()[0])}]")
    if _FIRST_OBJECTIVE not in session.active_objectives:
        session.active_objectives = [_FIRST_OBJECTIVE, *session.active_objectives]


async def narrate_roll(
    session: Session,
    narrator_client: NarratorClient,
    store: JSONFileSessionStore,
    image_backend: ImageBackend,
    tts_backend: TTSBackend,
    player_id: str,
    rolled: dict,
) -> None:
    if cut := apart.enter(session, player_id):
        session.log.append(cut)
    stood = {"place": session.location, "present": list(session.present)}
    # Soak run 5: resolutions re-described the place instead of resolving the punch, then asked for another roll.
    action = _last_action(session, player_id)
    tried = f" They tried: {action}." if action else ""
    # "I persuade Hachi to tell me who was at the crane": winning the roll wins the answer.
    health_before = session.characters[player_id].health
    lost = rolled["outcome"] == "failure" and rolled.get("skill") in ("melee", "ranged_combat")
    told = mysteries.telling(session, action or "", won=True) if rolled["outcome"] != "failure" else None
    how = climb.decided(session, player_id, action or "", rolled["outcome"] == "failure") or episode.decided(session, action or "", rolled["outcome"] == "failure", player_id)
    blow, plain = felt.fight_won(session, player_id, rolled)
    if rolled["outcome"] != "failure" and rolled.get("skill") in ("stealth", "streetwise", "athletics"):
        blow += loot.take(session, player_id, action or "")
    await _run_turn(
        session, narrator_client, store, image_backend, tts_backend, player_id, plain=plain,
        prompt_text=(
            f"Roll result for {rolled['name']}: {_OUTCOME_TEXT[rolled['outcome']]} on "
            f"{rolled['reason']}.{tried} Narrate what happens now, true to that result: start with the "
            f"outcome itself. {_OUTCOME_GUIDE[rolled['outcome']]}{' They get hit: show the blow land.' if lost else blow} No new roll this turn."
            + apart.note(session, player_id, cut) + (f"\n\n{told.note}" if told else "") + (f"\n\n{climb.LEADS_TO.format(how)}" if how else "")
        ),
        decided=how, actor_line=None, allow_roll=False, told=told,
        unhurt=not session.in_combat and rolled.get("skill") in ("persuasion", "streetwise", "deduction", "performance"),
        # The prompt is the engine's instruction; the referee judges what the player chose to do.
        referee_action=action or rolled["reason"],
    )
    felt.fight_lost(session, player_id, rolled, health_before)
    felt.beaten(session, player_id)
    apart.settle(session, player_id, stood)


def _last_action(session: Session, player_id: str) -> str | None:
    prefix = f"{player_id}: "
    return next((line[len(prefix):] for line in reversed(session.log) if line.startswith(prefix)), None)


async def handle_roll(
    session: Session,
    narrator_client: NarratorClient,
    store: JSONFileSessionStore,
    image_backend: ImageBackend,
    tts_backend: TTSBackend,
    player_id: str,
    overclock: str | None = None,
) -> None:
    rolled = resolve_roll(session, player_id, overclock)
    await narrate_roll(session, narrator_client, store, image_backend, tts_backend, player_id, rolled)


_CHIP_STORY_LINES = 6


def _plain_chip(text: str, goal: bool = False) -> dict:
    return {"id": uuid.uuid4().hex[:8], "text": text, "skill": None, "attribute": None, "stakes": None, "difficulty": None, "goal": goal}


def refresh_friends(session: Session, player_id: str, moved: bool = False) -> None:
    """A friend's turn can move everybody on: "I blind the cameras" stayed on a screen after it was done, and "I approach the
    vendor" long after they had left the vendor's street (live with three players, 2026-12-30)."""
    for friend in session.characters:
        if friend == player_id or friend in session.pending_rolls or session.apart:
            continue
        if way := episode.options(session, friend):
            session.suggestions[friend] = [_plain_chip(text, len(way) == 1) for text in way]
        elif look := crimescene.options(session, friend)[:3]:
            session.suggestions[friend] = [_plain_chip(text) for text in look]
        elif friend in session.suggestions and (moved or crimescene.over(session, session.suggestions[friend])):
            hello = [_plain_chip(f"I say hello to {who}.") for who in session.present[:1]]
            session.suggestions[friend] = [*(c for c in session.suggestions[friend] if c.get("goal")), _plain_chip("I look around."), *(hello or [_plain_chip("I listen to what people here are saying.")])][:3]


async def refresh_suggestions(session: Session, narrator_client: NarratorClient, player_id: str) -> None:
    """The chips for a player's next move (spec 2026-11-18). Never costs a turn: any failure means no chips."""
    session.suggestions.pop(player_id, None)
    character = session.characters.get(player_id)
    story = [line for line in session.log if not line.startswith("[")][-_CHIP_STORY_LINES:]
    if character is None or player_id in session.pending_rolls or not story:
        return
    try:
        raw = await suggest(narrator_client, story, session.location, character, session.present, session.in_combat)
        scene = "\n".join([*story, session.location or ""])  # where the player stands counts as shown
        # Not the move just made: the test game 2026-12-27 offered "I slip past the curtain" again after it was tapped.
        did = " ".join(re.findall(r"\w+", unwrap(_last_action(session, player_id) or "")[0].lower()))
        raw = [c for c in raw or [] if not (isinstance(c, dict) and did.count(" ") >= 3 and
                                            " ".join(re.findall(r"\w+", str(c.get("text")).lower())).startswith(did))]
        if table.alone(session, player_id):
            raw = [c for c in raw if not table.reaches_out(t := str(c.get("text") if isinstance(c, dict) else c)) and not any(n in t for n in session.present)]
        raw = [c for c in raw if not first_job.speaks_of_case(session, str(c.get("text") if isinstance(c, dict) else c))]
        raw = [{**c, "text": not_the_players(session, str(c.get("text") or ""))} if isinstance(c, dict) else c for c in raw]
        mails = [(c, ooc.by_phone(session, player_id, str(c.get("text") or ""))) for c in raw if isinstance(c, dict)]
        raw = [c if mail is None else {"text": mail, "skill": "none", "stakes": "none"} for c, mail in mails if mail != ""]  # no dice for a text
        chips = check_chips(raw, character, session.recent_stakes, scene)
    except Exception as e:  # timeout, bad JSON, a backend down: the story already went out
        session.log.append(f"[chips error: {e}]")
        raw, chips = [], []  # the way on is still offered
    home = room.ideas(session, player_id)  # written ones only: "I slip behind the poster, checking for hidden compartments", at home (live, 2027-01-02)
    chips = [*({"id": uuid.uuid4().hex[:8], "text": text, "skill": None, "attribute": None, "stakes": None, "difficulty": None}
               for text in own.options(session) or home), *([] if home else chips)][:3]
    kept = [c["text"] for c in chips]
    quiet = kindness.grieves(session, player_id, "")  # "I ask Hachi for Jun's case." under the candle for a grandmother (live, 2027-01-02)
    if quiet:
        chips = [_plain_chip("I stay a while and say nothing."), *(c for c in chips if not c["skill"])][:3]
    step = None if quiet else first_job.next_move(session, player_id)
    if step and unwrap(_last_action(session, player_id) or "")[0].strip() != step:  # the way on, always one tap away
        # On top: somebody who only taps the first button sat at one bar for twelve turns (playbook games, 2026-12-30).
        chips = [{"id": uuid.uuid4().hex[:8], "text": step, "skill": None, "attribute": None, "stakes": None,
                  "difficulty": None, "goal": True}, *chips[:2]]
    if chips and chips[0]["text"] == LOOK_AROUND == unwrap(_last_action(session, player_id) or "")[0].strip():  # they just did, and somebody stands here
        if who := next((n for n in session.present if any(n == k.name for k in kuroshio().npcs)), None):
            chips[0] = _plain_chip(f"I ask {who} what is going on here tonight.")
    if look := crimescene.options(session, player_id)[:2]:
        chips = [*(_plain_chip(text) for text in look), *chips][:3]
    if rails := makeover.options(session, player_id):
        chips = [*(_plain_chip(text) for text in rails), *chips][:3]
    if way := episode.options(session, player_id):  # this night's own moments, written; one of the storyteller's beside them when there is room
        chips = [*(_plain_chip(text, len(way) == 1) for text in way), *chips][:3]
    for item in raw if isinstance(raw, list) else []:
        text = str(item.get("text") or "") if isinstance(item, dict) else str(item)
        if not any(text.startswith(k) for k in kept):  # a turn offered 2 chips, not 3 (phone check 2026-11-19)
            session.log.append(f"[chips dropped: {text[:80]} ({item.get('skill') if isinstance(item, dict) else '?'})]")
    if chips:
        session.suggestions[player_id] = chips
