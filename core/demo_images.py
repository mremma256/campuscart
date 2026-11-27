"""Simple generated cover images for the demo listings (no real photos are used)."""

import io
import textwrap

from PIL import Image, ImageDraw, ImageFont

from catalog.images import prepare_photo

# Background colours per category slug, from the CampusCart palette.
COLOURS = {
    "textbooks": ("#0E3B36", "#1E8C78"),
    "electronics": ("#1F2A2E", "#3D5A80"),
    "hostel-equipment": ("#7A4A00", "#F5A623"),
    "other": ("#5C1E10", "#E4572E"),
}


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow older than 10.1 has no sizes.
        return ImageFont.load_default()


def cover_image(title, category_slug, category_name, caption="CampusCart demo listing \u00b7 sample image"):
    """A 1200×900 picture with the item's title, as a JPEG ready to save on a listing."""
    top, bottom = COLOURS.get(category_slug, COLOURS["other"])
    width, height = 1200, 900
    image = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(image)
    # A simple vertical gradient.
    t, b = Image.new("RGB", (1, 1), top).getpixel((0, 0)), Image.new("RGB", (1, 1), bottom).getpixel((0, 0))
    for y in range(height):
        mix = y / height
        draw.line([(0, y), (width, y)], fill=tuple(int(t[i] + (b[i] - t[i]) * mix) for i in range(3)))
    label, label_font = category_name.upper(), _font(34)
    left, _, right, _ = draw.textbbox((0, 0), label, font=label_font)
    draw.rounded_rectangle([60, 60, 60 + (right - left) + 60, 60 + 64], radius=32, fill="#FFFFFF")
    draw.text((90, 72), label, font=label_font, fill=top)
    y = 300
    for line in textwrap.wrap(title, width=24)[:4]:
        draw.text((60, y), line, font=_font(84), fill="#FFFFFF")
        y += 104
    detail = caption.split(" \u00b7 ")[0]
    if not detail.startswith("CampusCart"):
        # Extra gallery photos say what they show, so they are easy to tell apart.
        draw.text((60, y + 30), detail, font=_font(56), fill="#F5A623")
    draw.text((60, height - 100), caption, font=_font(32), fill="#EEF4F1")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.name = "cover.png"
    buffer.content_type = "image/png"
    return prepare_photo(buffer)
