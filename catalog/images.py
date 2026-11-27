"""Prepare listing photos before they are stored: resize, fix rotation and remove metadata.

Phone photos are often 4–8 MB and carry EXIF data such as the GPS location where
they were taken. Every upload is re-encoded as a JPEG of at most 1600 pixels on its
longest side, which removes that data and keeps storage and page loads small.
"""

import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_SIDE = 1600
JPEG_QUALITY = 82


def prepare_photo(uploaded):
    """Return a cleaned JPEG ``ContentFile`` with a random name, ready to save."""
    uploaded.seek(0)
    with Image.open(uploaded) as image:
        image = ImageOps.exif_transpose(image)  # Turn it the right way up before EXIF is dropped.
        if image.mode not in ("RGB", "L"):
            background = Image.new("RGB", image.size, "white")
            rgba = image.convert("RGBA")
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        else:
            image = image.convert("RGB")
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.jpg")
