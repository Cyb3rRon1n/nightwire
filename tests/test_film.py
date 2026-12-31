import io

from PIL import Image

from narrator import film, moments


def _png(im):
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def test_the_last_layer_puts_a_person_in_the_light_of_the_place():
    im = Image.new("RGB", (672, 384), (150, 70, 15))  # lantern light, and in it a black coat with a white collar
    im.paste((0, 0, 0), (260, 120, 420, 384))
    im.paste((240, 240, 240), (320, 120, 360, 160))
    done = Image.open(io.BytesIO(film.finish(_png(im)))).convert("RGB")
    coat, collar = (done.resize((1, 1), Image.Resampling.BOX, box=b).getpixel((0, 0)) for b in ((280, 200, 400, 260), (325, 125, 355, 155)))
    assert done.size == im.size and coat[0] > coat[2] and 4 < coat[0] < 70  # the air of the room, still dark
    assert collar[0] > collar[2] + 25 and collar[0] > 170


def test_teal_light_does_not_make_a_face_ill():
    im = Image.new("RGB", (672, 384), (10, 110, 120))
    im.paste((225, 180, 150), (300, 120, 370, 200))
    face = Image.open(io.BytesIO(film.finish(_png(im)))).convert("RGB").resize((1, 1), Image.Resampling.BOX, box=(310, 130, 360, 190)).getpixel((0, 0))
    assert face[0] > face[1] > face[2] - 12


def test_the_camera_moves_and_stays_in_the_place():
    art = moments.place("Low-city shrine")[1]
    views = {film.plate(art, n) for n in range(5)}
    assert len(views) == 5 and all(Image.open(io.BytesIO(v)).size == film.WIDE for v in views)


def test_only_the_dark_pier_is_lifted():
    from PIL import ImageStat
    mean = lambda b: ImageStat.Stat(Image.open(io.BytesIO(b)).convert("L")).mean[0]  # noqa: E731
    assert 20 < mean(film.plate(moments.place("Hachi's pier")[1], 2, True)) < 40
    assert film.DIM <= 28
