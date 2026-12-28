"""Deepdive on the desktop: the glass icon, or Dip, with a live microphone meter and an answer card.
Its own process.

stdin, JSON lines:  {"mood": "thinking"} {"listening": true} {"level": 0.4} {"bubble": "text"|null}
                    {"buddy": "glass|dip"} {"pick": true|false} and the drawings of overlay.py
stdout, JSON lines: {"event": "tap|open|quit"} {"event": "picked", "at": [l, t, r, b]|null}
                    {"rects": [[l, t, r, b], ...]}
"""
import json
import math
import pathlib
import queue
import subprocess
import sys
import threading
import time

from PIL import Image, ImageDraw, ImageFilter

from . import mascot, tile
from .history import keep
from .layer import INK, MAC, PALE, WHITE, Layer, child, font, no_dock_icon, real_pixels, streams, wrap
from .overlay import Marks, Picker

FRAMES = 40
# who stands on the desktop: how to draw it, its width, the stage around it, where a card goes above and below
BUDDIES = {"glass": (tile.render, 100, 124, 124, 20, 74), "dip": (mascot.render, 178, 190, 200, 34, 192)}
SPOT = pathlib.Path.home() / ".deepdive" / "pet.json"


def stage(picture, size, u, chip=None, t=0.0):
    """The buddy with a small chip below: "Listening", or dots while Dip thinks."""
    out = Image.new("RGBA", size, (0, 0, 0, 1))  # invisible, but a click anywhere on it lands
    out.alpha_composite(picture, ((size[0] - picture.width) // 2, 0))
    if not chip:
        return out
    face = font(12 * u)
    wide = round(face.getlength(chip) + 34 * u) if chip != "dots" else round(58 * u)
    tall, k = round(24 * u), 3
    pill = Image.new("RGBA", (wide * k, tall * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, wide * k - 1, tall * k - 1), 7 * u * k, fill=INK)
    if chip == "dots":
        for i in range(3):
            x, y = wide * k / 2 + (i - 1) * 13 * u * k, (tall / 2 - 3.5 * u * max(0, math.sin(t * math.tau * 2 - i * 0.8))) * k
            r = 3.6 * u * k
            d.ellipse((x - r, y - r, x + r, y + r), fill=PALE)
    else:
        x, y, r = 13 * u * k, tall * k / 2, 3.4 * u * k
        d.ellipse((x - r, y - r, x + r, y + r), fill=PALE)
    pill = pill.resize((wide, tall), Image.LANCZOS)
    if chip != "dots":
        ImageDraw.Draw(pill).text((23 * u, tall / 2), chip, fill=WHITE, font=face, anchor="lm")
    out.alpha_composite(pill, ((out.width - wide) // 2, out.height - tall))
    return out


def speech(text, u):
    """The answer, on a plain card."""
    face, small = font(15 * u, bold=False), font(12 * u, bold=False)
    lines, more = wrap(text, face, 320 * u, 12)
    widest = max([face.getlength(l) for l in lines] + [small.getlength("Click to read all of it") if more else 0])
    pad, gap, shade = 16 * u, 22 * u, 18 * u
    width = round(widest + pad * 2 + shade * 2)
    height = round(len(lines) * gap + (20 * u if more else 0) + pad * 1.75 + shade * 2)
    top, bottom = shade, height - shade
    k = 2
    shape = Image.new("L", (width * k, height * k), 0)
    d = ImageDraw.Draw(shape)
    d.rounded_rectangle((shade * k, top * k, (width - shade) * k, bottom * k), 14 * u * k, fill=255)
    shape = shape.resize((width, height), Image.LANCZOS)
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow = shape.filter(ImageFilter.GaussianBlur(7 * u)).point(lambda a: round(a * 0.3))
    image.paste(Image.new("RGBA", image.size, INK), (0, round(4 * u)), shadow)
    card = Image.new("RGBA", image.size, WHITE)
    card.putalpha(shape)
    image.alpha_composite(card)
    d = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        d.text((shade + pad, top + pad * 0.8 + i * gap), line, fill=INK, font=face)
    if more:
        d.text((shade + pad, top + pad * 0.8 + len(lines) * gap + 2 * u), "Click to read all of it",
               fill="#596466", font=small)
    return image


def give_way():
    """macOS (14 and later) brings an app to the front only when the app in front gives way to it. A click
    on the icon puts this process in front, so without this the window opens behind, or can't be typed into."""
    try:
        import os
        from AppKit import NSApplication, NSRunningApplication
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(os.getppid())
        me = NSApplication.sharedApplication()
        if app and hasattr(me, "yieldActivationToApplication_"):
            me.yieldActivationToApplication_(app)
    except Exception:  # older macOS: the app can still come forward by itself
        pass


def serve():
    import tkinter as tk  # only this helper draws with it, so the app starts without it
    streams()
    real_pixels()
    no_dock_icon()
    root = tk.Tk()
    root.title("Deepdive pet")
    layer = Layer(root)
    bubble_window = tk.Toplevel(root)
    bubble_window.title("Deepdive bubble")
    bubble_layer = Layer(bubble_window)
    marks = Marks(tk.Toplevel(root))
    u = (1.0 if MAC else root.winfo_fpixels("1i") / 96)
    who = {}

    def become(name):
        draw, *measures = BUDDIES[name]
        who.update(zip(("size", "wide", "tall", "above", "below"), (round(m * u) for m in measures)), name=name, draw=draw)

    become("glass")
    screen = root.winfo_screenwidth(), root.winfo_screenheight()
    try:
        x, y = (int(v) for v in json.loads(SPOT.read_text()))
    except (OSError, ValueError, TypeError):
        x, y = screen[0] - who["wide"] - 30, screen[1] - who["tall"] - 70
    spot = [x, y]

    def inside():
        spot[:] = min(max(spot[0], 0), screen[0] - who["wide"]), min(max(spot[1], 0), screen[1] - who["tall"])

    inside()
    cache = {}

    def say(message):
        if "event" in message:  # let the app come to the front: the click was ours
            if MAC:
                give_way()
            else:
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
        try:
            print(json.dumps(message), flush=True)
        except OSError:
            root.destroy()

    picker = Picker(root, u, lambda at: say({"event": "picked", "at": at}))
    inbox = queue.Queue()
    threading.Thread(target=lambda: [inbox.put(l) for l in sys.stdin] + [inbox.put(None)],
                     daemon=True).start()
    state = {"mood": "idle", "since": time.monotonic(), "i": 0, "rects": None, "squash": [],
             "listening": False, "level": 0.0, "look": (0, 0), "click": None}
    levels = [0.0] * 5
    bubble = {"text": None, "born": 0.0, "until": 0.0, "gone": None, "drawn": None, "below": False, "over": False}
    drag, strokes = {}, []

    def set_mood(mood):
        if mood in mascot.MOODS:
            state["mood"], state["since"] = mood, time.monotonic()

    def speak(text):
        now = time.monotonic()
        if not text:
            if bubble["text"] and not bubble["gone"]:
                bubble["gone"] = now
            return
        if not bubble["text"] or bubble["gone"]:
            bubble["born"] = now
        bubble.update(text=text, gone=None, drawn=None, until=now + 6 + len(text) * 0.07)

    def place():
        """Where the card goes: above, or below when there is no room."""
        middle = spot[0] + who["wide"] // 2
        image = speech(bubble["text"], u)
        left = min(max(middle - image.width // 2, 4), screen[0] - image.width - 4)
        top = spot[1] - image.height + who["above"]
        below = top < 0
        if below:
            top = spot[1] + who["below"]
        bubble.update(drawn=Layer.prepare(image), at=(left, round(top)), size=image.size, below=below)

    def press(e):
        drag.update(x=e.x_root - spot[0], y=e.y_root - spot[1], start=(e.x_root, e.y_root), moved=False)
        state["squash"] = [0.35, 0.35]

    def move(e):
        if abs(e.x_root - drag["start"][0]) + abs(e.y_root - drag["start"][1]) > 6 and not drag["moved"]:
            drag["moved"] = True
            set_mood("surprised")
        if drag["moved"]:
            state["home"] = None
            spot[:] = e.x_root - drag["x"], e.y_root - drag["y"]
            bubble["drawn"] = None

    def release(_):
        if drag.pop("menu", False):  # the end of a Control-click that opened the menu
            return
        if drag.get("moved"):
            drag["moved"] = False
            set_mood("happy")
            state["squash"] = [1.0, 0.8, 0.3, -0.35, -0.45, -0.1, 0.25, 0.15, -0.08]  # plop
            try:
                SPOT.parent.mkdir(exist_ok=True)
                keep(SPOT, json.dumps(spot))
            except OSError:
                pass
            return
        state["squash"] = [0.2, -0.25, -0.1, 0.1]
        say({"event": "tap"})  # at once: open or hide the window

    def stroke(e):
        """Rubbing the cursor back and forth is a head pat."""
        last_x, last_dir = drag.get("px"), drag.get("pdir", 0)
        drag["px"] = e.x
        if last_x is None or abs(e.x - last_x) < 2 or state["listening"]:
            return
        direction = 1 if e.x > last_x else -1
        if direction != last_dir:
            now = time.monotonic()
            strokes[:] = [s for s in strokes if now - s < 1.2] + [now]
            if len(strokes) >= 4:
                strokes.clear()
                set_mood("love")
        drag["pdir"] = direction

    def enter(_):
        drag["px"] = None
        if state["mood"] == "sleeping":
            set_mood("surprised")
            state["squash"] = [-0.5, -0.2, 0.3, 0.1, -0.15]

    root.bind("<Motion>", stroke)
    root.bind("<Enter>", enter)
    root.bind("<ButtonPress-1>", press)
    root.bind("<B1-Motion>", move)
    root.bind("<ButtonRelease-1>", release)
    menu = tk.Menu(root, tearoff=False)
    for label, event in (("Open Deepdive", "open"), ("Talk", "talk"), ("Ask about a part of the screen", "pick"),
                         ("Hide the window", "hide"),
                         ("Stop what it's doing", "stop"), (None, None), ("Quit Deepdive", "quit")):
        if label:
            menu.add_command(label=label, command=lambda e=event: say({"event": e}))
        else:
            menu.add_separator()

    def open_menu(e):
        drag["menu"] = e.num == 1  # only a Control-click is followed by a left-button release
        menu.tk_popup(e.x_root, e.y_root)
        return "break"

    # a right click is Button-2 in Tk 8.6 on macOS and Button-3 everywhere else; Control-click is a Mac's right click
    for button in ("<Button-2>", "<Button-3>", "<Control-Button-1>") if MAC else ("<Button-3>",):
        root.bind(button, open_menu)
    bubble_window.bind("<Enter>", lambda _: bubble.update(over=True))
    bubble_window.bind("<Leave>", lambda _: bubble.update(over=False, until=time.monotonic() + 3))
    bubble_window.bind("<ButtonRelease-1>", lambda _: (speak(None), say({"event": "open"})))

    def draw_bubble(now):
        if not bubble["text"]:
            return
        if not bubble["gone"] and not bubble["over"] and now > bubble["until"]:
            bubble["gone"] = now
        if bubble["gone"]:
            part = 1 - (now - bubble["gone"]) / 0.18
            if part <= 0:
                bubble.update(text=None, gone=None, drawn=None, over=False)
                bubble_layer.hide()
                return
        else:
            part = 1 - (1 - min(1, (now - bubble["born"]) / 0.28)) ** 3
        if bubble["drawn"] is None:
            place()
        slide = round((1 - part) * 12 * u) * (-1 if bubble["below"] else 1)
        bx, by = bubble["at"]
        bubble_layer.show(bubble["drawn"], bx, by + slide, part)

    def tick():
        while not inbox.empty():
            line = inbox.get()
            if line is None:
                root.destroy()
                return
            message = json.loads(line)
            marks.take(message)
            if "mood" in message:
                set_mood(message["mood"])
            if "listening" in message:
                state["listening"], state["level"] = message["listening"], 0.0
                levels[:] = [0.0] * 5
            if "level" in message:
                state["level"] = max(0.0, min(1.0, message["level"]))
            if message.get("buddy") in BUDDIES and message["buddy"] != who["name"]:
                become(message["buddy"])
                inside()
                cache.clear()
                bubble["drawn"] = None
            if "clear" in message:  # something under Dip is about to be pressed: hop aside for a moment
                points = message["clear"]
                if any(l <= x <= r and t <= y <= b for l, t, r, b in state["rects"] or [] for x, y in points):
                    bubble.update(text=None, gone=None, drawn=None, over=False)
                    bubble_layer.hide()
                    state["home"] = state.get("home") or spot[:]
                    x = min(p[0] for p in points) - who["wide"] - 48
                    spot[0] = x if x > 0 else max(p[0] for p in points) + 48
                    state["back"] = time.monotonic() + 4
            if "bubble" in message:
                speak(message["bubble"])
            if "pick" in message:
                picker.begin() if message["pick"] else picker.stop()
        if picker.on:  # the icon could be in the part they mean
            if state["rects"]:
                bubble.update(text=None, gone=None, drawn=None, over=False)
                bubble_layer.hide()
                layer.hide()
                state["rects"] = []
                say({"rects": []})
            picker.step()
            root.after(16, tick)
            return
        now = time.monotonic()
        if state.get("home") and now > state["back"]:
            spot[:], state["home"] = state["home"], None
        age, mood = now - state["since"], state["mood"]
        if (mood in ("happy", "oops", "love", "shy") and age > 3) or (
                mood == "surprised" and age > 1 and not drag.get("moved")):
            set_mood("idle")
        elif mood == "idle" and age > 180:
            set_mood("sleeping")
        mood = "listening" if state["listening"] else state["mood"]
        state["i"] = (state["i"] + 1) % FRAMES
        look = (0, 0)
        if mood in ("idle", "listening"):  # eyes drift toward the cursor
            px, py = root.winfo_pointerxy()
            dx, dy = px - spot[0] - who["wide"] / 2, py - spot[1] - who["tall"] / 2
            far = max(1.0, math.hypot(dx, dy))
            pull = min(1, far / (who["size"] * 1.2))
            old = state["look"]
            look = tuple(round((o * 0.6 + g / far * pull * 0.4) * 3) / 3 for o, g in zip(old, (dx, dy)))
        state["look"] = look
        squash = state["squash"].pop(0) if state["squash"] else 0.0
        i = tile.frame(mood, state["i"], FRAMES) if who["name"] == "glass" else state["i"]
        key = mood, i, look, squash
        if state["listening"]:
            # the newest sound is in the middle lobe and travels outward
            heard = max(0.0, min(1.0, (state["level"] - 0.12) / 0.72))  # a quiet room is not a voice
            since, state["heard"] = min(0.1, now - state.get("heard", now)), now
            for i, goal, tau in ((2, heard, 0.045 if heard > levels[2] else 0.17), (1, levels[2], 0.05), (0, levels[1], 0.15)):
                levels[i] += (goal - levels[i]) * (1 - math.exp(-since / tau))
            levels[3], levels[4] = levels[1], levels[0]
            picture = who["draw"](mood, state["i"] / FRAMES, who["size"], look, squash, levels)
            ready = Layer.prepare(stage(picture, (who["wide"], who["tall"]), u, "Listening", state["i"] / FRAMES))
        else:
            if key not in cache:
                if len(cache) > 150:
                    cache.clear()
                dots = "dots" if who["name"] == "dip" and mood in ("thinking", "working") else None
                picture = who["draw"](mood, i / FRAMES, who["size"], look, squash)
                cache[key] = Layer.prepare(stage(picture, (who["wide"], who["tall"]), u, dots, i / FRAMES))
            ready = cache[key]
        moved = layer.show(ready, *spot)
        draw_bubble(now)
        rects = [[spot[0], spot[1], spot[0] + who["wide"], spot[1] + who["tall"]]]
        if bubble["text"] and bubble.get("at") and bubble["drawn"]:
            (bx, by), (bw, bh) = bubble["at"], bubble["size"]
            rects.append([bx, by, bx + bw, by + bh])
        if rects != state["rects"]:
            state["rects"] = rects
            say({"rects": rects})
        drawing = marks.step()
        spent = round((time.monotonic() - now) * 1000)
        root.after(max(8, 33 - spent) if drawing or state["listening"] else 110 if mood == "sleeping" else 45 if moved else 70, tick)

    tick()
    root.mainloop()


class Pet:
    """The app's handle on the pet process. If it fails, the app simply has no pet."""

    def __init__(self, on_event, on_rects):
        self.lock = threading.Lock()
        self.proc = child("pet", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if not self.proc:
            return

        def read():
            for line in self.proc.stdout:
                try:
                    message = json.loads(line)
                    if "rects" in message:
                        on_rects([tuple(r) for r in message["rects"]])
                    else:
                        on_event(*(message[k] for k in ("event", "at") if k in message))
                except (ValueError, KeyError, TypeError):
                    pass
            on_rects([])

        threading.Thread(target=read, daemon=True).start()

    def alive(self):
        return bool(self.proc) and self.proc.poll() is None

    def send(self, **message):
        if self.alive():
            try:
                with self.lock:  # several threads report at once
                    self.proc.stdin.write(json.dumps(message) + "\n")
                    self.proc.stdin.flush()
            except OSError:
                pass

    def mood(self, name):
        self.send(mood=name)

    def bubble(self, text):
        self.send(bubble=text)

    def close(self):
        if self.alive():
            self.proc.terminate()


if __name__ == "__main__":
    serve()
