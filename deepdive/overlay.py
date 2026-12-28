"""What Dip draws over the screen: rings, circles and arrows. The icon's process does it (see pet.py). Without one, for
a coding agent, this runs as its own process.

JSON lines: {"shape": "ring|circle|arrow", "at": [numbers], "label": "..."}  {"hide": true}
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

from .layer import MAC, SIGNAL, WHITE, Layer, child, chip, no_dock_icon, real_pixels, streams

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


class Marks:
    """The drawings, in a window of their own."""

    def __init__(self, window):
        window.title("Deepdive drawing")
        self.layer, self.marks, self.fresh = Layer(window, click_through=True, level=26), [], False
        self.scale = 1.0 if sys.platform == "darwin" else window.winfo_fpixels("1i") / 96

    def take(self, message):
        if message.get("hide"):
            self.marks.clear()
            self.layer.hide()
        elif "shape" in message:
            self.marks.append({**message, "born": time.monotonic()})
            self.fresh = True

    def step(self):
        """Draw what changed. Returns whether something is still moving."""
        now = time.monotonic()
        moving = any(m["shape"] == "ring" or now - m["born"] < DRAW_SECONDS + 0.2 for m in self.marks)
        if self.marks and (self.fresh or moving):
            self.fresh = False
            image, x, y = render(self.marks[-8:], now, self.scale)
            self.layer.show(Layer.prepare(image), x, y)
        return moving


class Picker:
    """The screen goes dim and the person draws a box around the part they mean."""

    def __init__(self, root, scale, done):
        """done((left, top, right, bottom)), or done(None) when it was called off."""
        self.root, self.scale, self.done = root, scale, done
        self.on = False  # from start() to stop(): nothing else of ours is on the screen
        self.layer = self.start = self.end = None

    def begin(self):
        import tkinter as tk
        self.stop()
        self.on, self.fresh, self.start, self.end = True, True, None, None
        window = tk.Toplevel(self.root, cursor="crosshair")
        window.title("Deepdive picker")
        self.layer = Layer(window, level=101)  # over the Dock and the menu bar too
        self.size = window.winfo_screenwidth(), window.winfo_screenheight()
        self.dim = Image.new("RGBA", self.size, (0, 0, 0, 110))
        hint = chip("Draw a box around the part you mean. Esc to cancel.", self.scale)
        self.ask = self.dim.copy()
        self.ask.alpha_composite(hint, ((self.size[0] - hint.width) // 2, round(self.size[1] * 0.12)))
        window.bind("<ButtonPress-1>", self.press)
        window.bind("<B1-Motion>", self.move)
        window.bind("<ButtonRelease-1>", self.release)
        for button in ("<Button-2>", "<Button-3>"):
            window.bind(button, lambda _: self.finish(None))

    def press(self, e):
        # drawn where the window has them, handed on where the screen has them
        self.start, self.end, self.fresh = (e.x, e.y, e.x_root, e.y_root), (e.x, e.y, e.x_root, e.y_root), True

    def move(self, e):
        if self.start:
            self.end, self.fresh = (e.x, e.y, e.x_root, e.y_root), True

    def box(self, at=0):
        (x1, y1), (x2, y2) = self.start[at:at + 2], self.end[at:at + 2]
        left, right = (min(max(x, 0), self.size[0]) for x in sorted((x1, x2)))
        top, bottom = (min(max(y, 0), self.size[1]) for y in sorted((y1, y2)))
        return left, top, right, bottom

    def release(self, e):
        if not self.start:
            return
        self.move(e)
        left, top, right, bottom = self.box(2)
        if min(right - left, bottom - top) < 8 * self.scale:  # a click, not a box: let them try again
            self.start, self.fresh = None, True
            return
        self.finish((left, top, right, bottom))

    def finish(self, box):
        if self.layer:
            self.layer.close()
            self.layer, self.left_at = None, time.monotonic()
            self.done(box)

    def stop(self):
        if self.layer:
            self.layer.close()
        self.layer, self.on = None, False

    def step(self):
        """Draw the box as it is now."""
        if not self.layer:  # the app takes its picture and then says stop. Should it never do that:
            self.on = time.monotonic() - self.left_at < 5
        elif self.fresh:
            self.fresh = False
            if not self.start:
                self.layer.show(Layer.prepare(self.ask), 0, 0)
                return
            flat, d = self.dim.copy(), None  # black is the same colour multiplied or not, and in either order
            d, line = ImageDraw.Draw(flat), max(2, round(2 * self.scale))
            left, top, right, bottom = self.box()
            colour = tuple(int(SIGNAL[i:i + 2], 16) for i in (1, 3, 5))
            d.rectangle((left - line - 1, top - line - 1, right + line + 1, bottom + line + 1), fill=(255, 255, 255, 255))
            d.rectangle((left - line, top - line, right + line, bottom + line), fill=(*(colour if MAC else colour[::-1]), 255))
            d.rectangle((left, top, right, bottom), fill=(0, 0, 0, 1))  # as good as clear, and still ours to be clicked
            self.layer.show(Layer.pack(flat), 0, 0)


def serve():
    import tkinter as tk  # only the helpers draw with it, so the app starts without it
    streams()
    real_pixels()
    no_dock_icon()
    root = tk.Tk()
    marks = Marks(root)
    inbox = queue.Queue()
    threading.Thread(target=lambda: [inbox.put(l) for l in sys.stdin] + [inbox.put(None)],
                     daemon=True).start()

    def tick():
        while not inbox.empty():
            line = inbox.get()
            if line is None:
                root.destroy()
                return
            marks.take(json.loads(line))
        root.after(33 if marks.step() else 60, tick)

    tick()
    root.mainloop()


class Pointer:
    """The app's handle on the drawing. Failures only lose the drawing, never the task."""

    pet = None  # the icon's process, which draws too; without it this starts one of its own

    def __init__(self):
        self.proc, self.started, self.lock = None, False, threading.Lock()
        self.up = False  # something is on the screen

    def start(self):
        with self.lock:
            if not self.started:
                self.started = True
                self.proc = child("overlay", stdin=subprocess.PIPE)

    def _send(self, message):
        self.up = "shape" in message
        if self.pet and self.pet.alive():
            self.pet.send(**message)
            return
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
        """Returns whether something was there to hide."""
        up = self.up
        if up:
            self._send({"hide": True})
        return up

    def close(self):
        self.started = True  # too late to start it now
        if self.proc:
            self.proc.terminate()


if __name__ == "__main__":
    serve()
