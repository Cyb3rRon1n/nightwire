from pathlib import Path

from tools.train.sync import OURS, pull_args, push_args


def test_push_sends_only_turnarounds_and_the_owner_side_lists(tmp_path):
    (tmp_path / "train").mkdir()
    (tmp_path / "train" / "suppress.json").write_text("[]")
    sheets, lists = push_args(tmp_path)
    assert "--include=*/wardrobe/*/turnaround.png" in sheets and sheets[-2] == f"{tmp_path}/"
    assert lists[4:-1] == [str(tmp_path / "train" / "suppress.json")] and lists[-1].endswith("/train/")


def test_pull_never_overwrites_what_the_review_side_owns():
    args = pull_args(Path("design-data"))
    assert all(f"--exclude={f}" in args for f in OURS) and args[-1] == "design-data/train/"
