from tools.music.generate import music_workflow, take_name


def test_music_workflow_links_point_at_real_outputs():
    wf = music_workflow("chillwave", 95, "A minor", 60.0, 11)
    for node in wf.values():
        for value in node["inputs"].values():
            if isinstance(value, list):
                assert value[0] in wf, value
    assert wf["3"]["inputs"]["lyrics"] == "[Instrumental]"
    assert wf["6"]["inputs"]["negative"] == ["4", 0] and wf["4"]["class_type"] == "ConditioningZeroOut"
    assert (wf["6"]["inputs"]["steps"], wf["6"]["inputs"]["cfg"]) == (8, 1.0)


def test_take_name_marks_only_non_default_settings():
    assert take_name("menu", 11, 3.0, True) == "menu-s11"
    assert take_name("menu", 11, 5.0, False) == "menu-s11-shift5-noplan"
