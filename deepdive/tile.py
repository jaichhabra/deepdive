"""The glass icon on the desktop: the diving mask from ui/mark.js, drawn frame by frame.

Its eyes are the microphone meter. They also watch the pointer, blink, and look busy.
"""
import functools
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

TILE = 0.72  # of the picture's width; the rest is room for the shadow
INK, SIGNAL, WARN = "#0c0f10", "#0089a0", "#c23a2a"
R, N, CX, TOP, LOW, CORNER, EYE, MID, LINE = 31, 13, 37, 57, 107, 35, 25, 94, 13  # the same as in mark.js


def arc(x, y, r, start, stop):
    """Points on a circle; degrees, clockwise on screen."""
    return [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)))
            for a in (start + (stop - start) * i / 40 for i in range(41))]


def outline():
    """The mask: two lens circles and a nose circle that touch."""
    drop = math.sqrt((R + N) ** 2 - CX ** 2)
    lean = math.degrees(math.atan2(drop, CX))
    left, right = 100 - CX - R, 100 + CX + R
    return (arc(left + CORNER, TOP + CORNER, CORNER, 180, 270) + arc(right - CORNER, TOP + CORNER, CORNER, 270, 360)
            + arc(100 + CX, LOW, R, 0, 180 - lean) + arc(100, LOW + drop, N, -lean, lean - 180)
            + arc(100 - CX, LOW, R, lean, 180))


def ramp(size, stops):
    """A diagonal gradient. stops: (place, (r, g, b, a))."""
    small = Image.new("RGBA", (64, 64))
    pixels = small.load()
    for y in range(64):
        for x in range(64):
            p = (x * 0.45 + y * 0.75) / (63 * 1.2)
            for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
                if p <= p1:
                    k = max(0, (p - p0) / (p1 - p0))
                    pixels[x, y] = tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
                    break
    return small.resize((size, size), Image.BICUBIC)


@functools.lru_cache(maxsize=4)
def pane(width):
    """The glass and its shadow, without the mark."""
    k, side = 4, round(width * TILE)
    at = (width - side) // 2
    big = Image.new("L", (side * k, side * k), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, side * k - 1, side * k - 1), side * k * 0.225, fill=255)
    rim = max(1.2, side * 0.014)
    inner = Image.new("L", big.size, 0)  # just inside, so the tile keeps its outline on white
    ImageDraw.Draw(inner).rounded_rectangle([rim * k] * 2 + [side * k - 1 - rim * k] * 2, (side * 0.225 - rim) * k,
                                            outline=180, width=max(1, round(rim * k)))
    edge = inner.resize((side, side), Image.LANCZOS)
    mask = big.resize((side, side), Image.LANCZOS)
    out = Image.new("RGBA", (width, width), (0, 0, 0, 0))
    shade = Image.new("L", out.size, 0)
    shade.paste(mask, (at, at + round(side * 0.07)))
    shade = shade.filter(ImageFilter.GaussianBlur(side * 0.07)).point(lambda v: round(v * 0.42))
    out.paste((4, 18, 24, 255), (0, 0), shade)
    out.putalpha(shade)
    glass = ramp(side, [(0, (255, 255, 255, 250)), (0.55, (243, 247, 248, 246)), (1, (214, 226, 230, 242))])
    glass.putalpha(ImageChops.multiply(glass.getchannel("A"), mask))
    light = ramp(side, [(0, (255, 255, 255, 240)), (0.5, (255, 255, 255, 200)),
                        (1, (255, 255, 255, 190))])
    light.putalpha(ImageChops.multiply(light.getchannel("A"), edge))
    out.alpha_composite(glass, (at, at))
    out.alpha_composite(light, (at, at))
    return out, mask


def frame(mood, i, frames):
    """The frame that looks the same as this one: mostly it stands still, and then nothing is drawn again."""
    if mood in ("thinking", "working") or mood == "idle" and 0.47 < i / frames < 0.52:
        return i
    return 0


def render(mood="idle", t=0.0, width=100, look=(0, 0), squash=0.0, levels=None):
    """One frame as RGBA. The same arguments as mascot.render, so either can stand on the desktop."""
    back, mask = pane(width)
    out, side, k = back.copy(), mask.width, 4
    at, u, wave = (width - side) // 2, side * k / 216, t * math.tau  # u: the mark's own units
    mark = Image.new("RGBA", (side * k, side * k), (12, 15, 16, 0))
    d = ImageDraw.Draw(mark)

    def line(points, colour, more=0):
        thick = (LINE + more) * u
        xy = [((x + 8) * u, (y + 9) * u) for x, y in points]
        d.line(xy, fill=colour, width=round(thick), joint="curve")
        for x, y in xy:
            d.ellipse((x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2), fill=colour)

    shape = outline()
    line(shape + shape[:1], INK)
    half, bow, wide = (10, 10), 0, 0
    dx, dy = look[0] * 8, look[1] * 5
    if levels:
        # the eyes stay eyes: they swell and lift with the voice, the second a moment after the first
        loud = [v * v * (3 - 2 * v) for v in (levels[2], levels[1])]
        half = tuple(8.5 + v * 8.5 for v in loud)
        dx, dy = dx * 0.5, dy * 0.5 - sum(loud) * 1.6
    elif mood in ("thinking", "working"):
        dx, dy = 9 * math.sin(wave * 2), 0
    elif mood in ("happy", "love"):
        bow, wide = 13, 11
    elif mood in ("shy", "sleeping"):
        half, wide = (0, 0), 8
    elif mood == "idle" and 0.47 < t < 0.52:  # a blink
        half = (0, 0)
    colour = SIGNAL if levels else WARN if mood == "oops" else INK
    for x, h in ((100 - EYE + dx, half[0]), (100 + EYE + dx, half[1])):
        y = MID + dy
        if bow:
            curve = [(x - wide + 2 * wide * s, (1 - s) ** 2 * (y + bow / 2) + 2 * s * (1 - s) * (y - bow * 1.1)
                      + s * s * (y + bow / 2)) for s in (i / 12 for i in range(13))]
            line(curve, colour)
        else:
            line([(x - wide, y - h), (x + wide, y + h)], colour, (h - 8.5) / 8.5 * 3.5 if levels else 0)
    out.alpha_composite(mark.resize((side, side), Image.LANCZOS), (at, at))
    if levels:  # rings while the microphone is on: always one, and a second that a loud voice pushes outward
        for loud, rest, reach, faint in ((levels[2], 0.035, 0.035, 120), (levels[0], 0.035, 0.125, 0)):
            strength = round(faint + (255 - faint) * min(1, loud) * (1 if faint else 0.5))
            if strength < 8:
                continue
            ring = Image.new("L", (width * 3, width * 3), 0)
            gap = side * (rest + reach * loud)
            ImageDraw.Draw(ring).rounded_rectangle([(at - gap) * 3] * 2 + [(at + side + gap) * 3] * 2,
                                                   (side * 0.225 + gap) * 3, outline=strength, width=round(side * 0.024 * 3))
            glow = Image.new("RGBA", out.size, SIGNAL)
            glow.putalpha(ring.resize(out.size, Image.LANCZOS))
            out.alpha_composite(glow)
    if mood == "sleeping":
        out.putalpha(out.getchannel("A").point(lambda a: round(a * 0.75)))
    if squash:  # pressed in, then back
        size = round(width * (1 - squash * 0.08))
        small = out.resize((size, size), Image.BICUBIC)
        out = Image.new("RGBA", (width, width), (0, 0, 0, 0))
        off = (width - size) // 2
        out.alpha_composite(small, (max(0, off), max(0, off)), (max(0, -off), max(0, -off)))
    return out
