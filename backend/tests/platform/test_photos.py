"""Photos are made again: nothing stays of what arrived but the image."""

import io

import pytest
from PIL import Image, ImageDraw

from gobernar360.core.errors import ApiError
from gobernar360.platform import photos

RED, WHITE = (200, 30, 30), (255, 255, 255)
ORIENTATION, GPS, MODEL = 0x0112, 0x8825, 0x0110


def photo(size=(400, 200), kind="JPEG", mode="RGB", **save) -> bytes:
    """White, with its left half red."""
    image = Image.new(mode, size, "white")
    ImageDraw.Draw(image).rectangle((0, 0, size[0] // 2 - 1, size[1]), fill="red")
    out = io.BytesIO()
    image.save(out, kind, **save)
    return out.getvalue()


def opened(body: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(body))
    image.load()
    return image


def near(color, other) -> bool:
    return all(abs(a - b) < 70 for a, b in zip(color, other, strict=True))


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_every_kind_accepted_becomes_a_jpeg_of_the_same_size(kind):
    made = opened(photos.clean(photo(kind=kind)))
    assert (made.format, made.mode, made.size) == ("JPEG", "RGB", (400, 200))
    assert near(made.getpixel((50, 100)), RED) and near(made.getpixel((350, 100)), WHITE)


def test_where_when_and_with_what_it_was_taken_are_gone():
    exif = Image.Exif()
    exif[MODEL] = "Teléfono de Lucía"
    exif.get_ifd(GPS)[1] = "S"
    exif.get_ifd(GPS)[2] = (32.0, 22.0, 10.0)
    taken = photo(exif=exif, comment=b"casa de Lucia")
    assert dict(opened(taken).getexif().get_ifd(GPS))

    made = photos.clean(taken)

    assert not opened(made).getexif() and "comment" not in opened(made).info
    assert b"Luc" not in made and b"Exif" not in made


def test_it_is_turned_the_way_it_was_taken():
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # The camera was on its side: turn it a quarter, clockwise.
    made = opened(photos.clean(photo(exif=exif)))
    assert made.size == (200, 400)
    assert near(made.getpixel((100, 50)), RED) and near(made.getpixel((100, 350)), WHITE)


def test_it_is_reduced_to_what_a_screen_needs():
    assert opened(photos.clean(photo((4000, 2000)))).size == (1600, 800)
    assert opened(photos.clean(photo((1000, 2400), "PNG"))).size == (667, 1600)


def test_what_is_transparent_is_white():
    image = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    out = io.BytesIO()
    image.save(out, "PNG")
    assert opened(photos.clean(out.getvalue())).getpixel((5, 5)) == WHITE


def gif() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (10, 10)).save(out, "GIF")
    return out.getvalue()


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not a photo",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        photo()[:300],
        photo(kind="PNG")[:200],
        gif(),
    ],
    ids=["empty", "text", "svg", "cut jpeg", "cut png", "another kind"],
)
def test_what_is_not_a_photo_is_refused(body):
    with pytest.raises(ApiError) as refused:
        photos.clean(body)
    assert (refused.value.status_code, refused.value.code) == (422, "photo_invalid")


def test_a_small_file_with_a_huge_image_is_not_opened(monkeypatch):
    monkeypatch.setitem(photos.MAX_PIXELS, "PNG", 400 * 200 - 1)
    with pytest.raises(ApiError) as refused:
        photos.clean(photo(kind="PNG"))
    assert refused.value.code == "photo_invalid"
    monkeypatch.setitem(photos.MAX_PIXELS, "PNG", 400 * 200)
    assert photos.clean(photo(kind="PNG"))
