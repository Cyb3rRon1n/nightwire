import re

import pytest

from narrator.design_sheets import CHARACTER_SHEET_STYLE
from narrator.face_import import (ADULT_NEGATIVE, EDIT_FACE, EDIT_W, FROM_PHOTO_NEGATIVE, LIKENESS, PHOTO_NEGATIVE,
                                  PIER, VOCAB, absent, attribute_schema, attribute_tags, edit_prompt, face_picture_workflow,
                                  photo_start_workflow, prompt_tags)
from narrator.image_prompt import STYLE

CASES = [
    ({"hair_colour": "black", "hair_length": "short", "hair_style": "coily", "eye_colour": "brown", "glasses": False,
      "facial_hair": "beard", "freckles": False},
     ["black hair", "short hair", "curly hair, afro", "brown eyes", "beard"]),
    ({"hair_colour": "none", "hair_length": "bald", "hair_style": "shaved", "eye_colour": "green", "glasses": True,
      "facial_hair": "goatee", "freckles": True}, ["bald", "green eyes", "glasses", "goatee", "freckles"]),
]


def _links_ok(wf):
    for n in wf.values():
        for v in n["inputs"].values():
            assert not isinstance(v, list) or v[0] in wf


def _only(wf, kind):
    found = [n["inputs"] for n in wf.values() if n["class_type"] == kind]
    assert len(found) == 1, kind
    return found[0]


@pytest.mark.parametrize("answers,expected", CASES)
def test_tags_match_the_trial(answers, expected):
    from tools.photo_first.face_trial import VOCAB as TRIAL_VOCAB, tags
    assert attribute_tags(answers) == tags(answers) == expected
    assert {k: v for k, v in VOCAB.items() if k not in ("age_band", "face_shape")} == TRIAL_VOCAB


def test_unknown_or_out_of_vocabulary_answers_are_dropped():
    assert attribute_tags({}) == []
    assert attribute_tags({"hair_colour": "green", "hair_length": "long", "eye_colour": ["x"], "glasses": "yes",
                           "facial_hair": "beard", "age": 30}) == ["long hair", "beard"]


def test_schema_covers_the_vocabulary():
    s = attribute_schema()
    assert s["type"] == "object" and s["required"] == list(VOCAB) == list(s["properties"])
    assert s["properties"]["glasses"] == {"type": "boolean"}
    assert s["properties"]["eye_colour"] == {"type": "string", "enum": VOCAB["eye_colour"]}


def test_from_photo_negative():
    assert FROM_PHOTO_NEGATIVE == "nude, nsfw, cleavage, revealing clothes, see-through, suggestive, lighter skin"


def _sheet_prompt():
    from narrator.design_sheets import candidate_prompt
    from tools.character_answers import to_design
    return candidate_prompt(to_design({"name": "V", "presentation": "masculine", "skin": "dark skin"}, "player", 1))


def _photo_start(attributes, edit="edit words", prompt=None):
    pos, neg = prompt or _sheet_prompt()
    wf = photo_start_workflow(pos, neg, 7, attributes, edit, "abc.jpg")
    _links_ok(wf)
    return wf


def test_photo_start_draws_from_words_then_puts_the_face_on():
    wf = _photo_start({"glasses": False, "facial_hair": "none"})
    ks = wf["3"]["inputs"]
    assert ks["seed"] == 7 and ks["denoise"] == 1.0 and wf[ks["latent_image"][0]]["class_type"] == "EmptyLatentImage"
    assert (wf["5"]["inputs"]["width"], wf["5"]["inputs"]["height"]) == (896, 1152)
    assert "NoobAI" in _only(wf, "CheckpointLoaderSimple")["ckpt_name"]
    assert "qwen" in _only(wf, "UnetLoaderGGUF")["unet_name"]
    assert not any(n["class_type"].startswith("ControlNet") for n in wf.values())
    # the photo is loaded once, as picture 2 only; picture 1 is the drawing
    loads = [k for k, n in wf.items() if n["class_type"] == "LoadImage"]
    assert loads == ["40"] and wf["40"]["inputs"]["image"] == "abc.jpg"
    encodes = [n["inputs"] for n in wf.values() if n["class_type"] == "TextEncodeQwenImageEditPlus"]
    assert len(encodes) == 2 and encodes[0]["prompt"] == "edit words"
    for e in encodes:
        assert wf[e["image2"][0]]["inputs"]["image"] == ["40", 0]
        assert wf[e["image1"][0]]["class_type"] == "ImageScaleToTotalPixels"
        assert wf[e["image1"][0]]["inputs"]["image"] == ["8", 0]
    # only the head area of the edit, over the drawing
    paste = _only(wf, "ImageCompositeMasked")
    assert paste["destination"] == ["8", 0] and wf[paste["mask"][0]]["class_type"] == "MaskComposite"
    assert wf[wf[paste["source"][0]]["inputs"]["image"][0]]["class_type"] == "VAEDecode"
    save = _only(wf, "SaveImage")
    assert wf["9"]["inputs"] is save and save["filename_prefix"] == "character_creator/c"
    assert save["images"] == [k for k, n in wf.items() if n["class_type"] == "ImageCompositeMasked"] + [0]


def test_the_head_paste_leaves_the_drawings_clothes_and_background():
    wf = _photo_start({})
    # HEAD_BOX 242..778 x 272..834 (537 x 562): 188 each side, 394 up, 140 down
    box = next(n["inputs"] for n in wf.values() if n["class_type"] == "SolidMask" and n["inputs"]["value"] == 1.0)
    at = _only(wf, "MaskComposite")
    assert (at["x"], at["y"], box["width"], box["height"]) == (54, 0, 842, 974)
    feather = _only(wf, "FeatherMask")
    assert [feather[s] for s in ("left", "top", "right", "bottom")] == [89, 0, 0, 89]


def test_photo_start_draws_in_the_trials_words_not_the_sheets():
    from tools.photo_first.face_trial import PIER as TRIAL_PIER
    wf = _photo_start({"facial_hair": "moustache"})
    pos, neg = wf["6"]["inputs"]["text"], wf["7"]["inputs"]["text"]
    assert PIER == TRIAL_PIER and STYLE in pos and pos.endswith(f"upper body, looking at viewer, city street at night, {PIER}")
    assert "solo, upper body, portrait, looking at viewer" in pos and "dark skin" in pos
    for gone in (CHARACTER_SHEET_STYLE, "grey background", "even lighting", "front lighting", "turnaround", "full body"):
        assert gone not in pos
    for gone in ("scenery", "background clutter", "dark face", "black background", "white background", "low key"):
        assert gone not in neg
    assert neg.endswith(f"{PHOTO_NEGATIVE}, beard, goatee, stubble")
    assert "simple background" in neg and "(realistic:1.4)" in neg   # the realism guard stays


@pytest.mark.parametrize("prompt", [("pos words", "neg"), (f"{CHARACTER_SHEET_STYLE}, pos words", "neg")])
def test_photo_start_refuses_anything_but_the_sheet_prompt(prompt):
    with pytest.raises(ValueError):
        photo_start_workflow(*prompt, 1, {}, "edit")


def test_put_face_refuses_to_overwrite_nodes():
    from narrator.face_import import _put_face
    with pytest.raises(ValueError, match="overwrite"):
        _put_face({"10": {}}, ["8", 0], ["40", 0], "p", 1, (0.2, 0.2, 0.4, 0.4), (100, 100))


@pytest.mark.parametrize("attributes,keep,absent_", [
    ({"glasses": True, "facial_hair": "moustache"}, " Keep their glasses and mustache exactly as in picture 2.",
     ["beard", "goatee", "stubble"]),
    ({"glasses": False, "facial_hair": "beard"}, " Keep their beard exactly as in picture 2.", ["goatee"]),
    ({"glasses": True}, " Keep their glasses exactly as in picture 2.", []),   # facial hair answered by the player
    ({"glasses": False, "facial_hair": "none"}, "", ["beard", "goatee", "mustache", "stubble"]),
    ({}, "", []),
])
def test_the_edit_names_only_what_the_photo_shows(attributes, keep, absent_):
    from tools.photo_first.face_trial import EDIT_W as TRIAL_EDIT_W, absent as trial_absent, edit_w
    assert edit_prompt(attributes) == EDIT_W + keep + LIKENESS and EDIT_W == TRIAL_EDIT_W
    assert edit_prompt(attributes, own_hair=True) == EDIT_FACE + keep + LIKENESS
    assert absent(attributes) == absent_
    if "facial_hair" in attributes:
        assert edit_prompt(attributes) == edit_w({"glasses": False, **attributes}) + LIKENESS
        assert absent_ == trial_absent(attributes)
    for word in ("glasses", "beard", "goatee", "mustache", "stubble"):
        assert (word in edit_prompt(attributes)) == (word in keep)
    assert _photo_start(attributes)["7"]["inputs"]["text"].endswith(", ".join([PHOTO_NEGATIVE, *absent_]))


def _tags(wf, node):
    return wf[node]["inputs"]["text"].split(", ")


@pytest.mark.parametrize("band,years,old", [("20s", 25, False), ("30s", 35, False), ("40s", 45, False), ("50s", 55, True),
                                            ("60s+", 65, True)])
def test_photo_start_draws_the_read_age(band, years, old):
    pos = _tags(_photo_start({"age_band": band}), "6")
    assert f"{years} years old" in pos and ("wrinkles" in pos) == ("crow's feet" in pos) == old
    assert "defined jawline" not in pos and {"mature", "adult", "mature face"} <= set(pos)


@pytest.mark.parametrize("shape,words", [("round", "round face, full cheeks, soft jawline"), ("oval", "oval face"),
                                         ("square", "square jaw"), ("long", "long face"), (None, "")])
def test_photo_start_draws_the_read_face_shape_and_keeps_the_adult_guards(shape, words):
    from tools.imagegen import MATURE_18_NEG
    from tools.photo_first.face_trial import LIKENESS as TRIAL_LIKENESS
    assert LIKENESS != TRIAL_LIKENESS and ADULT_NEGATIVE == MATURE_18_NEG
    assert not re.search(r"\bage\b", edit_prompt({}) + edit_prompt({}, own_hair=True))
    wf = _photo_start({"face_shape": shape} if shape else {})
    assert words in wf["6"]["inputs"]["text"]
    neg = _tags(wf, "7")
    guards = set(_sheet_prompt()[1].split(", ")) | set(MATURE_18_NEG.split(", "))
    for t in ("child", "loli", "shota", "underage", "young", "teenage", "aged down", "child face", "baby face", "youthful face"):
        assert t in guards and t in neg
    assert ("round face" in neg) == (shape != "round")
    assert set(MATURE_18_NEG.split(", ")) - set(neg) == ({"round face"} if shape == "round" else set())


def test_an_under_age_reading_cannot_be_drawn():
    assert min(int(b[:2]) for b in VOCAB["age_band"]) == 20
    pos = _photo_start({"age_band": "teens"})["6"]["inputs"]["text"]
    assert "years old" not in pos


def test_an_answered_hair_keeps_the_drawings_hair():
    assert "and hair" not in EDIT_FACE and "Keep picture 1's hair exactly as it is." in EDIT_FACE
    assert "face and hair" in EDIT_W


@pytest.mark.parametrize("answers,expected", [
    (CASES[0][0], ["black hair", "short hair", "(curly hair:1.3), (afro:1.3)", "brown eyes", "beard"]),
    ({"hair_colour": "black", "hair_length": "very short", "hair_style": "shaved"},   # no plain repeat of the style
     ["black hair", "(very short hair:1.3), (buzz cut:1.3)"]),
    (CASES[1][0], CASES[1][1]),   # bald: no style to weight
    ({"hair_colour": "red", "hair_length": "medium", "hair_style": "straight"}, ["red hair", "medium hair"]),
])
def test_prompt_tags_weight_only_the_hair_style(answers, expected):
    from tools.photo_first.face_trial import tags, weighted
    assert prompt_tags(answers) == expected
    from tools.photo_first.face_trial import VOCAB as TRIAL_VOCAB
    if set(answers) == set(TRIAL_VOCAB):
        assert expected == weighted(answers, tags(answers))


def test_face_picture_pastes_only_the_grown_head_box():
    wf = face_picture_workflow("pic.jpg", "face.jpg", (0.4, 0.3, 0.6, 0.5), 3, (1000, 800))
    _links_ok(wf)
    assert wf["40"]["inputs"]["image"] == "pic.jpg" and wf["41"]["inputs"]["image"] == "face.jpg"
    assert wf[wf["10"]["inputs"]["image2"][0]]["inputs"]["image"] == ["41", 0]
    solids = {n["inputs"]["value"]: n["inputs"] for n in wf.values() if n["class_type"] == "SolidMask"}
    assert (solids[0.0]["width"], solids[0.0]["height"]) == (1000, 800)
    # face box 400..600 x 240..400 (200 x 160): 120 each side, 144 up, 80 down
    assert (solids[1.0]["width"], solids[1.0]["height"]) == (440, 384)
    at = _only(wf, "MaskComposite")
    assert (at["x"], at["y"], at["operation"]) == (280, 96, "add")
    feather = _only(wf, "FeatherMask")
    assert [feather[s] for s in ("left", "top", "right", "bottom")] == [33, 33, 33, 33]
    assert wf["9"]["class_type"] == "ImageScaleToTotalPixels"  # no crop, so the pasted head lines up
    assert wf["12"]["inputs"]["pixels"] == ["9", 0]
    assert wf["10"]["inputs"]["image1"] == wf["11"]["inputs"]["image1"] == ["9", 0]
    paste = _only(wf, "ImageCompositeMasked")
    assert paste["destination"] == ["40", 0] and (paste["x"], paste["y"], paste["resize_source"]) == (0, 0, False)
    assert wf[paste["mask"][0]]["class_type"] == "MaskComposite"
    back = wf[paste["source"][0]]["inputs"]
    assert wf[back["image"][0]]["class_type"] == "VAEDecode"
    assert wf[back["width"][0]]["class_type"] == "GetImageSize" and (back["width"][1], back["height"][1]) == (0, 1)
    assert _only(wf, "SaveImage")["filename_prefix"] == "character_creator/f"
    assert wf["10"]["inputs"]["prompt"] == EDIT_W   # no reading of the face photo here


def test_box_is_clipped_and_not_feathered_along_the_picture_edge():
    wf = face_picture_workflow("p.jpg", "f.jpg", (0.0, 0.0, 0.2, 0.2), 1, (1000, 1000))
    at = _only(wf, "MaskComposite")
    feather = _only(wf, "FeatherMask")
    assert (at["x"], at["y"]) == (0, 0)
    assert [feather[s] for s in ("left", "top", "right", "bottom")] == [0, 0, 33, 33]


@pytest.mark.parametrize("box", [(0.6, 0.3, 0.4, 0.5), (0.4, 0.5, 0.6, 0.5), (-0.1, 0.3, 0.6, 0.5), (0.4, 0.3, 0.6, 1.1),
                                 (400, 240, 600, 400)])
def test_face_picture_rejects_a_bad_box(box):
    with pytest.raises(ValueError):
        face_picture_workflow("p.jpg", "f.jpg", box, 1, (1000, 800))
