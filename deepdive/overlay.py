"""What Dip draws over the screen: rings, circles and arrows. Runs as its own process.

stdin, JSON lines: {"shape": "ring|circle|arrow", "at": [numbers], "label": "..."}  {"hide": true}
Marks add up until hidden. Clicks pass straight through them.
"""
import json
import math
import queue
import subprocess
import sys
import threading
import time

from PIL import Image, ImageDraw

from .layer import SIGNAL, WHITE, Layer, child, chip, no_dock_icon, real_pixels, streams

DRAW_SECONDS = 0.45


def curve(x1, y1, x2, y2, steps=40):
    """A gently bent line from one point to the other."""
    bend = 0.16
    cx, cy = (x1 + x2) / 2 + (y2 - y1) * bend, (y1 + y2) / 2 - (x2 - x1) * bend
    return [((1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2,
             (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2)
            for t in (i / steps for i in range(steps + 1))]


def bounds(mark):
    at = mark["at"]
    if mark["shape"] == "arrow":
        xs, ys = zip(*curve(*at))
        return min(xs) - 30, min(ys) - 30, max(xs) + 30, max(ys) + 30
    r = (at[2] if mark["shape"] == "circle" else 34) + 18
    return at[0] - r, at[1] - r, at[0] + r, at[1] + r


def render(marks, now, scale=1.0):
    """Every mark in one picture. Returns (image, x, y)."""
    chips = [chip(m["label"][:48], scale) if m.get("label") else None for m in marks]
    boxes = [bounds(m) for m in marks]
    places = []
    for mark, label, (l, t, r, b) in zip(marks, chips, boxes):
        if not label:
            places.append(None)
        elif mark["shape"] == "arrow":  # at the tail, so the head stays clear
            x1, y1, x2, y2 = mark["at"]
            places.append((x1 - (label.width if x2 >= x1 else 0), y1 - label.height / 2 + (30 if y2 < y1 else -30)))
        else:
            places.append((r - 6, (t + b) / 2 - label.height / 2))
    for label, place in zip(chips, places):
        if label:
            boxes.append((place[0], place[1], place[0] + label.width, place[1] + label.height))
    left, top = (math.floor(min(b[i] for b in boxes)) for i in (0, 1))
    width, height = (math.ceil(max(b[i] for b in boxes)) - o for i, o in ((2, left), (3, top)))
    k = 3 if width * height < 250_000 else 2 if width * height < 900_000 else 1
    big = Image.new("RGBA", (width * k, height * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)

    def line(points, colour, thick):
        xy = [((x - left) * k, (y - top) * k) for x, y in points]
        d.line(xy, fill=colour, width=round(thick * k), joint="curve")
        for x, y in (xy[0], xy[-1]):
            r = thick * k / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    for mark in marks:
        age = now - mark["born"]
        part = 1 - (1 - min(1, age / DRAW_SECONDS)) ** 3  # starts fast, settles
        at = mark["at"]
        if mark["shape"] == "arrow":
            points = curve(*at)
            points = points[:max(2, round(part * len(points)))]
            (x0, y0), (x, y) = points[-2], points[-1]
            angle = math.atan2(y - y0, x - x0)
            head = [(x + 20 * math.cos(angle + s), y + 20 * math.sin(angle + s)) for s in (2.55, -2.55)]
            for colour, thick in ((WHITE, 11), (SIGNAL, 6)):
                line(points, colour, thick)
                line([head[0], (x, y), head[1]], colour, thick)
        else:
            r = at[2] if mark["shape"] == "circle" else 30 + 3 * math.sin(age * 5)
            count = max(2, round(part * 72))
            points = [(at[0] + r * math.cos(a), at[1] + r * math.sin(a))
                      for a in (-math.pi / 2 + i / 72 * math.tau for i in range(count + 1))]
            for colour, thick in ((WHITE, 10), (SIGNAL, 5)):
                line(points, colour, thick)
            if mark["shape"] == "ring":
                echo = (age * 0.8) % 1
                e = 30 + echo * 18
                rgba = (0, 166, 184, round(120 * (1 - echo)))
                d.ellipse([((c - o) + s * e) * k for c, o, s in
                           ((at[0], left, -1), (at[1], top, -1), (at[0], left, 1), (at[1], top, 1))],
                          outline=rgba, width=2 * k)
    image = big.resize((width, height), Image.LANCZOS) if k > 1 else big
    for mark, label, place in zip(marks, chips, places):
        if label and now - mark["born"] > DRAW_SECONDS * 0.6:
            image.alpha_composite(label, (max(0, round(place[0] - left)), max(0, round(place[1] - top))))
    return image, left, top


def serve():
    import tkinter as tk  # only this helper draws with it, so the app starts without it
    streams()
    real_pixels()
    no_dock_icon()
    root = tk.Tk()
    root.title("Deepdive drawing")
    layer = Layer(root, click_through=True)
    scale = 1.0 if sys.platform == "darwin" else root.winfo_fpixels("1i") / 96
    inbox = queue.Queue()
    threading.Thread(target=lambda: [inbox.put(l) for l in sys.stdin] + [inbox.put(None)],
                     daemon=True).start()
    marks = []

    def tick():
        fresh = False
        while not inbox.empty():
            line = inbox.get()
            if line is None:
                root.destroy()
                return
            message = json.loads(line)
            if message.get("hide"):
                marks.clear()
                layer.hide()
            else:
                marks.append({**message, "born": time.monotonic()})
                fresh = True
        now = time.monotonic()
        moving = any(m["shape"] == "ring" or now - m["born"] < DRAW_SECONDS + 0.2 for m in marks)
        if marks and (fresh or moving):
            image, x, y = render(marks[-8:], now, scale)
            layer.show(Layer.prepare(image), x, y)
        root.after(33, tick)

    tick()
    root.mainloop()


class Pointer:
    """The app's handle on the drawing process. Failures only lose the drawing, never the task."""

    def __init__(self):
        self.proc, self.started, self.lock = None, False, threading.Lock()

    def start(self):
        with self.lock:
            if not self.started:
                self.started = True
                self.proc = child("overlay", stdin=subprocess.PIPE)

    def _send(self, message):
        self.start()
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(json.dumps(message) + "\n")
                self.proc.stdin.flush()
            except OSError:
                pass

    def show(self, x, y, label=""):
        self._send({"shape": "ring", "at": [x, y], "label": label})

    def draw(self, shape, numbers, label=""):
        self._send({"shape": shape, "at": numbers, "label": label})

    def hide(self):
        if self.started:
            self._send({"hide": True})

    def close(self):
        self.started = True  # too late to start it now
        if self.proc:
            self.proc.terminate()


if __name__ == "__main__":
    serve()
