"""Dip for the desktop: the same drawing as packaging/dip.js, put together frame by frame.

The face, goggles and colours are pictures exported by packaging/sprites.py. The glass body is
shaped here, because its five lobes are the microphone meter: louder means longer.
"""
import functools
import math
import pathlib

from PIL import Image, ImageChops, ImageDraw, ImageFilter

MOODS = ("idle", "listening", "thinking", "working", "happy", "sleeping", "oops", "shy", "love", "surprised")
FOLDER = pathlib.Path(__file__).parent / "sprites"
W, H = 260, 270  # the drawing's own units; pictures are twice that
PACE = {"sleeping": 1, "working": 3, "thinking": 2, "happy": 3, "love": 3}  # waves per loop
LIGHT, LINE = "#d9cdfd", "#8f78dd"  # the same as in dip.js
REST, REACH = (136, 157, 174, 157, 136), (38, 50, 60, 50, 38)


@functools.lru_cache(maxsize=64)
def sprite(name, width):
    image = Image.open(FOLDER / f"{name}.png").convert("RGBA")
    height = round(width * H / W)
    return image if image.size == (width, height) else image.resize((width, height), Image.LANCZOS)


def bell(steps=24):
    """The dome, from the lower left over the top to the lower right."""
    points = [(30, 110), (30, 106)]
    for p0, p1, p2, p3 in (((30, 106), (30, 54), (60, 20), (100, 20)), ((100, 20), (140, 20), (170, 54), (170, 106))):
        for i in range(1, steps + 1):
            t = i / steps
            points.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
                                for a, b, c, d in zip(p0, p1, p2, p3)))
    return points + [(170, 110)]


def glass(width, ends, bob):
    """The body: one colour, a little lighter at the rim."""
    u = width / W
    size = (width, round(width * H / W))
    mask = Image.new("L", (size[0] * 2, size[1] * 2), 0)
    d, k = ImageDraw.Draw(mask), u * 2
    d.polygon([((x + 30) * k, (y + 22 + bob) * k) for x, y in bell()], fill=255)
    for i, end in enumerate(ends):
        x = 60 + i * 28
        d.rounded_rectangle((x * k, (114 + bob) * k, (x + 28) * k, (end + 22 + bob) * k), 14 * k, fill=255)
    mask = mask.resize(size, Image.BOX)
    outside = ImageChops.invert(mask)
    wide = outside.filter(ImageFilter.GaussianBlur(8.5 * u))
    thin = outside.filter(ImageFilter.GaussianBlur(2 * u))
    image = sprite("paint", width).convert("RGB")
    image.paste(LIGHT, (0, 0), wide)
    image.paste(LIGHT, (0, 0), thin)
    line = mask.filter(ImageFilter.GaussianBlur(0.9 * u)).point(lambda v: min(255, v * 2))
    out = Image.new("RGBA", size, LINE)
    out.putalpha(line)
    out.paste(image, (0, 0), mask)
    out.putalpha(ImageChops.lighter(line, mask))
    return out


def render(mood="idle", t=0.0, width=180, look=(0, 0), squash=0.0, levels=None, halo=0.55):
    """One frame as RGBA. t runs 0..1 over one loop. look is -1..1. levels: five loudness values."""
    big = round(width * 1.5)  # composed larger, so slow movement stays smooth
    u = big / W
    canvas = Image.new("RGBA", (big, round(big * H / W)), (0, 0, 0, 0))

    def put(piece, dx=0.0, dy=0.0):
        x, y = round(dx * u), round(dy * u)
        canvas.alpha_composite(piece, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))

    wave = t * math.tau * PACE.get(mood, 1)
    bob = math.sin(wave) * (2 if mood == "sleeping" else 4)
    if mood in ("happy", "love"):
        bob -= abs(math.sin(t * math.tau * 2)) * 8
    glow = min(1, halo + (levels[2] * 0.45 if levels else 0))
    if glow > 0.02:
        light = sprite("halo", big).copy()
        light.putalpha(light.getchannel("A").point(lambda a: round(a * glow)))
        put(light)
    if levels:
        ends = [130 + v * r + math.sin(t * math.tau * 3 + i * 1.7) * 2 for i, (v, r) in enumerate(zip(levels, REACH))]
    else:
        ends = [end + math.sin(wave - i * 0.9) * 4 for i, end in enumerate(REST)]
    put(glass(big, ends, bob))
    put(sprite("goggles", big), look[0] * 4, bob + look[1] * 3)
    blink = mood in ("idle", "listening") and 0.47 < t < 0.52
    put(sprite("face-sleeping" if blink else f"face-{mood}", big), look[0] * 9, bob + look[1] * 7)
    if (FOLDER / f"extra-{mood}.png").exists():
        put(sprite(f"extra-{mood}", big), 0, bob if mood == "shy" else bob * 0.3 - 3 * math.sin(wave + 1))
    size = (width, round(width * H / W))
    image = canvas.resize(size, Image.BILINEAR)
    if squash:  # wider and shorter, feet stay put
        wide, tall = round(size[0] * (1 + squash * 0.14)), round(size[1] * (1 - squash * 0.18))
        soft = image.resize((wide, tall), Image.BILINEAR)
        image = Image.new("RGBA", size, (0, 0, 0, 0))
        x, y = (size[0] - wide) // 2, size[1] - tall
        image.alpha_composite(soft, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))
    return image
