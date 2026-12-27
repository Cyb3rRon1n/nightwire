from tools.shorts import act as A


def test_the_clip_is_cut_mirrored_and_made_one_81_frame_pass():
    cmd = A.prep_command("in.mp4", "out.mp4", 13, 5, mirror=True)
    assert cmd[cmd.index("-ss") + 1] == "13" and cmd[cmd.index("-frames:v") + 1] == "81"
    assert cmd[cmd.index("-vf") + 1].startswith("hflip,fps=16")
    assert "hflip" not in A.prep_command("in.mp4", "out.mp4", 0, 5, mirror=False)[A.prep_command("in.mp4", "out.mp4", 0, 5, mirror=False).index("-vf") + 1]


def test_graph_drives_the_still_with_the_clip_and_saves_node_25():
    g = A.act_graph("clip.mp4", "rin.png", "LOOKS", "POSE", 7)
    w = g["20"]["inputs"]
    assert w["reference_image"] == ["5", 0] and w["pose_video"] == ["4", 0] and w["length"] == 81
    assert g["5"]["inputs"]["input"] == ["1", 0] and g["1"]["inputs"]["image"] == "rin.png"
    assert g["10"]["inputs"]["text"] == "LOOKS" and g["12"]["inputs"]["text"] == "POSE"
    assert g["21"]["inputs"]["noise_seed"] == 7 and g["25"]["class_type"] == "SaveVideo"
