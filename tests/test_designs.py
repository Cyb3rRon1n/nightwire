import pytest

from narrator.designs import Design, load_design, load_designs, parse_expression, save_design, slugify, validate


def _char(**kw):
    base = dict(name="Mama Sato", kind="character", source="npc:Mama Sato", presentation="feminine",
                tags="1girl, mature female, grey hair, hair bun, warm smile, apron")
    base.update(kw)
    return Design(**base)


def _loc(**kw):
    base = dict(name="Mama Sato's izakaya", kind="location", source="place:Mama Sato's izakaya",
                tags="scenery, no humans, izakaya, paper lanterns", alt_tags="indoors, counter, bar stools",
                props=["paper lanterns", "ramen bowl"])
    base.update(kw)
    return Design(**base)


@pytest.mark.parametrize("name,slug", [("Mama Sato", "mama-sato"), ("Saeko Kirigaya", "saeko-kirigaya"),
                                       ("Tenjō Heights", "tenjo-heights"), ("Mama Sato's izakaya", "mama-satos-izakaya"),
                                       ("Hanabira-chō", "hanabira-cho"), ("Yomi  Line", "yomi-line")])
def test_slugify(name, slug):
    assert slugify(name) == slug
    assert _char(name=name).slug == slug


def test_valid_designs_pass():
    validate(_char())
    validate(_loc())
    validate(_char(status="approved", seed=42))


@pytest.mark.parametrize("bad,message", [
    (dict(kind="vehicle"), "kind"),
    (dict(status="done"), "status"),
    (dict(name=""), "name"),
    (dict(tags=""), "tags"),
    (dict(presentation="robot"), "presentation"),
    (dict(alt_tags="indoors"), "alt_tags"),
    (dict(props=["cup"]), "props"),
    (dict(status="approved", seed=0), "seed"),
])
def test_invalid_characters_raise(bad, message):
    with pytest.raises(ValueError, match=message):
        validate(_char(**bad))


def test_location_cannot_have_presentation():
    with pytest.raises(ValueError, match="presentation"):
        validate(_loc(presentation="feminine"))


def test_round_trip_and_stable_order(tmp_path):
    d = _loc(status="approved", seed=7, palette=["#111111", "#ffcc00"], notes=["2026-10-28 draft from world card"])
    path = tmp_path / f"{d.slug}.toml"
    save_design(d, path)
    text = path.read_text()
    keys = [line.split(" = ")[0] for line in text.splitlines() if " = " in line]
    assert keys == ["name", "kind", "source", "tags", "negative", "alt_tags", "props", "status", "seed", "palette", "notes"]
    assert load_design(path) == d
    save_design(load_design(path), path)
    assert path.read_text() == text


def test_character_toml_includes_presentation_and_omits_location_fields(tmp_path):
    d = _char(negative='two mechanical arms, "quoted"')
    path = tmp_path / "x.toml"
    save_design(d, path)
    text = path.read_text()
    assert 'presentation = "feminine"' in text and "alt_tags" not in text and "props" not in text
    assert load_design(path) == d


def test_load_designs_keys_by_slug(tmp_path):
    save_design(_char(), tmp_path / "mama-sato.toml")
    save_design(_loc(), tmp_path / "mama-satos-izakaya.toml")
    assert list(load_designs(tmp_path)) == ["mama-sato", "mama-satos-izakaya"]


def test_load_design_rejects_invalid_file(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text('name = "X"\nkind = "vehicle"\nsource = "npc:X"\ntags = "a"\n')
    with pytest.raises(ValueError, match="kind"):
        load_design(path)


def test_control_chars_round_trip(tmp_path):
    d = _char(notes=["line1\nline2\ttab\r\x01end"])
    save_design(d, tmp_path / "m.toml")
    assert load_design(tmp_path / "m.toml").notes == d.notes


def test_height_and_bio_round_trip_and_stay_optional(tmp_path):
    path = tmp_path / "x.toml"
    save_design(_char(height_cm=178, bio="A fixer."), path)
    assert (load_design(path).height_cm, load_design(path).bio) == (178, "A fixer.")
    save_design(_char(), path)
    assert "height_cm" not in path.read_text() and "bio" not in path.read_text()


def test_canon_round_trips_and_is_for_characters_only(tmp_path):
    path = tmp_path / "x.toml"
    save_design(_char(canon=["left-handed", "hums old station jingles"]), path)
    assert load_design(path).canon == ["left-handed", "hums old station jingles"]
    save_design(_char(), path)
    assert "canon" not in path.read_text()
    with pytest.raises(ValueError, match="characters only"):
        validate(_loc(canon=["x"]))


@pytest.mark.parametrize("bad", [99, 251])
def test_height_out_of_range_raises(bad):
    with pytest.raises(ValueError, match="height_cm"):
        validate(_char(height_cm=bad))


def test_location_cannot_have_height_or_bio():
    with pytest.raises(ValueError, match="characters only"):
        validate(_loc(height_cm=170))


def test_pilot_places_load_as_new_locations():
    from narrator.designs import DESIGNS_DIR
    designs = load_designs(DESIGNS_DIR)
    for slug in ("ogane-precinct", "old-family-house", "danchi-block", "rins-room"):
        d = designs[slug]
        assert d.kind == "location" and d.source.startswith("new:") and d.status == "approved", slug
        assert "night" in d.tags and "neon" in d.tags, slug  # cyberpunk always shows


def _bible(**kw):
    from narrator.designs import WardrobeState
    base = dict(name="Mira", kind="character", source="new:test", tags="1girl, red hair",
                identity=["scar over left brow", "silver ring"], appearance="red hair, green eyes, slender",
                wardrobe={"work": WardrobeState("grey coverall", "coverall, grey", ["wrench"]),
                          "night-out": WardrobeState('red "jacket"', "jacket, red")})
    base.update(kw)
    return Design(**base)


def test_identity_and_wardrobe_round_trip(tmp_path):
    p = tmp_path / "m.toml"
    d = _bible()
    save_design(d, p)
    assert load_design(p) == d
    save_design(load_design(p), tmp_path / "m2.toml")
    assert p.read_bytes() == (tmp_path / "m2.toml").read_bytes()


def test_state_unknown_key_rejected(tmp_path):
    p = tmp_path / "m.toml"
    p.write_text('name="M"\nkind="character"\nsource="x"\ntags="t"\nidentity=["a"]\n'
                 '[wardrobe.work]\ntext="a"\ntags="b"\nbogus="c"\n')
    with pytest.raises(ValueError, match="bogus"):
        load_design(p)


@pytest.mark.parametrize("bad", ["Work", "1work", "wo rk", "wo_rk", "wo--rk", ""])
def test_bad_state_name_rejected(bad):
    from narrator.designs import WardrobeState
    with pytest.raises(ValueError, match="state name"):
        validate(_bible(wardrobe={bad: WardrobeState("a", "b")}))


@pytest.mark.parametrize("text,tags", [("", "b"), ("a", " "), ("  ", "b")])
def test_empty_state_text_or_tags_rejected(text, tags):
    from narrator.designs import WardrobeState
    with pytest.raises(ValueError, match="text and tags"):
        validate(_bible(wardrobe={"work": WardrobeState(text, tags)}))


def test_wardrobe_requires_identity_and_characters_only():
    with pytest.raises(ValueError, match="identity"):
        validate(_bible(identity=[]))
    with pytest.raises(ValueError, match="characters only"):
        validate(_bible(kind="location"))
    with pytest.raises(ValueError, match="appearance"):
        validate(_bible(appearance=" "))


def test_real_designs_save_byte_identical(tmp_path):
    from narrator.designs import DESIGNS_DIR
    paths = sorted(DESIGNS_DIR.glob("*.toml"))
    assert len(paths) >= 21
    for src in paths:
        out = tmp_path / src.name
        save_design(load_design(src), out)
        assert out.read_bytes() == src.read_bytes(), src.name


def test_art_fields_round_trip_and_are_for_characters_only(tmp_path):
    path = tmp_path / "x.toml"
    art = dict(soul=["hides what she is"], main_reference="pier.jpg", look_logic=["hides her joints"], habits=["stands straight"],
               routine=["the pier"])
    save_design(_char(**art), path)
    d = load_design(path)
    assert (d.soul, d.main_reference, d.look_logic, d.habits, d.routine) == tuple(art.values())
    save_design(_char(), path)
    assert not any(k in path.read_text() for k in art)
    with pytest.raises(ValueError, match="characters only"):
        validate(_loc(routine=["x"]))
    with pytest.raises(ValueError, match="characters only"):
        validate(_loc(soul=["x"]))


HACHI = ["neutral/Neutral: level, half-lidded, mouth closed",
         "smile,smirk/Trying to smile: both mouth corners lift evenly, eyes unchanged",
         "angry/Processing: eyes unfocused to one side", "surprised/Listening: head tilted a few degrees",
         "sad/Almost sad: lids a little lower, mouth unchanged", "/Worried: blank face, eyes looking down"]


def test_expressions_round_trip_and_validate(tmp_path):
    d = _char(expressions=HACHI, expression_tell="a smile that stops at the mouth",
              expression_never=["laughing", "open mouth", "tears"])
    save_design(d, tmp_path / "x.toml")
    back = load_design(tmp_path / "x.toml")
    assert back.expressions == d.expressions and back.expression_tell == d.expression_tell
    assert back.expression_never == d.expression_never
    assert parse_expression(d.expressions[1]) == (["smile", "smirk"], "Trying to smile", "both mouth corners lift evenly, eyes unchanged")
    assert parse_expression(d.expressions[5]) == ([], "Worried", "blank face, eyes looking down")


def test_expressions_must_cover_each_mood_once():
    with pytest.raises(ValueError, match="angry"):
        validate(_char(expressions=["neutral/N: a", "smile,smirk/S: b", "surprised/U: c", "sad/D: e"]))
    with pytest.raises(ValueError, match="smile"):
        validate(_char(expressions=["neutral/N: a", "smile/S: b", "smile,smirk/T: b", "angry/A: c", "surprised/U: c", "sad/D: e"]))
    with pytest.raises(ValueError, match="at most 6"):
        validate(_char(expressions=[*HACHI, "/Extra: x"]))


def test_expression_entries_need_label_words_and_unique_labels():
    ok = ["neutral/N: a", "smile,smirk/S: b", "angry/A: c", "surprised/U: d", "sad/D: e"]
    with pytest.raises(ValueError, match="label"):
        validate(_char(expressions=[*ok, "/: x"]))
    with pytest.raises(ValueError, match="words"):
        validate(_char(expressions=[*ok, "/Extra:  "]))
    with pytest.raises(ValueError, match="words"):
        validate(_char(expressions=[*ok, "/Extra"]))
    with pytest.raises(ValueError, match="unique"):
        validate(_char(expressions=[*ok, "/N: x"]))
    validate(_char(expressions=[*ok, "/Extra: x"]))


def test_expressions_are_for_characters_only():
    with pytest.raises(ValueError):
        validate(_loc(expressions=HACHI))


def test_negative_for_lifts_outfit_words():
    from narrator.designs import Design, WardrobeState, negative_for
    d = Design(name="x", kind="character", source="s", tags="t", negative="bracelet, (knit jacket:1.3), sweater, hat",
               wardrobe={"off": WardrobeState(text="cardigan", tags="cardigan", lift=["sweater", "knit jacket"]),
                         "work": WardrobeState(text="jacket", tags="jacket")})
    assert [t.strip() for t in negative_for(d, "off").split(",")] == ["bracelet", "hat"]
    assert negative_for(d, "work") == d.negative
    assert negative_for(d, None) == d.negative
