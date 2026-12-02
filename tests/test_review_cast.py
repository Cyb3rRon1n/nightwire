from narrator.designs import WardrobeState
from tests.test_review_producers import char, ctx, png
from tools.review.cast import build_cast


def test_cast_page_has_index_sections_states_signature_first_and_proposals(tmp_path):
    rin = char("rin")
    rin.name, rin.bio, rin.canon, rin.identity = "Rin <K>", "A courier.", ["owes Goro"], ["scar over left eye"]
    rin.wardrobe = {"work": WardrobeState("jacket", "jacket"), "signature": WardrobeState("the old coat", "coat")}
    nova = char("nova", "draft")
    nova.bio = "A proposal."
    bar = char("bar")
    bar.kind = "location"
    c = ctx(tmp_path, {"rin": rin, "nova": nova, "bar": bar})
    for s in ("signature", "work"):
        png(c["design_dir"] / "rin" / "wardrobe" / s / "portrait.png")
    png(c["design_dir"] / "rin" / "wardrobe" / "work" / "headangles.png")
    c["kept"] = {"rin": [png(tmp_path / "rin-alley-full.jpg")]}
    html = build_cast(c).read_text()
    assert 'href="#rin"' in html and 'id="rin"' in html and "Rin &lt;K&gt;" in html  # escaped
    assert '<details class="who" id="rin"><summary><h2>Rin &lt;K&gt;</h2><span class="sum">2 outfits · 1 kept still</span>' in html  # folded
    assert html.index("<h3>Signature</h3>") < html.index("<h3>Work</h3>") and "the old coat" in html
    assert "/review/media/cast/rin/work/headangles.jpg" in html and "Head angles" in html
    assert "/review/media/cast/rin/kept/rin-alley-full.jpg" in html and "rin-alley<" in html
    assert "owes Goro" in html and "scar over left eye" in html and "A courier." in html
    assert html.index('id="proposals"') < html.index("A proposal.") and 'href="#nova"' not in html
    assert 'id="bar"' not in html  # places are not cast
    assert (c["site"] / "media" / "cast" / "rin" / "signature" / "portrait-t.jpg").exists()
