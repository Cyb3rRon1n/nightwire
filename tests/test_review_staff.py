from tools.review import staff


def test_last_work_takes_each_reviewers_newest_answer_and_folds_nuc():
    panels = {"a": {"model": {"at": "2026-12-20T00:00:00+00:00", "answer": {}}},
              "b": {"model": {"at": "2026-12-21T00:00:00+00:00", "answer": {}},
                    "nuc-continuity": {"at": "2026-12-19T00:00:00+00:00", "answer": {}}},
              "c": {"style": {"front": {"ok": True}}}}  # old flat shape: no time, never "last"
    work = staff.last_work(panels)
    assert work["model"] == ("b", "2026-12-21T00:00:00+00:00")
    assert work["nuc"][0] == "b" and "style" not in work


def test_score_line_marks_a_reviewer_overruled_more_often_than_not():
    line, warn = staff.score_line("style", {"style": {"answered": 6, "agreed": 1, "caught": 0}}, {})
    assert warn and "1 of 6" in line and "learning" in line
    line, warn = staff.score_line("model", {"model": {"answered": 12, "agreed": 10, "caught": 2}}, {})
    assert not warn and "caught 2 the lead artist" in line and "learning" not in line
    assert staff.score_line("colour", {}, {})[0].startswith("Not scored")


def test_page_lists_every_member_once_and_lanes_cover_the_phases():
    html = staff.page({}, {}, {})
    for mid, *_ in staff.STAFF:
        assert html.count(f'id="{mid}"') == 1
    for p in staff.PHASES:
        assert f"<b>{p}</b>" in html
    assert 'mountTopBar("staff"' in html


def test_every_member_sits_in_exactly_one_department():
    ids = [m for _, _, ms in staff.DEPARTMENTS for m in ms]
    assert sorted(ids) == sorted(m[0] for m in staff.STAFF)
    assert len({staff.initials(m[1], m[0]) for m in staff.STAFF}) == len(staff.STAFF)
