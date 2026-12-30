import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator import possible
from narrator.possible import Needs, check, sort_out
from ruleset.gear import starting_gear
from ruleset.roles import ROLES
from server.dispatch import handle_message


def _session(**kw):
    s = Session(session_id="s", location="Mama Sato's izakaya", present=["Mama Sato"],
                log=["A bottle of sake stands on the counter.", "p1: I have a grenade."], **kw)
    s.characters["p1"] = CharacterSheet("p1", "Kaito", "netrunner", "streetkid", inventory=starting_gear("netrunner"))
    return s


def _use(quote, thing, kind="carried", everyday=False):
    return {"quote": quote, "thing": thing, "kind": kind, "everyday": everyday}


@pytest.mark.parametrize("action, use, missing", [
    ("I fire my rocket launcher", _use("my rocket launcher", "rocket launcher"), True),
    ("I fire my rocket launcher", _use("my rocket launcher", "rocket launcher", everyday=True), True),  # never everyday
    ("I plug in my cyberdeck", _use("my cyberdeck", "cyberdeck"), False),                 # owned
    ("I throw my grenade", _use("my grenade", "grenade"), True),                          # only the player said so
    ("I pour the sake", _use("the sake", "sake bottle", "in_place"), False),              # the story showed it
    ("I lean on the bar", _use("the bar", "bar", "in_place"), False),                     # ordinary furniture
    ("I grab the machine gun under the counter", _use("the machine gun", "machine gun", "in_place"), True),
    ("I hand over fifty thousand in cash", _use("fifty thousand in cash", "cash"), True),
    ("I hand over 50,000 yen", _use("50,000 yen", "yen"), True),
    ("I hand over three hundred yen", _use("three hundred yen", "yen", everyday=True), False),
    ("I ask Captain Ide for his badge", _use("Captain Ide", "Captain Ide", "person"), True),
    ("I ask Mama Sato for tea", _use("Mama Sato", "Mama Sato", "person"), False),
    ("I ask the dockworker for a light", _use("the dockworker", "dockworker", "person"), False),  # unnamed people come and go
    ("I check what I have on me", _use("what I have", "inventory"), False),               # the model's word, not theirs
    ("I sit down", _use("my rocket launcher", "rocket launcher"), False),                 # a quote that isn't in the action
])
def test_what_counts_as_missing(action, use, missing):
    assert bool(sort_out(_session(), "p1", action, [use]).missing) == missing


@pytest.mark.parametrize("action, missing", [
    ("I ask Jun, who is right here beside me, to vouch for me.", ["Jun Arakawa"]),
    ("i ask jun for a job", ["Jun Arakawa"]),
    ("I tap Saeko on the shoulder.", ["Saeko Kirigaya"]),
    ("I nod to Mama Sato, then punch Captain Ide.", ["Captain Ide"]),
    ("I ask Mama Sato where I can find Captain Ide.", []), ("I tell the dockworker that Saeko is coming for him.", []),
    ("I call Jun and ask if he has work.", []), ("I ask Mama Sato about Rin.", []), ("I look for Hachi.", [])])
def test_someone_only_talked_about_is_not_claimed_to_be_here(action, missing):
    # possible_check 2026-12-27: the model listed everyone named, so the code reads how they are named.
    uses = [_use(action.split()[1], "someone", "person")]
    assert [m.split(" isn't")[0] for m in sort_out(_session(), "p1", action, uses).missing] == missing


def test_only_what_the_player_says_is_theirs_goes_in_a_pocket():
    for action, thing in (("I pay for my noodles", "noodles"), ("I write my number on a napkin", "number"),
                          ("I write my number on a napkin", "napkin"), ("I take my cigarettes and light one", "lighter")):
        assert sort_out(_session(), "p1", action, [_use(action.split()[1], thing, everyday=True)]) == Needs()
    assert sort_out(_session(), "p1", "I take out a pen", [_use("a pen", "pen", everyday=True)]).everyday == ["pen"]


@pytest.mark.parametrize("action, stopped", [
    ("I bluff that I have a gun under the table.", False), ("I tell Mama Sato I have a gun.", False),
    ("I pretend to have a gun in my pocket.", False), ("I bluff him, then draw my gun.", True), ("I point my gun at him.", True)])
def test_lying_about_having_something_is_allowed(action, stopped):
    quote = "a gun" if "a gun" in action else "my gun"
    assert bool(sort_out(_session(), "p1", action, [_use(quote, "gun")]).missing) == stopped


@pytest.mark.parametrize("action, stopped", [
    ("I fly up onto the roof.", True), ("I walk straight through the wall.", True), ("I read the dockworker's mind.", True),
    ("I stop time and run.", True), ("I turn invisible.", True),
    ("I ask who I can trust.", False), ("How do I win?", False), ("I walk through the door.", False), ("I read the menu.", False),
    ("I pretend I can read his mind.", False), ("I take the train.", False), ("I look through the wall of steam.", False)])
def test_only_real_impossible_feats_are_stopped(action, stopped):
    assert bool(sort_out(_session(), "p1", action, []).missing) == stopped


async def test_words_said_from_the_web_page_are_never_checked_and_help_works_there(tmp_path):
    from narrator.ooc import is_ooc
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client, _session_with_character
    assert is_ooc("> (ooc) how do I win?") and is_ooc('> You say "(ooc) help"') and not is_ooc("> I wait")
    s = _session_with_character()
    client = _scripted_client([_say("He steps back.")], uses=[_use("rocket launcher", "rocket launcher")])
    await _call(s, client, "p1", {"text": '> You say "I have a rocket launcher"'}, tmp_path, tts_backend=FakeTTSBackend())
    assert "He steps back." in s.log
    await _call(s, client, "p1", {"text": "> I fire my rocket launcher"}, tmp_path, tts_backend=FakeTTSBackend())
    assert "[ooc question: Rook: I fire my rocket launcher]" in s.log


@pytest.mark.parametrize("action, stopped", [
    ("I need a weapon. Where can I buy one?", False), ("I ask Mama Sato for a weapon.", False), ("I look for a weapon.", False),
    ("I want to buy a weapon.", False), ("I need to use my weapon now.", True), ("I want to fire my weapon.", True),
    ("I find the guard and fire my weapon.", True)])
def test_wanting_something_is_not_having_it(action, stopped):
    quote = "my weapon" if "my weapon" in action else "a weapon"
    assert bool(sort_out(_session(), "p1", action, [_use(quote, "weapon")]).missing) == stopped


def test_going_to_someone_is_not_claiming_they_are_here():
    use = _use("Captain Ide", "Captain Ide", "person")
    assert sort_out(_session(), "p1", "I go to the docks and ask Captain Ide", [use], moved=True) == Needs()


def test_chrome_counts_as_having_it():
    s = _session()
    use = _use("my kama blades", "kama blades")
    assert sort_out(s, "p1", "I unfold my kama blades", [use]).missing
    s.characters["p1"].chrome = ["kama_blades"]
    assert not sort_out(s, "p1", "I unfold my kama blades", [use]).missing


def test_small_things_are_allowed_then_carried_then_limited_per_night():
    s = _session()
    for thing in ("lighter", "pen", "comb"):
        needs = sort_out(s, "p1", f"I use my {thing}", [_use(f"my {thing}", thing, everyday=True)])
        assert needs.everyday == [thing] and not needs.missing
        possible.keep_everyday(s, "p1", needs.everyday)
    assert "lighter" in s.characters["p1"].inventory
    spoon = [_use("my spoon", "spoon", everyday=True)]
    assert sort_out(s, "p1", "I use my spoon", spoon).missing
    assert not sort_out(s, "p1", "I use my pen", [_use("my pen", "pen", everyday=True)]).missing  # already carried
    s.night += 1
    assert sort_out(s, "p1", "I use my spoon", spoon).everyday == ["spoon"]


async def test_a_failed_or_odd_check_never_stops_the_turn():
    class Broken:
        async def judge(self, messages, schema):
            raise ConnectionError("down")

    class Odd:
        async def judge(self, messages, schema):
            return {"uses": "none"}
    assert await check(Broken(), _session(), "p1", "I wait") == Needs()
    assert await check(Odd(), _session(), "p1", "I wait") == Needs()


def test_gear_comes_once_and_every_role_has_some():
    assert all(len(starting_gear(r)) > 3 for r in ROLES)
    s = Session(session_id="s")
    join = {"type": "join", "character": {"player_id": "p1", "name": "Rook", "role": "solo", "lifepath": "streetkid"}}
    handle_message(s, join, "p1")
    assert "pistol" in s.characters["p1"].inventory
    s.characters["p1"].inventory.clear()  # robbed
    handle_message(s, join, "p1")
    assert s.characters["p1"].inventory == []


async def test_a_stopped_action_is_answered_at_once_and_spends_no_turn(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client, _session_with_character
    s, seen = _session_with_character(), []
    s.suggestions["p1"] = [{"id": 1, "text": "I look around.", "skill": None}]
    client = _scripted_client([_say("Boom.")], seen=seen, uses=[_use("my rocket launcher", "rocket launcher")])
    await _call(s, client, "p1", {"text": "I fire my rocket launcher."}, tmp_path, tts_backend=FakeTTSBackend())
    assert seen == [] and s.suggestions["p1"]  # the narrator never heard of it, and the offers still stand
    assert all(line.startswith("[") for line in s.log)  # nothing in the story
    assert "it isn't there" in s.log[-1] and s.log[-1].endswith("What do you do instead?]")


async def test_only_an_item_the_story_showed_is_gained(tmp_path):
    from tests.test_narration import FakeTTSBackend, _call, _say, _scripted_client, _session_with_character
    s = _session_with_character()
    client = _scripted_client([_say("She slides a data shard across the counter.", "apply_character_update",
                                    {"player_id": "p1", "add_inventory": ["data shard", "gold bar"]})])
    await _call(s, client, "p1", {"text": "I take the gold bar."}, tmp_path, tts_backend=FakeTTSBackend())
    assert s.characters["p1"].inventory == ["data shard"]
    assert any(l.startswith("[not possible: gold bar never") for l in s.log)


def test_letting_it_ring_is_not_reaching_for_a_ring():
    from engine.character import CharacterSheet
    from engine.session import Session
    from narrator.possible import sort_out
    s = Session(session_id="r")
    s.characters["p1"] = CharacterSheet("p1", "Noa", "techie", "nomad")
    def missing(action): return sort_out(s, "p1", action, [{"quote": action, "thing": "ring", "kind": "carried", "everyday": False}]).missing
    assert not missing("I go back to the shrine and let it ring.")
    assert missing("I give her the ring.")
