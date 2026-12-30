"""Four kinds of player on the live game, 2026-12-29: a fighter, a talker, one who only taps, a rule-breaker."""
from types import SimpleNamespace

from engine import phone
from engine.character import CharacterSheet
from engine.session import Session
from narrator import cast, clock, felt, first_job, possible, promises
from narrator.ooc import quick_answer
from narrator.referee import apply_verdict
from server.narration import _LONG_SHADOWS, _SING, _STAGE_NOTE, _YOURE_LATE, _BOY, _tidy


def _s(**kw):
    s = Session(session_id="f", **kw)
    s.characters["p"] = CharacterSheet("p", "Bram", "solo", "streetkid")
    return s


def _felt(s):
    return [line for line in s.log if line.startswith("[felt: ")]


def test_a_wound_and_a_lesson_are_said():
    s = _s()
    s.characters["p"].health, s.characters["p"].unspent_skill_points = 65, 1
    felt.body(s, "p", 80, 0)
    assert _felt(s) == ["[felt: You are hurt: health 65 of 100. Old Hara can treat it, and so can a night's sleep.]",
                        "[felt: You are learning: 1 skill point to spend, on your character sheet.]"]
    felt.body(s, "p", 65, 1)
    assert len(_felt(s)) == 2


def test_the_doctor_heals_and_only_there():
    s = _s(location="Old Hara's clinic", present=["Old Hara"])
    ask = 'I ask Old Hara: "Can you patch me up?"'
    assert not felt.wants_care(s, "p", ask, s.location)  # nothing to treat
    s.characters["p"].health = 65
    assert felt.wants_care(s, "p", ask, s.location) and not felt.wants_care(s, "p", "I sit down.", s.location)
    s.present = []
    assert not felt.wants_care(s, "p", ask, "Club stage")
    felt.heal(s, "p")
    assert s.characters["p"].health == 100 and "feeling better" in _felt(s)[0]


def test_sleep_mends():
    s = _s()
    s.characters["p"].health = 40
    clock.sleep(s, "p")
    assert s.characters["p"].health == 100


def test_trust_is_shown_when_it_moves():
    s = _s(present=["Mama Sato"])
    contact = phone.add_contact(s, "p", "Mama Sato")
    apply_verdict(s, "p", {"human_moment": "small"})  # she had no part in it
    assert contact["trust"] == 2.0
    s.log.append("Mama Sato slides you a bowl.")
    apply_verdict(s, "p", {"human_moment": "small"})
    assert contact["trust"] == 2.5 and _felt(s) == ["[felt: Mama Sato trusts you more: a good moment with you.]"]
    apply_verdict(s, "p", {"human_moment": "none", "lie_discovered_by": "Mama Sato"})
    assert contact["trust"] == 1.5 and _felt(s)[-1] == "[felt: Mama Sato trusts you less: you lied.]"
    contact["trust"] = 3.0
    apply_verdict(s, "p", {"human_moment": "small"})  # small kindness never climbs past friendly, and says nothing
    assert contact["trust"] == 3.0 and len(_felt(s)) == 2


def test_someone_away_can_be_found():
    s = _s(location="Low-city shrine")
    assert "Club stage" in possible._find(s, "Mei Lan")
    assert possible._find(s, "Ayame Tsuda") == "Try asking around Hanabira-chō."


def test_one_tap_always_leads_to_the_goal():
    s = _s(location="Ring Line", active_objectives=[promises.FIRST_JOB])
    assert first_job.next_move(s) == "I go to the Courier depot to see Hachi."
    s.location, s.present = "Courier depot", ["Hachi"]
    ask = first_job.next_move(s)
    assert first_job.step(s, "p", ask, s.location)  # the tap really gets the case
    assert first_job.next_move(s) == "I go to Jun Arakawa's karaoke box to see Jun."
    s.location, s.present = "Jun Arakawa's karaoke box", ["Jun Arakawa"]
    assert first_job.step(s, "p", first_job.next_move(s), s.location)
    assert first_job.next_move(s) == 'I ask Jun Arakawa: "Do you have work for me?"'  # and on to the next one


def test_no_price_on_jun_s_case():
    line = "The seal is standard. You'll pay 500 thousand yen for the lift."
    assert first_job.no_price("Engine: Hachi", "Hachi", line) == "The seal is standard."
    assert first_job.no_price("", "Hachi", line) == line
    assert first_job.no_price("Engine: Jun", "Jun Arakawa", "Five thousand yen. Count it.") == "Five thousand yen. Count it."


def test_no_street_event_during_the_first_handover():
    s = _s(active_objectives=[promises.SECOND_STEP])
    assert first_job.busy(s, 5) and not first_job.busy(s, 12)
    s.active_objectives = [promises.FIRST_JOB]
    assert not first_job.busy(s, 5)


def test_stray_quotes_mood_words_and_long_shadows_go():
    r = SimpleNamespace(narration=[
        SimpleNamespace(speaker="Jun Arakawa", text="'Three jobs, one tonight. It's your pick.'", mood="smirk"),
        SimpleNamespace(speaker="Mama Sato", text="neutral —but only if you bring him a favour.", mood="neutral"),
        SimpleNamespace(speaker="narrator", text="The lights flicker, casting long shadows over the docks. A dog barks.", mood=None)])
    _tidy(r)
    assert [x.text for x in r.narration] == ["Three jobs, one tonight. It's your pick.", "but only if you bring him a favour.",
                                             "The lights flicker. A dog barks."]


def test_asking_for_a_song():
    assert _SING.search("I ask Mei Lan to sing.") and _SING.search("Will you sing for me?")
    assert not _SING.search("I sing at the top of my lungs.") and not _SING.search("The birds sing.")


def test_a_call_points_to_the_phone():
    s = _s()
    phone.add_contact(s, "p", "Jun Arakawa", "fixer")
    assert "open Phone" in quick_answer(s, "p", "I call Jun and tell him his case is gone.")
    assert quick_answer(s, "p", "I call out into the dark.") is None
    s.present = ["Jun Arakawa"]
    assert quick_answer(s, "p", "I call Jun over.") is None


def test_the_case_is_with_hachi():
    s = _s(location="Kuroshio Docks", active_objectives=[promises.FIRST_JOB])
    assert possible._with_hachi(s, "p", "case") == "Hachi still has Jun's case. At this hour, try the Courier depot."
    assert possible._with_hachi(s, "p", "gun") == "" and possible._claimed_here("I steal Jun's case.") == []
    assert possible._claimed_here("I hug Jun.") == ["Jun Arakawa"]


def test_naming_juns_case_does_not_bring_jun():
    s = _s(location="Courier depot", cast_location="Kuroshio Docks", active_objectives=[promises.FIRST_JOB])
    cast.refresh(s, "I ask Hachi for Jun's case.")
    assert s.present == ["Hachi"]
    first_job.step(s, "p", "I ask Hachi for Jun's case.", s.location)
    s.present.append("Jun Arakawa")  # even if the story brings Jun along
    assert first_job.next_move(s) == "I go to Jun Arakawa's karaoke box to see Jun."
    assert first_job._HANDED.search("Hachi hands you a small, sealed case.")


def test_a_lost_fight_hurts_once():
    s = _s()
    c, lost = s.characters["p"], {"skill": "melee", "outcome": "failure"}
    felt.fight_lost(s, "p", lost, 100)
    assert c.health == 80 and "You are hurt" in _felt(s)[0]
    felt.fight_lost(s, "p", lost, 100)  # the story already took its share this turn
    felt.fight_lost(s, "p", {**lost, "outcome": "complication"}, 80)
    felt.fight_lost(s, "p", {**lost, "skill": "hacking"}, 80)
    assert c.health == 80
    c.health = 45
    felt.fight_lost(s, "p", lost, 45)
    assert c.health == 25 and "One more like that" in _felt(s)[-1]


def test_beaten_wakes_at_old_haras_owing_him():
    s = _s(location="Kuroshio Docks", present=["Hachi"], in_combat=True, active_objectives=[promises.FIRST_JOB])
    s.characters["p"].health = 11
    assert not felt.beaten(s, "p") and s.location == "Kuroshio Docks"
    s.characters["p"].health = 0
    s.pending_rolls["p"] = {"skill": "melee"}
    assert felt.beaten(s, "p") and not felt.beaten(s, "p")
    assert (s.location, s.present, s.in_combat, s.characters["p"].health) == ("Old Hara's clinic", ["Old Hara"], False, 50)
    assert s.promises[0]["who"] == "Old Hara" and not s.pending_rolls and s.active_objectives == [promises.FIRST_JOB]
    first = [line for line in s.log if line.startswith("Old Hara: ")]
    s.characters["p"].health = 5
    felt.beaten(s, "p")
    assert len(s.promises) == 1 and [line for line in s.log if line.startswith("Old Hara: ")][-1] not in first


def test_songs_and_stage_notes():
    s = _s()
    felt.sing(s), felt.sing(s)
    assert len(set(s.log)) == 2 and all(line.startswith("Mei Lan: ♪") for line in s.log)
    assert _STAGE_NOTE.sub("", "Hachi rents a bay here. Hazard: a parcel belongs to them. Hook: nobody registered it.") == "Hachi rents a bay here."
    assert _LONG_SHADOWS.sub("", "Lanterns sway, casting long, flickering shadows on the wet pavement.") == "Lanterns sway."


def test_kindness_counts_once_in_a_while_and_threats_are_no_goals():
    s = _s(present=["Mama Sato"], log=["Mama Sato slides you a bowl."])
    phone.add_contact(s, "p", "Mama Sato")
    for _ in range(2):
        apply_verdict(s, "p", {"human_moment": "small"})
    assert len(_felt(s)) == 1
    promises.add_lead(s, "Pay up, or walk away")
    assert s.active_objectives == [] and "don't follow" in possible.answer(["You reach for the asdfgh."], "asdfgh")


def test_healing_is_said_once():
    s = _s()
    s.characters["p"].health = 90
    felt.body(s, "p", 70, 0)
    felt.heal(s, "p")
    assert _felt(s) == ["[felt: You are feeling better: health 100 of 100.]"]


def test_the_page_can_tell_its_answer_from_other_news():
    from server.views import build_view
    s = _s()
    s.log = ["The rain falls."]
    before = build_view(s, "p")["answered"]
    s.log.append("[image: x.png]")
    assert build_view(s, "p")["answered"] == before
    s.log.append("p: I wait.")
    assert build_view(s, "p")["answered"] == before + 1


def test_being_beaten_is_a_big_moment():
    from narrator import cinema
    s = _s(location="Kuroshio Docks")
    s.characters["p"].portrait_path = "p.png"
    before = cinema.mark(s, "p")
    s.characters["p"].health = 0
    felt.beaten(s, "p")
    assert cinema.scene(s, "p", before).title == "Beaten down"


def test_an_evening_ends_on_something_open():
    from narrator import hook
    s = _s(active_objectives=[promises.FIRST_JOB, "Find out who jammed the crane"])
    assert "Hachi won't hold" in hook.tonight(s)
    clock.sleep(s, "p")
    assert any("Hachi won't hold" in line for line in s.log)
    assert hook.tonight(s) == "One thing will not leave you alone: find out who jammed the crane."  # not the same line twice
    s.active_objectives, s.promises = [], [{"who": "Old Hara", "what": "a favor", "turn": 1, "called_in": False}]
    assert hook.tonight(s) == "Old Hara has not forgotten what you owe: a favor."


def test_nobody_is_always_late_and_no_gender_is_guessed():
    late = lambda x: _YOURE_LATE.sub("", x)  # noqa: E731
    assert late("You’re late. The whiskey's cold.") == "The whiskey's cold." == late("Nori. You're late. The whiskey's cold.")
    assert late("Child, you're late. The fish has gone cold.") == "The fish has gone cold."
    assert late("You're late.") == "You're late." and late("You're late, but I like that.") == "You're late, but I like that."
    assert _BOY.sub(r"\1kid", "You're just a boy with a broken nose.") == "You're just a kid with a broken nose."
    assert _BOY.sub(r"\1kid", "Sit down, girl.") == "Sit down, kid." and _BOY.sub(r"\1kid", "The boy ran.") == "The boy ran."


def test_a_debt_is_told_to_you():
    from narrator import hook
    s = _s()
    s.characters["p"].health = 0
    felt.beaten(s, "p")
    assert hook.tonight(s) == "Old Hara has not forgotten what you owe: a favor for mending you."


def test_people_do_not_hand_each_other_their_lines():
    import asyncio
    from server.narration import _not_borrowed, _not_late, _own_words
    s = _s(location="Club stage")
    s.log = ["Jun Arakawa: I've got a job for you, just ask about the Tsuda girl."]
    ayame = "You want work? Ask about the Tsuda girl. She’s the one who owes me nothing."
    act = 'I ask Ayame Tsuda: "Do you have work for me?"'
    assert _not_borrowed(s, "Mama Sato", "The streets are quiet. Ask about the Tsuda girl.", "How was your day?") == "The streets are quiet."
    assert _not_borrowed(s, "Jun Arakawa", ayame, "Hello.") == ayame.replace("’", "’")  # his own words are his
    assert "Tsuda girl" in _not_borrowed(s, "Mama Sato", "Ask about the Tsuda girl at the club.", "Who is the Tsuda girl?")

    class Client:
        async def judge(self, messages, schema):
            return {"answer": "A courier lost a parcel in Tenjō. Find it before noon."}
    r = SimpleNamespace(narration=[SimpleNamespace(speaker="Ayame Tsuda", text=ayame, mood=None)])
    asyncio.run(_own_words(r, s, Client(), act))
    assert r.narration[0].text == "A courier lost a parcel in Tenjō. Find it before noon."
    assert _not_late("Child, you’re late. Wash those cups.") == "Wash those cups." and _not_late("You're late.") == "You're late."
    assert first_job.no_price("Engine: Hachi", "Hachi", "Jun Arakawa's case is not for me. Mind the gap.") == "Mind the gap."
