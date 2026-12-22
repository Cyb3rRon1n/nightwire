import pytest

from narrator.face_import import (FROM_PHOTO_NEGATIVE, VOCAB, attribute_schema, attribute_tags, face_picture_workflow,
                                  photo_start_workflow)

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


@pytest.mark.parametrize("method,denoise", [("A", 0.65), ("B", 0.5)])
def test_photo_start_repaints_on_noobai_with_depth(method, denoise):
    wf = photo_start_workflow(method, "pos words", "neg words", 7, "abc.jpg")
    _links_ok(wf)
    assert wf["40"] == {"class_type": "LoadImage", "inputs": {"image": "abc.jpg"}}
    ks = wf["3"]["inputs"]
    assert ks["denoise"] == denoise and ks["seed"] == 7
    apply_ = wf[ks["positive"][0]]
    assert apply_["class_type"] == "ControlNetApplyAdvanced" and ks["negative"] == [ks["positive"][0], 1]
    assert (apply_["inputs"]["strength"], apply_["inputs"]["end_percent"]) == (0.7, 0.7)
    assert _only(wf, "ControlNetLoader")["control_net_name"] == "noob_sdxl_controlnet_depth.safetensors"
    pixels = wf[ks["latent_image"][0]]["inputs"]["pixels"]
    assert wf[apply_["inputs"]["image"][0]]["class_type"] == "DepthAnythingV2Preprocessor"
    assert wf[apply_["inputs"]["image"][0]]["inputs"] == {"image": pixels}
    scale = wf[pixels[0]]["inputs"]
    assert (scale["width"], scale["height"], scale["upscale_method"], scale["crop"]) == (896, 1152, "lanczos", "center")
    assert "NoobAI" in _only(wf, "CheckpointLoaderSimple")["ckpt_name"]
    assert not any(n["class_type"] == "EmptyLatentImage" for n in wf.values())
    assert _only(wf, "SaveImage")["filename_prefix"] == "character_creator/c"
    assert wf["6"]["inputs"]["text"] == "pos words" and wf["7"]["inputs"]["text"] == "neg words"
    if method == "A":
        assert scale["image"] == ["40", 0]
    else:
        assert wf[scale["image"][0]]["class_type"] == "VAEDecode"
        assert "qwen" in _only(wf, "UnetLoaderGGUF")["unet_name"]


def test_unknown_method_raises():
    with pytest.raises(ValueError):
        photo_start_workflow("C", "p", "n", 1)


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
