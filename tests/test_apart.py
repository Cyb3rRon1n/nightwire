"""Friends who split up: Mia went to the shrine alone, Kit said "I stay here", and both stood at the shrine (live, 2026-12-31)."""
from engine.character import CharacterSheet
from engine.session import Session
from narrator import apart, table
from server.views import build_view


def _two(*more):
    s = Session(session_id="t", location="Ikebe Low", present=["Daisuke"])
    for p, n in (("p0", "Mia"), ("p1", "Kit"), *more):
        s.characters[p] = CharacterSheet(p, n, "solo", "nomad")
    return s


def _turn(s, who, action, to=None, present=()):
    cut = apart.enter(s, who, action)
    stood = {"place": s.location, "present": list(s.present)}
    if to := apart.join(s, who, action) or to:
        s.location, s.present = to, list(present)
    apart.settle(s, who, stood, action)
    return cut


def test_one_goes_alone_and_comes_back():
    s = _two()
    assert _turn(s, "p0", "> I go to the Low-city shrine alone.", "Low-city shrine", ["Wataru Ono"]) == ""
    assert build_view(s, "p0")["location"] == "Low-city shrine" and build_view(s, "p1")["location"] == "Ikebe Low"
    assert _turn(s, "p1", "> I look for something to eat.") == "Meanwhile, in Ikebe Low."
    assert s.location == "Ikebe Low" and s.present == ["Daisuke"]
    assert "Mia is somewhere else, at Low-city shrine" in apart.note(s, "p1", "x") and "This scene is Kit's" in apart.note(s, "p1", "x")
    assert "by phone" in table.between_players(s, "p1", "Mia") and table.spoken_to(s, "p1", 'I text Mia: "Where are you?"') == "Mia"
    assert _turn(s, "p0", "> I go back to Kit.") == "Meanwhile, at Low-city shrine."
    assert s.location == "Ikebe Low" and s.apart == {} and _turn(s, "p1", "> I wave.") == ""


def test_one_stays_when_the_other_leads_on():
    s = _two()
    _turn(s, "p0", "> I go to the shrine.", "Low-city shrine")
    assert s.apart == {}  # friends go along
    assert _turn(s, "p1", "> I stay here and eat.") == "Meanwhile, in Ikebe Low."
    assert s.location == "Ikebe Low" and s.present == ["Daisuke"] and s.apart["p0"]["place"] == "Low-city shrine"


def test_staying_much_later_is_only_staying():
    s = _two()
    _turn(s, "p0", "> I go to the shrine.", "Low-city shrine")
    _turn(s, "p1", "> I look around.")
    _turn(s, "p1", "> I stay here.")
    assert s.apart == {} and s.location == "Low-city shrine"


def test_three_friends_two_go_on_together():
    s = _two(("p2", "Noa"))
    _turn(s, "p0", "> I go to the shrine on my own.", "Low-city shrine")
    _turn(s, "p1", "> I go to the docks.", "Kuroshio Docks")
    assert {p: x["place"] for p, x in s.apart.items()} == {"p0": "Low-city shrine", "p1": "Kuroshio Docks", "p2": "Kuroshio Docks"}
    assert _turn(s, "p2", "> I look at the sea.") == ""


def test_somebody_who_plays_alone_never_splits():
    s = _two()
    del s.characters["p1"]
    _turn(s, "p0", "> I go to the shrine alone.", "Low-city shrine")
    assert s.apart == {} and s.left_place is None


def test_whoever_the_friend_is_with_is_still_there():
    s = _two()
    _turn(s, "p0", "> I go to Hachi's pier alone.", "Hachi's pier", ["Hachi"])
    _turn(s, "p1", "> I go to Hachi's pier to find Mia.")
    assert s.apart == {} and s.present == ["Hachi"]


def test_wataru_is_at_his_shrine_and_jun_not_on_the_pier():
    from narrator import cast
    s = _two()
    s.location = "Low-city shrine"
    cast.refresh(s, "> I ask Wataru Ono about the phone.")
    assert "Wataru Ono" in s.present
    assert not cast.on_stage("Jun Arakawa", "You take it. Jun is waiting for it.") and cast.on_stage("Jun Arakawa", "Jun is waiting at the bar.")
