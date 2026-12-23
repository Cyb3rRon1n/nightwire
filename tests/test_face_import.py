import pytest

from narrator.design_sheets import _SHEET_TAGS
from narrator.face_import import (EDIT_W, FROM_PHOTO_NEGATIVE, VOCAB, absent, attribute_schema,
                                  attribute_tags, edit_prompt, face_picture_workflow, photo_start_workflow, prompt_tags)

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
    assert VOCAB == TRIAL_VOCAB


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


def _photo_start(attributes, positive="q, " + _SHEET_TAGS["turnaround"] + ", pos words"):
    wf = photo_start_workflow(positive, "neg words", 7, attributes, "abc.jpg")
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
    # the drawing is upper body, which HEAD_BOX assumes, not the turnaround sheet
    assert wf["6"]["inputs"]["text"] == "q, upper body, looking at viewer, pos words"
    assert wf["7"]["inputs"]["text"].startswith("neg words, multiple views, character sheet, turnaround")
    # the photo is loaded once, as picture 2 only; picture 1 is the drawing
    loads = [k for k, n in wf.items() if n["class_type"] == "LoadImage"]
    assert loads == ["40"] and wf["40"]["inputs"]["image"] == "abc.jpg"
    encodes = [n["inputs"] for n in wf.values() if n["class_type"] == "TextEncodeQwenImageEditPlus"]
    assert len(encodes) == 2
    for e in encodes:
        assert wf[e["image2"][0]]["inputs"]["image"] == ["40", 0]
        assert wf[e["image1"][0]]["class_type"] == "ImageScaleToTotalPixels"
        assert wf[e["image1"][0]]["inputs"]["image"] == ["8", 0]
    # only the head area of the edit, over the drawing
    paste = _only(wf, "ImageCompositeMasked")
    assert paste["destination"] == ["8", 0] and wf[paste["mask"][0]]["class_type"] == "MaskComposite"
    assert wf[wf[paste["source"][0]]["inputs"]["image"][0]]["class_type"] == "VAEDecode"
    assert _only(wf, "FeatherMask")["bottom"] > 0
    save = _only(wf, "SaveImage")
    assert wf["9"]["inputs"] is save and save["filename_prefix"] == "character_creator/c"
    assert save["images"] == [k for k, n in wf.items() if n["class_type"] == "ImageCompositeMasked"] + [0]


def test_photo_start_keeps_the_framing_without_the_sheet_words():
    wf = _photo_start({}, "pos words")
    assert wf["6"]["inputs"]["text"] == "upper body, looking at viewer, pos words"


def _edit_text(wf):
    return next(n["inputs"]["prompt"] for n in wf.values() if n["class_type"] == "TextEncodeQwenImageEditPlus"
                and n["inputs"]["prompt"])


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
    wf = _photo_start(attributes)
    assert _edit_text(wf) == edit_prompt(attributes) == EDIT_W + keep
    assert EDIT_W == TRIAL_EDIT_W
    assert absent(attributes) == absent_
    if "facial_hair" in attributes:
        assert edit_prompt(attributes) == edit_w({"glasses": False, **attributes})
        assert absent_ == trial_absent(attributes)
    neg = wf["7"]["inputs"]["text"]
    assert neg == ", ".join(["neg words", "multiple views, character sheet, turnaround", *absent_])
    for word in ("glasses", "beard", "goatee", "mustache", "stubble"):
        assert (word in _edit_text(wf)) == (word in keep)


@pytest.mark.parametrize("answers,expected", [
    (CASES[0][0], ["black hair", "short hair", "(curly hair:1.3), (afro:1.3)", "brown eyes", "beard"]),
    (CASES[1][0], CASES[1][1]),   # bald: no style to weight
    ({"hair_colour": "red", "hair_length": "medium", "hair_style": "straight"}, ["red hair", "medium hair"]),
])
def test_prompt_tags_weight_only_the_hair_style(answers, expected):
    from tools.photo_first.face_trial import tags, weighted
    assert prompt_tags(answers) == expected
    if set(answers) == set(VOCAB):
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
