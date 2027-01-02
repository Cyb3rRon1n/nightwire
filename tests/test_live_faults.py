"""Faults found in the live game's own records, 2026-12-28."""
import pytest
from types import SimpleNamespace

from engine.character import CharacterSheet
from engine.session import Session
from narrator import director, memory, mysteries
from narrator.tools import execute_tool
from narrator.client import NarrationSegment
from server.narration import _tidy


def _s(**kw):
    s = Session(session_id="f", **kw)
    s.characters["p1"] = CharacterSheet("p1", "Ruth", "fixer", "streetkid")
    return s


def test_a_solved_mystery_does_not_start_again():
    s = _s(location="Kuroshio Docks")
    crane = next(e for e in director.events() if e["id"] == "crane-jam")
    seen = {}
    for e in director.events():
        if e["id"] != "crane-jam":
            s.events_used[e["id"]] = 0  # only the crane is left to happen
    seen["before"] = (director.pick(s, "p1") or {}).get("id")
    s.clues["crane-jam"] = [t["who"] for t in mysteries.truths()["crane-jam"]["says"]]
    assert mysteries.solved(s, crane["id"])
    assert seen["before"] in ("crane-jam", None) and (director.pick(s, "p1") or {}).get("id") != "crane-jam"


def test_the_nephew_is_mama_satos():
    s = _s()
    execute_tool(s, "remember_npc", {"name": "Mama Sato", "fact": "offered to help find Ruth's nephew in exchange for a favor"})
    assert [f["text"] for f in s.npc_memory["Mama Sato"]] == ["offered to help find their own nephew in exchange for a favor"]
    execute_tool(s, "remember_npc", {"name": "Goro Bessho", "fact": "Ruth's nephew owes him"})
    assert "Ruth's nephew" in s.npc_memory["Goro Bessho"][0]["text"]  # nothing about a nephew on his card


def test_the_same_note_in_other_words_is_kept_once():
    s = _s()
    for t in ("offered to help find the nephew in exchange for a favor; knows Jun owes the Kuze-gumi",
              "offered to help find the nephew in exchange for a favor", "offered to help find the nephew for a favor",
              "offered to help find the nephew in exchange for 2 favors"):
        memory.remember(s, "Mama Sato", t)
    assert [f["text"] for f in s.npc_memory["Mama Sato"]] == [
        "offered to help find the nephew in exchange for a favor; knows Jun owes the Kuze-gumi", "offered to help find the nephew in exchange for 2 favors"]


def test_a_company_is_not_money():
    r = SimpleNamespace(narration=[SimpleNamespace(speaker="Hachi", mood=None, text="It's two ōgane for the trip."),
                                   SimpleNamespace(speaker="narrator", mood=None, text="Two Ōgane patrols pass.")])
    _tidy(r)
    assert [s.text for s in r.narration] == ["It's two thousand yen for the trip.", "Two Ōgane patrols pass."]


def test_the_same_short_line_with_other_stops_is_dropped():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Mei Lan"])
    s.log += ["ruth: > I go to the club stage.", "Mei Lan: You’re late. Again. Sit."]
    seg = lambda who, text: SimpleNamespace(speaker=who, mood=None, text=text)  # noqa: E731
    r = SimpleNamespace(narration=[seg("narrator", "The curtain parts."), seg("Mei Lan", "You're late again. Sit.")])
    assert _drop_repeated_lines(r, s) is False and [x.text for x in r.narration] == ["The curtain parts."]
    assert _drop_repeated_lines(SimpleNamespace(narration=[seg("Mei Lan", "You're late again. Sit.")]), s) is True
    r = SimpleNamespace(narration=[seg("Jun Arakawa", "You're late again. Sit."), seg("Mei Lan", "Sit down.")])
    assert _drop_repeated_lines(r, s) is False and len(r.narration) == 2  # someone else, and two words, are fine


def _seg(who, text):
    return SimpleNamespace(speaker=who, mood=None, text=text)


def test_what_is_left_of_a_cut_line_starts_clean():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Hachi"])
    s.log += ["Hachi: You came all the way back here for me."]
    r = SimpleNamespace(narration=[_seg("Hachi", "You came all the way back here for me. But the coffee is a start.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "The coffee is a start."
    r = SimpleNamespace(narration=[_seg("Hachi", "But I never sleep out here.")])  # said on purpose: nothing was cut
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "But I never sleep out here."


def test_nobody_arrives_where_they_already_are():
    from server.narration import _already_here
    s = _s(location="Hachi's pier", log=["[moved: Hachi's pier (action)]", "[action source: typed]"])
    r = SimpleNamespace(narration=[_seg("narrator", "You arrive at Hachi’s pier, the rain slashing sideways.")])
    _already_here(r, s)
    assert r.narration[0].text == "You're at Hachi’s pier, the rain slashing sideways."
    s.log.append("[moved: Hachi's pier (action)]")
    r = SimpleNamespace(narration=[_seg("narrator", "You arrive at Hachi’s pier.")])
    _already_here(r, s)
    assert r.narration[0].text == "You arrive at Hachi’s pier."


def test_the_stranger_with_the_job_is_still_there():
    s = _s()
    director.fire(s, next(e for e in director.events() if e["id"] == "doorway-job"))
    assert "still there" in s.pending_world_events[0] and not any("still there" in l for l in s.log)


def test_chrome_is_offered_only_to_someone_who_asks():
    from server.narration import _apply_tool
    s = _s()
    r = SimpleNamespace(tool="offer_chrome", tool_args={"player_id": "p1", "item": "neon_ink"})
    _apply_tool(s, r, "p1", True, scene='I say to Mei Lan: "Who taught you to sing?"\nHer chrome glints.')
    assert not s.pending_chrome_offers and any("ignored" in l for l in s.log)
    _apply_tool(s, r, "p1", True, scene='I ask Old Hara: "What chrome do you have on offer?"\nHe shrugs.')
    assert s.pending_chrome_offers == {"p1": "neon_ink"}


def test_the_goal_of_a_solved_mystery_closes():
    s = _s()
    lead = next(e["lead"] for e in director.events() if e["id"] == "crane-jam")
    s.active_objectives = [lead, "Ask Mei Lan about the song"]
    mysteries.close_solved(s)
    assert lead in s.active_objectives  # nobody has told the answer yet
    s.clues["crane-jam"] = [t["who"] for t in mysteries.truths()["crane-jam"]["says"]]
    director.tick(s, "p1", s.characters["p1"].health)
    assert lead not in s.active_objectives and "Ask Mei Lan about the song" in s.active_objectives


def test_the_same_opening_remark_goes_and_the_answer_stays():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Mei Lan"])
    s.log += ["Mei Lan: You’re late again, Ruth. But the song’s waiting. For you."]
    r = SimpleNamespace(narration=[_seg("Mei Lan", "You're late again. But the question's simple. My mother.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "The question's simple. My mother."


async def test_a_promise_said_out_loud_is_not_a_missing_object():
    from narrator import possible
    s = _s(location="Mama Sato's izakaya")

    class Judge:
        async def judge(self, messages, schema):
            return {"uses": [{"quote": "find", "thing": "find", "kind": "carried", "everyday": False},
                             {"quote": "rocket launcher", "thing": "rocket launcher", "kind": "carried", "everyday": False}]}

    assert not (await possible.check(Judge(), s, "p1", 'I say to Mama Sato: "I will find him. I promise."')).missing
    assert not (await possible.check(Judge(), s, "p1", '> I promise Goro Bessho: "I will find it."')).missing
    got = (await possible.check(Judge(), s, "p1", 'I fire my rocket launcher at the door: "Come out!"')).missing
    assert len(got) == 1 and "rocket launcher" in got[0]


def test_walking_up_to_the_stranger_gets_the_truth():
    s = _s(location="Junkyard workshop")
    director.fire(s, next(e for e in director.events() if e["id"] == "red-light"))
    for action in ("I talk to the stranger whose light went red.", "I walk toward the stranger, meeting their gaze."):
        told = mysteries.telling(s, action)
        assert told and told.who == mysteries.STRANGER and "brother" in told.line


def test_a_catchphrase_does_not_spread():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Mama Sato"])
    s.log += ["Mei Lan: You’re late again, Ruth. But the song’s waiting.", "stranger: Look at me. But the price is always the same."]
    r = SimpleNamespace(narration=[_seg("narrator", "Steam rises."), _seg("Mama Sato", "You're late again. Always.")])
    _drop_repeated_lines(r, s)
    assert [x.text for x in r.narration] == ["Steam rises."]
    r = SimpleNamespace(narration=[_seg("Goro Bessho", "The gate is ajar. And the price is always the same.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "The gate is ajar."


def test_a_promise_that_comes_last_is_kept_in_mind():
    from narrator.referee import _own_promise
    s = _s(present=["Mama Sato"], log=['ruth: > I ask Mama Sato: "How is your nephew?"', "Mama Sato: Child, he's safe."])
    assert _own_promise(s, 'I say to Mama Sato: "I will find him. I promise."') == "Mama Sato: find the nephew"
    assert _own_promise(s, 'I say: "I\'ll bring you tea tomorrow, I promise!"') == "Mama Sato: bring you tea tomorrow"
    assert _own_promise(s, 'I say: "I will never tell. I promise."') == "" and _own_promise(s, "I will find him.") == ""


def test_a_small_errand_is_not_a_big_moment():
    from narrator.cinema import _ERRAND
    for text in ("Ask Wataru Ono about the brother who went to the lantern", "Find Captain Ide", "Go to container yard", "See what Rika wants"):
        assert _ERRAND.match(text), text
    for text in ("Find out who jammed the crane at Kuroshio Docks before Ōgane does", "Get the throttle off your chrome", "Find Goro Bessho's wedge and shell",
                 "Follow the lantern down the Yomi Line tunnel"):
        assert not _ERRAND.match(text), text


def test_a_speakers_short_sentences_are_not_said_twice():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Saeko Kirigaya"])
    s.log += ["Saeko Kirigaya: Smile, stranger. You’re late. But the debt’s still here. What do you want?"]
    r = SimpleNamespace(narration=[_seg("narrator", "Lights hum."), _seg("Saeko Kirigaya", "Stranger. You're late. But the debt's still here. What do you want?")])
    _drop_repeated_lines(r, s)
    assert "debt" not in " ".join(x.text for x in r.narration) and "want" not in " ".join(x.text for x in r.narration)
    r = SimpleNamespace(narration=[_seg("Saeko Kirigaya", "What do you want? Your name is on page nine.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "Your name is on page nine."


def test_one_persons_lines_do_not_pass_to_the_next():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Wataru Ono", "Mitsu"])
    s.log += ["Mitsu: You’re late again, stranger. But the chat’s still here. What do you want?"]
    r = SimpleNamespace(narration=[_seg("Wataru Ono", "Smile, stranger. The light's still here. What do you want? The office opens at six.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "The office opens at six."


def test_nobody_says_the_players_introduction_back():
    from server.narration import _drop_echo
    r = SimpleNamespace(narration=[_seg("Old Hara", "Hello. I am Ruth. You’re here for the fix, aren’t you?")])
    _drop_echo(r, 'I say: "Hello. I am Ruth."')
    assert r.narration[0].text == "Hello. You’re here for the fix, aren’t you?"
    r = SimpleNamespace(narration=[_seg("narrator", "Rain."), _seg("Old Hara", "I am Ruth.")])
    _drop_echo(r, 'I say: "I am Ruth."')
    assert [x.speaker for x in r.narration] == ["narrator"]


def test_the_same_mould_with_a_plural_is_the_same_line():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Goro Bessho"])
    s.log += ["Mitsu: You’re late again, stranger. But the chat’s still here. What do you want?"]
    r = SimpleNamespace(narration=[_seg("Goro Bessho", "Smile, stranger. You’re late. But the machines are still here. And the tide’s still coming in. Bring me my wedge.")])
    _drop_repeated_lines(r, s)
    assert r.narration[0].text == "Bring me my wedge."


async def test_somebody_who_knows_you_does_not_ask_your_name():
    from narrator.answers import answer
    from narrator.memory import not_a_stranger
    s = _s(present=["Mama Sato"], location="Mama Sato's izakaya")
    line = "The grilled eel is still warm. But first—what’s your name?"
    assert not_a_stranger(s, "Mama Sato", line) == line  # they have not met
    s.npc_memory["Mama Sato"] = [{"text": "Ruth promised: find the nephew", "turn": 3, "last_used": 3, "weight": 3}]
    assert not_a_stranger(s, "Mama Sato", line) == "The grilled eel is still warm."
    assert not_a_stranger(s, "Mama Sato", "What brings you here so late?") == "What brings you here so late?"
    asked = []

    class _Client:
        async def judge(self, messages, schema):
            asked.append(messages[0]["content"])
            return {"answer": "Sit, and eat. What brings you to Ikebe?"}

    assert await answer(_Client(), s, "Mama Sato", "I sit down.") == "Sit, and eat."
    assert "find the nephew" in asked[0] and "Never ask their name" in asked[0]


def test_asking_about_a_promise_does_not_keep_it_or_make_one():
    from narrator.referee import _only_asks, _own_promise
    s = _s(present=["Mama Sato"], location="Mama Sato's izakaya")
    ask = 'I ask Mama Sato: "Do you remember what I promised you?"'
    assert _own_promise(s, ask) == "" and _own_promise(s, "I tell Mama Sato I will do what I promised you.") == ""
    assert "bring her tea" in _own_promise(s, "I promise to bring her tea tomorrow.")
    assert _only_asks(ask) and _only_asks("Did I keep my promise?")
    assert not _only_asks('I hand Goro the wedge. "Is this the one?"') and not _only_asks("I bring her the tea.")


def test_mama_satos_nephew_is_mama_satos():
    from narrator.memory import their_own
    s = _s()
    assert their_own(s, "Mama Sato", "Child, you promised to find your nephew.") == "Child, you promised to find my nephew."
    assert their_own(s, "Yuki Shirasagi", "How is your mother?") == "How is your mother?"  # hers is a secret


def test_eating_is_not_a_big_moment():
    from narrator.cinema import _ERRAND
    assert _ERRAND.match("Sit and eat with Mama Sato")


def test_leaving_for_a_place_goes_there():
    from narrator.movement import destination
    assert destination("I thank Mama Sato and leave for Kuroshio Docks.") == "Kuroshio Docks"
    assert destination("I set off for Hachi's pier.") == "Hachi's pier"
    assert destination("I leave a note for Old Hara at the izakaya.") is None


def test_the_storyteller_does_not_speak_for_the_player():
    from server.narration import _is_player_voice, _not_for_the_player
    s = _s(present=["Mama Sato"])
    r = SimpleNamespace(narration=[_seg("you", "You’re late again. And I’ll pay."), _seg("Mama Sato", "The debt is mine."), _seg("you", "I’ll pay."), _seg("Mama Sato", "Then pay.")])
    _not_for_the_player(r, s)
    assert [x.text for x in r.narration if not _is_player_voice(s, x.speaker)] == ["The debt is mine."]
    r = SimpleNamespace(narration=[_seg("you", "You step onto the pier."), _seg("Mama Sato", "Eat.")])
    _not_for_the_player(r, s)
    assert [x.speaker for x in r.narration] == ["narrator", "Mama Sato"]


def test_the_container_has_an_answer():
    from narrator import clocks, mysteries
    s = _s(location="Kuroshio Docks")
    s.active_objectives = ["Find out where the no-manifest container went"]
    assert "twelve times" in mysteries.telling(s, "I look for the container that is still running.").note
    told = mysteries.telling(s, "I open the container.")
    assert told.who == "" and "Twelve guard shells" in told.line and not mysteries.spoken(s, told, [("narrator", "It is dark.")])
    mysteries.record(s, told)
    assert mysteries.solved(s, "container") and not s.active_objectives
    assert mysteries.telling(s, "I open the container.") is None  # shown once
    s.night += 1
    clocks.tick(s, [], False)
    assert s.clocks["container"]["filled"] == 0  # a solved mystery does not run on
    gone = _s(location="Kuroshio Docks")
    gone.clocks["container"] = {"filled": 0, "night": 1, "rest_until": 40}
    assert "empty" in mysteries.telling(gone, "I look for the container.").line
    assert mysteries.telling(_s(location="Mama Sato's izakaya"), "I open the container.") is None
    assert mysteries.telling(_s(location="Kuroshio Docks", present=["Shinji Okubo"]), 'I ask Shinji: "What is in the container?"').solves


def test_worn_phrases_are_cut():
    from server.narration import _drop_refrains
    s = _s()
    s.log = ["You feel the weight of the city pressing in.", "The truth is waiting.", "Rain, and the weight of the city pressing in."]
    s.npc_memory["Goro Bessho"] = [{"text": "Ruth found an iron wedge from his junkyard in the crane's control box", "turn": 1, "last_used": 1, "weight": 2}]
    r = SimpleNamespace(narration=[_seg("narrator", "A gull lands on the crane. The weight of the city pressing in on you. The truth is waiting. "
                                        "You are; Ruth found an iron wedge from his junkyard in the crane's control box.")])
    _drop_refrains(r, s)
    assert r.narration[0].text == "A gull lands on the crane."
    r = SimpleNamespace(narration=[_seg("narrator", "The truth is waiting.")])
    _drop_refrains(r, s)
    assert r.narration[0].text == "The truth is waiting."


def test_system_is_the_storyteller():
    from server.narration import _not_for_the_player
    r = SimpleNamespace(narration=[_seg("System", "You open the door.")])
    _not_for_the_player(r, _s())
    assert r.narration[0].speaker == "narrator"


def test_a_long_game_still_fits_the_storyteller():
    """Ruth's prompt reached 8,222 tokens of 8,192, and Ollama dropped half of it, rules first (live, 2026-12-29)."""
    from server.__main__ import build_system_prompt
    from server.narration import _RULES_TOKENS, _build_messages
    assert len(build_system_prompt()) / 4 <= _RULES_TOKENS
    s = _s(location="Kuroshio Docks", present=["Hachi", "Goro Bessho"], narrative_summary="Ruth looks for the nephew. " * 40)
    for n in range(300):
        s.log += [f"p1: I ask about number {n}.", f"Hachi: The answer to number {n} is on the pier, by the old lamp, where the tide leaves it every single night."]
    for action in ("I wait.", "I wait. " + "Engine: say what happens now, in new words. " * 90):
        text = _build_messages(s, action, 8192)[0]["content"]
        assert len(text) / 3.5 + _RULES_TOKENS + 850 <= 8192 and "number 299 is" in text and text.endswith(action)


def test_every_player_has_a_home():
    from narrator.movement import HOMES, destination, home, known_place
    from ruleset.lifepaths import LIFEPATHS
    assert set(HOMES) == set(LIFEPATHS) and all(known_place(p) == p for p in HOMES.values())
    for action in ("I go home and sleep.", "I head back home.", "I go back to my room.", "I thank them and go home."):
        assert home(action, "streetkid") == "Stacked block", action
    for action in ('I ask Hachi: "Do you go home at night?"', "I walk Rika home.", "I look for the home of the oyabun.", "I wait."):
        assert home(action, "streetkid") is None, action
    assert destination("I go to the jazz bar.") == "Club stage"


def test_the_nephew_is_never_the_players():
    from narrator.memory import not_the_players
    from narrator.referee import _own_promise
    s = _s(present=["Mama Sato"], location="Mama Sato's izakaya")
    assert not_the_players(s, "A photo of your nephew.") == "A photo of your nephew."  # nobody with a nephew met yet
    s.npc_memory["Mama Sato"] = [{"text": "x", "turn": 1, "last_used": 1, "weight": 1}]
    assert not_the_players(s, "A faded photo of your nephew sits there.") == "A faded photo of Mama Sato's nephew sits there."
    assert not_the_players(s, "I look at the photo of my nephew.") == "I look at the photo of Mama Sato's nephew."
    assert not_the_players(s, "You think of your mother.") == "You think of your mother."
    s.log.append("p1: I miss my nephew.")
    assert not_the_players(s, "A photo of your nephew.") == "A photo of your nephew."
    assert _own_promise(s, 'I say: "I promise to find your nephew."').endswith("find the nephew")


def test_a_worn_line_behind_an_and_is_the_same_line():
    from server.narration import _drop_refrains
    s = _s()
    s.log = ["The city watches. And the truth is waiting."]
    r = SimpleNamespace(narration=[_seg("narrator", "Rain on the glass. The truth is waiting.")])
    _drop_refrains(r, s)
    assert r.narration[0].text == "Rain on the glass."


def test_a_misspelt_player_is_still_them_and_a_guard_is_not():
    from engine.character import CharacterSheet
    from engine.session import Session
    from narrator.tools import ApplyCharacterUpdate, _execute_apply_character_update
    s = Session(session_id="x")
    s.characters["oona"] = CharacterSheet("oona", "Oona", "solo", "nomad", health=100, max_health=100)
    _execute_apply_character_update(s, ApplyCharacterUpdate(player_id="oonna", health_delta=-10))
    assert s.characters["oona"].health == 90
    with pytest.raises(ValueError):
        _execute_apply_character_update(s, ApplyCharacterUpdate(player_id="guard", health_delta=-10))


def test_a_line_cut_at_its_comma_reads_as_one():
    from server.narration import _tidy
    r = SimpleNamespace(narration=[NarrationSegment(speaker="man in raincoat", text="A good broth,"), NarrationSegment(speaker="narrator", text="his voice low."),
                                   NarrationSegment(speaker="man in raincoat", text="I’ll take one.")])
    _tidy(r)
    assert [(x.speaker, x.text) for x in r.narration] == [("man in raincoat", "A good broth."), ("man in raincoat", "I’ll take one.")]


def test_only_the_stock_phrase_is_no_answer():
    from server.narration import _tidy
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="The broth steams."),
                                   NarrationSegment(speaker="Tetsu", text="You’re not the first to start a stall here, but you’re the first to make it smell like home.")])
    _tidy(r)
    assert [x.speaker for x in r.narration] == ["narrator"]


def test_a_sample_line_goes_with_the_rest_of_its_quote():
    from server.narration import _drop_repeated_lines
    s = Session(session_id="s", voice_lines=["Passengers still ask me when the doors will open."])
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="She leans back. Then she says: 'Passengers still ask me when the doors will open. I tell them: soon.' The tide turns.")])
    _drop_repeated_lines(r, s)
    assert [x.text for x in r.narration] == ["She leans back. The tide turns."]


def test_hachi_never_says_what_she_is():
    from server.narration import _tidy
    r = SimpleNamespace(narration=[NarrationSegment(speaker="Hachi", text="I need to get out of this shell before Ōgane notices I’m not human. I'm not a morning person. Mind the gap.")])
    _tidy(r)
    assert r.narration[0].text == "I'm not a morning person. Mind the gap."


def test_a_copied_phone_message_is_cut():
    from server.narration import _split_prose_from_speech
    s = _s(present=["Tomoe"])
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="Rain on the ledge. Your phone lights up. Jun: \"The rent's due tomorrow.\" The city hums.")])
    _split_prose_from_speech(r, s)
    assert " ".join(x.text for x in r.narration) == "Rain on the ledge. The city hums."


def test_an_answer_is_only_what_they_say():
    from narrator.answers import only_words
    assert only_words("A man in a trench coat sits down. He orders ramen. I say, 'That’s a matter for the Ōgane Heavy. A fee applies.'") == "That’s a matter for the Ōgane Heavy. A fee applies."
    assert only_words("You punch him.", "I punch him.") == ""
    for fine in ("You look tired. Sit.", "The soup is hot.", "They call it 'The Dry Dock'. Ask there."):
        assert only_words(fine, "I sit down.") == fine


def test_the_story_does_not_tell_on_hachi():
    from server.narration import _tidy
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="She leans on the railing. A machine, but pretending to be something else. The vending machine hums.")])
    _tidy(r)
    assert r.narration[0].text == "She leans on the railing. The vending machine hums."


async def test_a_slow_first_answer_is_asked_again(monkeypatch):
    from server import narration
    calls = []

    async def turn(session, *a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        session.log.append("Rain. A stall owner nods.")
    monkeypatch.setattr(narration, "_run_turn", turn)
    s = _s()
    s.log = []
    await narration.open_scene(s, None, None, None, None, next(iter(s.characters)))
    assert "Rain. A stall owner nods." in s.log and not any("Neon shakes" in l for l in s.log)


def test_the_top_is_not_reached_before_the_dice():
    from server.narration import _not_there_yet, _tidy
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="Each rung is slick. You reach the top, and the world falls away.")])
    _not_there_yet(r, "Mia")
    assert r.narration[0].text == "Each rung is slick."
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="You reach the top—")])
    _not_there_yet(r, "Mia")
    assert "top" not in r.narration[0].text and r.narration[0].text
    r = SimpleNamespace(narration=[NarrationSegment(speaker="Hachi", text="You’ll need both hands. And a better roll next time."),
                                   NarrationSegment(speaker="Hachi", text="Mia, you’re not the first to fall. But you’re the first to climb again. Mind the gap.")])
    _tidy(r)
    assert [x.text for x in r.narration] == ["You’ll need both hands.", "Mind the gap."]


def test_a_comparison_is_used_once():
    from server.narration import _drop_similes
    s = _s()
    s.log += ["A hum runs through the case, like a heartbeat."]
    r = SimpleNamespace(narration=[NarrationSegment(speaker="narrator", text="The light pulses like a heartbeat, steady and red. It sounds like a heartbeat. Rain falls like a curtain."),
                                   NarrationSegment(speaker="narrator", text="The hum grows louder, like a heartbeat waiting to wake.")])
    _drop_similes(r, s)
    assert [x.text for x in r.narration] == ["The light pulses, steady and red. It sounds like a heartbeat. Rain falls like a curtain.", "The hum grows louder."]


def _said(*pairs):
    return SimpleNamespace(narration=[NarrationSegment(speaker=w, text=t) for w, t in pairs], tool=None)


def test_the_one_who_was_asked_answers():
    from server.narration import _left_unsaid
    s = _s()
    s.present = ["Wataru Ono", "Fumi"]
    assert _left_unsaid(s, "> I ask Wataru Ono if he is hungry.", _said(("narrator", "Lanterns sway."), ("Fumi", "I had a late shift."))) == "Wataru Ono"
    assert _left_unsaid(s, "> I ask Wataru Ono if he is hungry.", _said(("Wataru Ono", "No."))) is None
    s.present = ["Mei Lan"]
    assert _left_unsaid(s, "> I walk her home and say goodnight.", _said(("narrator", "She stops. Then she turns to you, her voice low and edged with something like regret."))) == "Mei Lan"
    assert _left_unsaid(s, "> I walk her home.", _said(("narrator", "She stops. Rain falls."))) is None
    assert _left_unsaid(s, "> I show Mei Lan my knife.", _said(("Wataru Ono", "That hand has a story."))) == "Mei Lan"
    assert _left_unsaid(s, "> I show Mei Lan my knife.", _said(("Mei Lan", "Put it away."))) is None


def test_a_name_is_not_said_twice_and_prose_is_nobodys_line():
    from server.narration import _tidy
    r = _said(("Wataru Ono", "I can tell you who lights them: Kenji Moro."), ("Wataru Ono", "Kenji Moro."))
    _tidy(r)
    assert len(r.narration) == 1
    r = _said(("Wataru Ono", "The bell tolls once. You step closer, and the hum grows louder."))
    _tidy(r)
    assert r.narration[0].speaker == "narrator"
    from narrator.speakers import is_speech
    assert is_speech("That’s not for you.") and is_speech("But if you’re here, maybe you’ll take the message.") and not is_speech("It’s not the last.")


def test_words_said_to_the_player_get_a_mouth():
    from server.narration import _split_prose_from_speech, _tidy
    s = _s()
    first = next(iter(s.characters.values())).name.split()[0]
    s.present = ["Wataru Ono"]
    r = _said(("narrator", f"You’ll find it in the alley, {first}. The ghosts don’t like strangers."))
    _split_prose_from_speech(r, s)
    assert r.narration[0].speaker == "Wataru Ono"
    r = _said(("narrator", "'Records go missing. Old paper, damp walls. Terrible shame.' He tilts his head, the cables catching the light."))
    _split_prose_from_speech(r, s)
    assert [x.speaker for x in r.narration] == ["Wataru Ono", "narrator"]
    r = _said(("narrator", "He says nothing about the cables, but his silence is a lead."))
    _tidy(r)
    assert r.narration[0].text == "He says nothing about the cables."


def test_what_somebody_did_is_no_goal():
    from narrator.promises import _THREAT
    assert all(_THREAT.search(g) for g in ("Daichi nods, understanding passes", "Hachi said to come at dusk", "The Kuze-gumi’s looking for a case", "Tomoe warned about rats"))
    assert not any(_THREAT.search(g) for g in ("Ask Hachi about the case", "Find out who said it", "Tell Jun the truth"))


def test_no_mirror_in_a_picture():
    from narrator.shot import _SCENERY, _seen
    assert _SCENERY.search("old mirror") and _seen("looks in the mirror", "She looks in the mirror.") == "" and _seen("sips her tea", "She sips her tea.")


def test_a_cat_comes_home_and_into_the_picture():
    from narrator.movement import home
    from narrator.shot import Shot, _PET, pov
    assert home("> I carry Mochi home in my jacket.", "nomad") and not home("> I take her home.", "nomad") and not home("> I bring Jun home.", "nomad")
    assert _PET.search("feeds the stray cat") and not _PET.search("a cat mask") and not _PET.search("the cat’s sign")
    assert "a small cat, looking up" in pov(Shot("", "listens", ("a small cat",)), "", "alley", "vendor", False)


def test_a_smile_is_not_a_line():
    from narrator.speakers import is_story
    assert is_story("A smile, soft and fleeting, as if she knows you’re watching. Her voice lingers.") and not is_story("A smile? I don’t do those.")


def test_a_fight_ends():
    import json
    from narrator import felt
    s = _s()
    p = next(iter(s.characters))
    rolled = {"player_id": p, "skill": "melee", "outcome": "complication"}
    seen = []
    for _ in range(3):
        s.log += [f"{p}: > I hit him again.", f"[roll: {json.dumps(rolled)}]"]
        seen.append(felt.fight_won(s, p, rolled)[1])
    assert "lands" in seen[0] and "puts them down" in seen[1] and "lands" in seen[2]  # the third is a new fight
    assert "hit air" in felt.fight_won(s, p, {**rolled, "outcome": "failure"})[1] and felt.fight_won(s, p, {**rolled, "skill": "stealth"}) == ("", "")


def test_more_that_is_no_goal():
    from narrator.promises import _THREAT
    assert _THREAT.search("Old Hara will patch up Kit") and _THREAT.search("Think of Hachi, the phone at the shrine")
    assert not _THREAT.search("Find who will pay for it") and not _THREAT.search("Ask who will buy the chrome")


def test_he_is_the_man_just_hit():
    from narrator import people
    s = _s()
    s.present, s.location = [], "Kuroshio Docks"
    s.people = {"Tetsu": {"who": "stranger", "what": "", "district": "Kuroshio Docks", "place": "Kuroshio Docks", "turn": people._player_turns(s), "weight": 1, "returned": None}}
    assert people.the_one_here(s, "I hit him again.") == "Tetsu" and people.the_one_here(s, "I ask her name.") is None
    s.present = ["Hachi"]
    assert people.the_one_here(s, "I hit him again.") is None


def test_walking_out_is_a_move():
    from narrator.movement import outside
    assert outside("> I walk out into the rain and laugh.", "Pachinko back room") == "Hanabira-chō"
    assert outside("> I leave.", "Mama Sato's izakaya") == "Ikebe Low" and outside("> I step outside.", "Kuroshio Docks") is None
    for no in ("I leave some cash on the counter.", "I find out who did it.", "I step out onto a rooftop bar.", 'I say "Get out, leave."', "I ask Jun to go out with me."):
        assert outside(no, "Pachinko back room") is None, no


def test_a_beaten_man_is_down():
    from narrator.felt import DOWN_NOW
    assert not DOWN_NOW.search("The enforcer’s breath hitches, his grip on the crate tightening.") and DOWN_NOW.search("He goes down hard.")


def test_a_drunk_speaks_not_his_legs():
    from narrator.speakers import whole_name
    assert whole_name(_s(), "legs of a drunk") == "drunk" and whole_name(_s(), "Mama Sato") == "Mama Sato"


def test_what_she_does_and_what_she_says_are_not_swapped():
    from server.narration import _tidy
    r = _said(("Tomoe", "She waves a ladle, her left hand’s chrome slow in the cold."), ("narrator", "You’re not from around here, are you?"))
    _tidy(r)
    assert [x.speaker for x in r.narration] == ["narrator", "Tomoe"]


def test_a_beaten_man_stays_beaten():
    from narrator import felt
    s = _s()
    p = next(iter(s.characters))
    s.log += ["[fight: over]", f"{p}: > I hit him again."]
    assert felt.over(s)
    s.log += [f"{p}: > I wait."] * 2
    assert not felt.over(s) and not felt.DOWN_NOW.search("That’s enough.")


def test_nobody_to_hit_at_the_clinic():
    from narrator.ooc import quick_answer
    s = _s()
    p = next(iter(s.characters))
    s.location = "Old Hara's clinic"
    s.log += [f"{p}: > I hit him again.", "[moved: Old Hara's clinic (beaten)]", "Old Hara: Lie still."]
    assert "not here" in quick_answer(s, p, "> I hit him again.") and quick_answer(s, p, "> I thank him.") is None
    s.log.append(f"{p}: > I go to the Docks.")
    assert quick_answer(s, p, "> I hit him again.") is None


def test_he_gives_his_own_name():
    from narrator.people import own_name
    s = _s()
    s.people = {"Daisuke": {"who": "man"}, "Tetsu": {"who": "enforcer"}}
    ask = "> I buy him a drink and ask his name."
    assert own_name(s, "Daisuke", "Tetsu. I’ve been meaning to ask.", ask).startswith("Daisuke. I’ve")
    assert own_name(s, "Daisuke", "Tetsu is trouble.", ask) == "Tetsu is trouble." and own_name(s, "Daisuke", "Tetsu. Run.", "> I wait.") == "Tetsu. Run."


def test_grinning_is_not_something_he_says():
    from types import SimpleNamespace as N
    from server.narration import _tidy
    r = N(narration=[N(speaker="stranger", text="Static's the fastest.", mood=None), N(speaker="Kenji Moro", text="grinning", mood=None)])
    _tidy(r)
    assert not any("grinning" in seg.text for seg in r.narration)


def test_somebody_in_a_hurry_still_gets_paid():
    from narrator import first_job, promises
    from narrator.movement import seek
    s = _s()
    p = next(iter(s.characters))
    s.location, s.present = "Kuroshio Docks", ["Hachi"]
    s.characters[p].inventory.append(first_job.CASE)
    s.active_objectives = [promises.SECOND_STEP]
    assert "karaoke" in seek("No questions. I take the case straight to Jun.", s)
    to = first_job.from_afar(s, p, "I hand Jun the case and ask for my pay.")
    assert "karaoke" in to and "pays in cash" in first_job.step(s, p, "I hand Jun the case and ask for my pay.", to)
    assert first_job.from_afar(s, p, "I hand Jun the case.") is None  # it is delivered


def test_games_begin_differently():
    from server.narration import _FIRST_SIGHTS
    assert len(set(_FIRST_SIGHTS)) >= 12 and not any("smell" in x for x in _FIRST_SIGHTS)


def test_an_emperor_gets_an_answer_and_nobody_kneels():
    from narrator.possible import grand
    assert "no emperor" in grand("> I become the emperor of Japan.") and "no king" in grand("I am the king of this street.")
    for no in ("I ask who is the king of the Loop.", 'I say: "I am the queen of noodles."', "I am a godfather to her son.", "I am hungry."):
        assert grand(no) == "", no


def test_the_case_is_paid_once():
    from narrator.first_job import no_second_pay
    assert no_second_pay("Jun looks up. He slides you a stack of yen, the crisp bills glinting in the neon.") == "Jun looks up."


def test_nobody_sends_a_guest_off_to_work():
    from types import SimpleNamespace as N
    from narrator.first_job import no_push
    def said(text, action="> I raise my glass to the crane.", who="Mama Sato"):
        r = [N(speaker="narrator", text="She nods."), N(speaker=who, text=text)]
        no_push(action, r)
        return r[1].text
    assert said("The crane learns to fly again. You're here for Hachi's case. Hachi is waiting.") == "The crane learns to fly again."
    assert said("Eat. You’re not here for the food, are you?") == "Eat."
    assert "waiting" in said("Sit. Hachi is waiting.", "> I ask about the job.") and "waiting" in said("Good. Hachi is waiting.", who="Jun Arakawa")
    assert said("Mia. You’re here for the job, aren’t you?").endswith("you?")
    assert said("The dishes are clean. Hachi’s waiting for you. She’s not the type to wait long.") == "The dishes are clean."
    assert said("Hachi is waiting.") == "Hachi is waiting."  # better than no answer


def test_a_punch_and_a_written_page_are_not_missing():
    from narrator import possible
    s = _s()
    p = next(iter(s.characters))
    def refused(action, thing):
        return possible.sort_out(s, p, action, [{"quote": thing, "thing": thing, "kind": "carried"}]).missing
    assert not refused("I punch Ren in the face.", "punch") and not refused("I write it down and give Mama Sato the page.", "page")
    assert refused("I pull out a rocket launcher.", "rocket launcher") and refused("I give Mama Sato the page.", "page")


def test_a_hook_is_come_across_once():
    from narrator.world import kuroshio, select_cards
    s = _s()
    s.location, s.log = "Kuroshio Docks", []
    hook = lambda action: any("no manifest" in c for c in select_cards(kuroshio(), s, action, 4000))
    assert not hook("Engine: opening scene. Kit is at the docks.") and hook("> I sit on a crate.")
    s.log.append("A container hums at the far end; something inside it is still running.")
    assert not hook("> I make tea.") and hook("> I walk up to the container.")


def test_a_present_can_be_wished_for_and_brought():
    from narrator import possible
    from narrator.movement import seek
    s = _s()
    p = next(iter(s.characters))
    s.location, s.present = "Kuroshio Docks", []
    assert not possible.sort_out(s, p, "I want to give Mama Sato a birthday present.", [{"quote": "a birthday present", "thing": "birthday present", "kind": "carried"}]).missing
    assert "izakaya" in seek("I wrap it and bring it to Mama Sato.", s)


def test_a_karaoke_box_has_a_microphone():
    from narrator import possible
    s = _s()
    p = next(iter(s.characters))
    use = [{"quote": "the microphone", "thing": "microphone", "kind": "carried"}]
    s.location = "Jun Arakawa's karaoke box"
    assert not possible.sort_out(s, p, "I bow and hand Bo the microphone.", use).missing
    s.location = "Kuroshio Docks"
    assert possible.sort_out(s, p, "I bow and hand Bo the microphone.", use).missing


def test_what_a_sign_says_is_not_drawn():
    from narrator.shot import _SCENERY, _WORDS_ON_IT
    assert _SCENERY.search(_WORDS_ON_IT.split("a flickering neon sign reading 'Berths 1")[0]) and _WORDS_ON_IT.split("a loaf of bread")[0] == "a loaf of bread"


def test_a_photo_taken_is_a_picture_given():
    from narrator import moments, shot
    s = _s()
    p = next(iter(s.characters))
    s.location = "Mama Sato's izakaya"
    s.log.append(f"{p}: > I take a photo of my grilled eel.")
    turn = moments._player_turns(s)
    s.moments = [{"path": "x", "player": p, "place": s.location, "turn": turn - 1}]
    assert moments.due(s, p, moments.mark(s))
    s.moments[-1]["turn"] = turn
    assert not moments.due(s, p, moments.mark(s))
    assert moments.photo("I take a photo of my grilled eel.") == "grilled eel" and "bowl" in shot.dish("grilled eel")
    assert moments.photo("I take a picture of Mei Lan while she sings.") == "Mei Lan" and not moments.of_a_thing(s, "Mei Lan") and moments.of_a_thing(s, "grilled eel")
    assert moments.photo("I am a photographer. I take a picture of the street.") == "street" and moments.photo("I take a photo.") == ""
    for no in ("I show her the picture.", "I ask if I may take her picture.", 'I say: "I take a photo of you."', "I take a photo of the kid."):
        assert moments.photo(no) is None, no


def test_outside_stays_outside():
    from narrator.referee import _just_left
    s = _s()
    s.log += ["[moved: Mama Sato's izakaya (action)]", "[moved: Ikebe Low (action)]"]
    assert _just_left(s, "Mama Sato's izakaya") and not _just_left(s, "Old Hara's clinic")


def test_the_same_remark_in_other_words_goes_and_a_new_one_stays():
    from server.narration import _retold
    s = Session(session_id="retold")
    s.log = ["Mama Sato: What’s the news from the docks? And don’t think I don’t know about the status light on that robot. It’s blinking like a lost soul."]
    assert _retold(s, "Mama Sato", "And don’t think I don’t know about that blinking status light on your robot.")
    assert _retold(s, "Mama Sato", "It’s like a lost soul, child.")
    assert not _retold(s, "Mama Sato", "The noodles are hot, and the eel is still warm.")
    assert not _retold(s, "Old Hara", "It’s like a lost soul, child.")


def test_what_hachi_hides_stays_hidden():
    from narrator import promises
    from server.narration import _TELLS_ON_HER
    for t in ("Hachi’s shell is two payments behind.", "Her rented shell is a flawless fit.", "Hachi is two installments behind.", "She just wants to be seen as ordinary.", "You see the flicker of something mechanical in her gaze.",
              "She doesn’t speak of the debt, or the shell, or the Yomi Line."):
        assert _TELLS_ON_HER.search(t), t
    for t in ("Hachi slides the case across.", "She picks up a shell from the sand.", "Your rented shell hums.", "Hachi watches the sea. Mia is two payments behind."):
        assert not _TELLS_ON_HER.search(t), t
    s = Session(session_id="t")
    promises.add_lead(s, "Find Hachi's shell payment status")
    promises.add_lead(s, "Ask Hachi about the map")
    assert s.active_objectives == ["Ask Hachi about the map"]


def test_two_words_said_again_by_the_same_person_go():
    from types import SimpleNamespace
    from server.narration import _drop_repeated_lines
    seg = lambda who, text: SimpleNamespace(speaker=who, text=text)
    s = Session(session_id="t", log=["Old Hara: You kept your word. That’s something."])
    r = SimpleNamespace(narration=[seg("Old Hara", "You’ve come back tonight. That’s something.")])
    _drop_repeated_lines(r, s)
    assert [x.text for x in r.narration] == ["You’ve come back tonight."]
    r = SimpleNamespace(narration=[seg("Old Hara", "That’s something.")])
    _drop_repeated_lines(r, s)  # alone it may stay: the speech never goes silent
    assert r.narration


def test_no_to_the_courier_job_is_heard_and_a_gesture_is_no_speech():
    from narrator.first_job import _NO_THANKS
    from narrator.speakers import is_story
    for t in ("I don't want the courier job. I tell Jun no.", "I say no to Jun.", "I don't want your job.", "I won’t do the courier job."):
        assert _NO_THANKS.search(t), t
    for t in ("I don't want trouble on the job.", "I tell Jun nobody came.", "I won't take the train."):
        assert not _NO_THANKS.search(t), t
    assert is_story("He taps the table, counting.") and not is_story("He taps the phones for Ōgane, and I let him.") and not is_story("She sings at the club.")


def test_jun_names_no_price_to_somebody_who_came_to_sing():
    from narrator.first_job import no_price
    assert no_price("", "Jun Arakawa", "The ledger’s still open. That’s five hundred for the night, or you can pay in favors. What’s your name?") == "The ledger’s still open. What’s your name?"
    assert no_price("", "Jun Arakawa", "I’ll pay you ten thousand yen for it.") == "I’ll pay you ten thousand yen for it."
    assert no_price("", "Ayane", "A quiet hour is 300 yen.") == "A quiet hour is 300 yen."


def test_a_night_for_somebody_who_is_gone(tmp_path):
    from narrator import kindness, people, possible
    from narrator.movement import ferry
    from tests.test_makeover import _game
    s = _game(tmp_path)
    s.in_combat, s.present, s.location = False, ["Hachi"], "Hachi's pier"
    assert ferry("I take the little paper boat I folded out of my pocket.", "Hachi's pier") is None and ferry("I take the old boat across.", "Hachi's pier")
    assert people.meet(s, "lone figure", "stands at the edge") is None
    before = list(s.characters["p1"].inventory)
    possible.keep_everyday(s, "p1", ["collar"])
    assert s.characters["p1"].inventory == before
    said = "I walk to the pier, because my grandmother used to take me fishing there, and tonight would have been her birthday."
    assert kindness.GRIEF in kindness.note(s, "p1", said)
    s.log.append(f"p1: > {said}")
    assert kindness.GRIEF in kindness.note(s, "p1", "I light the candle and watch it.")
    s.log += ["p1: > I walk on.", "p1: > I walk on."]
    assert kindness.note(s, "p1", "I ask my brother to call me.") == ""


def test_they_know_the_name_you_told_them():
    from narrator import memory
    s = Session(session_id="t", present=["Hachi"])
    memory.remember(s, "Hachi", "Ren told them: my grandmother was called Fumi", memory.NOTABLE)
    assert memory.told_name(s, "I ask Hachi what my grandmother was called.") == ("Hachi", "Fumi")
    assert memory.told_name(s, "I ask Hachi if she remembers my grandmother's name.") == ("Hachi", "Fumi")
    for other in ("I ask Hachi what my brother was called.", "I tell Hachi my grandmother was called Fumi.", "I ask Hachi what she is called."):
        assert memory.told_name(s, other) is None, other


def test_speech_loses_the_quotes_around_all_of_it():
    from types import SimpleNamespace
    from narrator.client import NarrationSegment
    from server.narration import _tidy
    for said, shown in (("'It’s a good name for a boat. Fumi.'", "It’s a good name for a boat. Fumi."), ("“Come in.”", "Come in."), ("It’s late.", "It’s late.")):
        r = SimpleNamespace(narration=[NarrationSegment(speaker="Hachi", text=said)])
        _tidy(r)
        assert " ".join(x.text for x in r.narration) == shown, said
