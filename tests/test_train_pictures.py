import json

from narrator.designs import Design, WardrobeState as Wardrobe
from tools.train.pictures import practice_unit, propose
from tools.train.shots import practice_shots as shots_for


def _design(name, states=("signature", "work")):
    return Design(name=name, kind="character", source=f"npc:{name}", presentation="feminine", tags="black hair",
                  status="approved", wardrobe={s: Wardrobe(text=s, tags=s) for s in states})


def test_shots_cover_every_state_least_recently_tested_first_and_honour_the_focus():
    designs = {"nagi-sumida": _design("Nagi"), "hachi": _design("Hachi", ("signature",))}
    units = shots_for(designs, history={"nagi-sumida/signature": 100.0, "nagi-sumida/work": 50.0})
    keys = [f"{u['character']}/{u['state']}" for u in units]
    assert keys[0] == "hachi/signature" and keys.index("nagi-sumida/work") < keys.index("nagi-sumida/signature")
    assert {u["label"] for u in units} == {"Front", "Three-quarter", "Three-quarter front"}
    assert len({u["id"] for u in units}) == len(units)
    assert {u["character"] for u in shots_for(designs, {}, focus="hachi")} == {"hachi"}


def test_drafts_and_places_are_never_test_shots():
    d = _design("Draft"); d.status = "draft"
    assert shots_for({"draft": d}, {}) == []


def test_an_outfit_flag_becomes_a_negative_word_to_try():
    assert propose(["brown jacket (0.68), sheet has black jacket", "white apron (0.77) is in the negative",
                    "brown jacket (0.70), sheet has black jacket"]) == ["brown jacket", "(white apron:1.3)"]
    assert propose(["hands: 5 for 1 heads"]) == []


async def test_a_flagged_shot_is_re_rendered_with_the_fix_and_kept_as_a_before_after_finding(tmp_path):
    renders = []
    async def render(pos, neg, seed):
        renders.append(neg)
        return f"png{len(renders)}".encode()
    async def check(path, character, state):
        return {"hands_fail": False, "flags": [] if len(renders) > 1 else ["brown jacket (0.68), sheet has black jacket"]}
    unit = {"id": "daichi-tanabe/signature/headangle-front", "character": "daichi-tanabe", "state": "signature",
            "kind": "headangle", "label": "Front"}
    r = await practice_unit(unit, render=render, check=check, prompts=lambda u: ("pos", "neg"), out=tmp_path, seed=7)
    f = r["finding"]
    assert renders == ["neg", "neg, brown jacket"]
    assert f["proposal"] == ["brown jacket"] and f["fixed"] and (tmp_path / f["before"]).read_bytes() == b"png1"
    assert json.dumps(r)  # the run log stores it as JSON


async def test_a_clean_shot_makes_no_finding_and_a_hand_failure_does(tmp_path):
    async def render(pos, neg, seed):
        return b"png"
    async def clean(path, c, s):
        return {"hands_fail": False, "flags": []}
    async def hands(path, c, s):
        return {"hands_fail": True, "flags": ["hands: 5 for 1 heads"]}
    unit = {"id": "x/signature/headangle-front", "character": "x", "state": "signature", "kind": "headangle", "label": "Front"}
    args = dict(render=render, prompts=lambda u: ("p", "n"), out=tmp_path, seed=1)
    assert (await practice_unit(unit, check=clean, **args))["finding"] is None
    assert (await practice_unit(unit, check=hands, **args))["finding"]["kind"] == "hands"


def test_shot_prompts_are_the_sheets_own_head_angle_and_body_view_prompts():
    from pathlib import Path
    from tools.train.pictures import shot_prompts
    p = shot_prompts(Path("narrator/worlds/designs"))
    head = p({"character": "nagi-sumida", "state": "signature", "kind": "headangle", "label": "Three-quarter"})
    body = p({"character": "nagi-sumida", "state": "signature", "kind": "view", "label": "Three-quarter front"})
    assert "three-quarter view" in head[0] and "portrait, head and shoulders" in head[0]
    assert "full body" in body[0] and "tattoo" in head[1]


async def test_renders_carry_the_house_style_at_its_weight():
    from tools.train.pictures import make_render
    class B:
        async def run_workflow(self, wf):
            self.wf = wf
            return b"png"
    b = B()
    await make_render(b, "style-house_style.png")("portrait, head and shoulders, x", "neg", 3)
    assert b.wf["63"]["inputs"]["weight"] == 0.4 and b.wf["62"]["inputs"]["image"] == "style-house_style.png"
    assert b.wf["5"]["inputs"]["width"] == 1024


async def test_held_out_shots_are_measured_not_tuned_and_a_failed_regression_is_a_finding(tmp_path):
    async def render(pos, neg, seed):
        return b"png"
    async def flagged(path, c, s):
        return {"hands_fail": False, "flags": ["brown jacket (0.68), sheet has black jacket"]}
    base = {"character": "d", "state": "signature", "kind": "headangle", "label": "Front"}
    args = dict(render=render, check=flagged, prompts=lambda u: ("p", "n"), out=tmp_path, seed=1)
    assert (await practice_unit({**base, "id": "d/s/front", "heldout": True}, **args))["finding"] is None
    reg = await practice_unit({**base, "id": "regression-d/s/front", "regression": "train--1"}, **args)
    assert reg["finding"]["flags"][0].startswith("regression: ")
