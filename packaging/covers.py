"""Makes the header of the README, the picture GitHub shows when the page is shared (Settings, Social preview), and the
banner and icon for mod lists.

Run it after `screenshots.py`. The logo needs a dark background of its own: its 4 is white and its shadows are black.
"""
import pathlib

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMAGES = ROOT / "docs/images"
FONTS = pathlib.Path("C:/Windows/Fonts")
TAGLINE = "Sims 4 custom clothing,\nready to wear in GTA VI"


def background(width, height):
    left, right = (61, 21, 11), (27, 26, 28)
    line = Image.new("RGB", (width, 1))
    line.putdata([tuple(round(a + (b - a) * x / width) for a, b in zip(left, right)) for x in range(width)])
    return line.resize((width, height))


def logo(width):
    image = Image.open(ROOT / "cc4vi/resources/brand/logo.png").convert("RGBA")
    image = image.crop(image.getbbox())
    return image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)


def write(image, x, y, size):
    draw = ImageDraw.Draw(image)
    draw.text((x, y), "CC4VI Converter", font=ImageFont.truetype(FONTS / "segoeuib.ttf", size), fill="white")
    draw.multiline_text((x, y + size * 1.5), TAGLINE, font=ImageFont.truetype(FONTS / "segoeui.ttf", round(size * .58)),
                        fill="#ffd9cc", spacing=8)


def main():
    header, mark = background(1280, 380), logo(440)
    header.paste(mark, (90, (380 - mark.height) // 2), mark)
    write(header, 610, 95, 68)
    corners = Image.new("L", header.size, 0)
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, 1279, 379), 24, fill=255)
    header.putalpha(corners)
    header.save(IMAGES / "header.png", optimize=True)

    cover, mark = background(1280, 640), logo(400)
    cover.paste(mark, (70, 70), mark)
    write(cover, 70, 104 + mark.height, 46)
    shot = Image.open(IMAGES / "library.png").convert("RGB").resize((978, 550), Image.LANCZOS)
    shape = Image.new("L", shot.size, 0)
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, 977, 549), 16, fill=255)
    shadow = Image.new("L", cover.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((594, 60, 1572, 610), 16, fill=170)
    cover.paste("black", (0, 0), shadow.filter(ImageFilter.GaussianBlur(18)))
    cover.paste(shot, (590, 48), shape)
    cover.save(IMAGES / "social-preview.png", optimize=True)

    # Lists of mods cut the edges and put labels in the corners: everything goes in the middle.
    banner, mark = background(1280, 720), logo(440)
    banner.paste(mark, ((1280 - mark.width) // 2, 118), mark)
    draw = ImageDraw.Draw(banner)
    for text, y, font, size, colour in (("CC4VI Converter", 480, "segoeuib.ttf", 68, "white"),
                                        ("Sims 4 custom clothing, ready to wear in GTA VI", 568, "segoeui.ttf", 32, "#ffd9cc")):
        draw.text((640, y), text, font=ImageFont.truetype(FONTS / font, size), fill=colour, anchor="mm")
    banner.save(IMAGES / "banner.png", optimize=True)
    icon, mark = background(256, 256), logo(206)
    icon.paste(mark, (25, (256 - mark.height) // 2), mark)
    icon.save(IMAGES / "icon.png", optimize=True)


if __name__ == "__main__":
    main()
