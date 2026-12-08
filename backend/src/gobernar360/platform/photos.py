"""Photos people send, made again before they are kept.

What arrives may be anything under the name of a photo, and what a phone takes says where and
when, and with what. So nothing of the file is kept but what is seen: it is opened as one of
the kinds accepted, turned the way it was taken, made no larger than a screen needs and
written as a new JPEG.
"""

import io
from collections.abc import AsyncIterator
from threading import BoundedSemaphore

from PIL import Image, ImageOps

from gobernar360.core.errors import photo_invalid, photo_too_large

MEDIA_TYPE = "image/jpeg"
MAX_BYTES = 12 * 1024 * 1024
# A small file can hold a huge image, which takes all the memory when it is opened. A JPEG is
# opened already reduced; the others are not, and phones do not take them.
MAX_PIXELS = {"JPEG": 80_000_000, "PNG": 25_000_000, "WEBP": 25_000_000}
# Longest side of what is kept: enough to see a pothole on a large screen.
MAX_SIDE = 1600
QUALITY = 80
# Opened at once in a process, for the same reason.
_turn = BoundedSemaphore(2)


async def read(stream: AsyncIterator[bytes]) -> bytes:
    """The body of a request, read only as far as the largest photo accepted."""
    body = bytearray()
    async for chunk in stream:
        body += chunk
        if len(body) > MAX_BYTES:
            raise photo_too_large(MAX_BYTES)
    return bytes(body)


def _seen(image: Image.Image) -> Image.Image:
    """What is seen of an open file: upright, reduced and over white where it is transparent."""
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    upright = ImageOps.exif_transpose(image).convert("RGBA")
    seen = Image.new("RGB", upright.size, "white")
    seen.paste(upright, mask=upright)
    return seen


def clean(body: bytes) -> bytes:
    """The photo as a new JPEG, without anything the file said besides the image."""
    try:
        with _turn, Image.open(io.BytesIO(body), formats=tuple(MAX_PIXELS)) as image:
            if image.width * image.height > MAX_PIXELS[image.format]:
                raise photo_invalid()
            seen = _seen(image)
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError) as error:
        # Pillow tells a broken file in all of these ways.
        raise photo_invalid() from error
    out = io.BytesIO()
    seen.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()
