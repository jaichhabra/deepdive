"""Screen, mouse and keyboard for Windows and macOS. Primary display only."""
import ctypes
import io
import os
import re
import sys
import threading
import time
import webbrowser

from PIL import Image, ImageChops, ImageDraw, ImageGrab

from . import access, privacy
from .core import TROUBLED, Missed, NoApp

MAX_WIDTH = 1280
MAC = sys.platform == "darwin"
JPEG_QUALITY = 85  # a third of the bytes of a PNG, and the text stays sharp
UNSEEN = ("macOS isn't letting Deepdive see your screen. Allow Screen Recording in Deepdive's window, then reopen "
          "Deepdive. If its switch is already on, that was for an earlier version.")


class Unseen(RuntimeError):
    """macOS did not allow a picture of the screen."""

    def __init__(self):
        super().__init__(UNSEEN)


def changed(before, after):
    """How much of two small grey pictures differs, 0 to 1."""
    counts = ImageChops.difference(before, after).histogram()
    return sum(counts[12:]) / max(1, sum(counts))


def to_screen(x, y, image_size, screen_size):
    """Screenshot pixels -> screen input coordinates, clamped to the screen."""
    sx = round(x * screen_size[0] / image_size[0])
    sy = round(y * screen_size[1] / image_size[1])
    return (min(max(sx, 0), screen_size[0] - 1), min(max(sy, 0), screen_size[1] - 1))


def aside(rect, points, screen, margin=44, spill=False):
    """Where a window can go so that it covers none of these points -> (left, top), or None to stay put.
    spill: without room for that, it may hang over the left edge, where its own buttons stay in reach."""
    l, t, r, b = rect
    wide, tall, gap = r - l, b - t, 24

    def covers(x, y):
        return any(x - margin <= px <= x + wide + margin and y - margin <= py <= y + tall + margin for px, py in points)

    if not covers(l, t):
        return None
    right, low = max(0, screen[0] - wide - gap), max(0, screen[1] - tall - gap * 3)  # above the taskbar
    sides, middle = ((right, low), (right, gap), (gap, low), (gap, gap)), (((screen[0] - wide) // 2, low),)
    for places in (sides, middle):  # in the middle it hides what the person is looking at
        if free := [p for p in places if not covers(*p)]:
            return min(free, key=lambda p: abs(p[0] - l) + abs(p[1] - t))
    x = int(min(px for px, _ in points)) - 8 - wide
    return (x, t) if spill and l > x else None


BROWSERS = {"chrome": ("chrome.exe", "Google Chrome"), "edge": ("msedge.exe", "Microsoft Edge"),
            "firefox": ("firefox.exe", "Firefox"), "brave": ("brave.exe", "Brave Browser"),
            "opera": ("opera.exe", "Opera"), "safari": (None, "Safari"), "arc": (None, "Arc")}


def at_side(rect, area, gap=24):
    """Where a window goes to leave the middle of the screen free -> (left, top), or None when it is at a side already.
    To the nearer side, and from the very middle to the right: people read from the left."""
    (l, t, r, b), (left, top, right, bottom) = rect, area
    wide, tall = r - l, b - t
    if not (left <= (l + r) / 2 < right and top <= (t + b) / 2 < bottom) or right - left < wide * 2:  # another screen, or no room
        return None
    free = l - left, right - r  # what is left of it, and right of it
    if min(free) < (right - left - wide) / 6:
        return None
    return (left + gap if free[0] < free[1] * 0.9 else right - wide - gap), min(max(t, top), max(top, bottom - tall))


# What a calculator calls its keys
KEYPAD = {**{str(i): (name,) for i, name in enumerate("zero one two three four five six seven eight nine".split())},
          ".": ("decimal separator", "point", "decimal", "decimal point"), "+": ("plus", "add"), "-": ("minus", "subtract"),
          "*": ("multiply by", "multiply", "\u00d7"), "/": ("divide by", "divide", "\u00f7"), "%": ("percent",),
          "=": ("equals", "equal"), "(": ("left parenthesis", "open parenthesis"), ")": ("right parenthesis", "close parenthesis")}


def keypad(text, elements):
    """The buttons that enter this sum, or [] when it is no sum or there is no calculator."""
    text = re.sub(r"[\s,]", "", text.replace("\n", "=")).translate(str.maketrans("\u00d7x\u00f7\u2212", "**/-"))
    if not re.fullmatch(r"[-(\d.][-+*/%().\d]*[\d%)]=?", text) or not re.search(r"\d.*[-+*/%]", text):
        return []
    named = {el.name.lower(): el for el in elements if el.role == "button"}
    keys = [next((named[n] for n in (*KEYPAD[c], c) if n in named), None) for c in text]
    clear = next((named[n] for n in ("clear", "all clear", "ac", "c") if n in named), None)  # what was left in it goes first
    return [*([clear] if clear else []), *keys] if all(keys) else []


class Base:
    browser = ""  # the one the user named last; empty is the system's own

    def open_url(self, url, browser=""):
        """In the named browser when it is installed, otherwise the default one."""
        name = next((k for k in BROWSERS if k in (browser or "").lower()), "")
        exe, app = BROWSERS.get(name, (None, None))
        try:
            if MAC and app:
                if self.opened(app, "-a", app, url):
                    return
            elif exe and not MAC:
                os.startfile(exe, "open", '"%s"' % url.replace('"', "%22"))
                return
        except OSError:
            pass  # not installed: the default browser still gets it
        webbrowser.open(url)

    make_way = None  # moves our own windows off these points; set by the app
    own_rect = None  # (left, top, right, bottom) of our window, in screen coordinates
    pet_rects = ()  # the same for Dip and the speech bubble
    blocked = ()  # the user's block list, as privacy.terms()
    hidden = ()  # which entries were on screen at the last capture
    only = ""  # when set, the one app Deepdive may see and touch
    shared = ""  # the same, when the user chose it (background work also sets only, to the app it is in)
    background = False  # act through the accessibility service, without mouse or keyboard
    target = None  # the window the work happens in
    access = None

    def aim(self, only, background, target):
        """Choose what this request may see and where it works. Call once per request."""
        self.background, self.shared = background, only
        if background and not only:
            self.only = self.describe(target)[1] if target else ""
            here = self.scoped() if self.only else []
            # On the desktop, or with that app closed, minimised or blocked, there is nothing to work in yet. Opening an
            # app or a website needs none, and what it opens is where the work goes on.
            self.only, self.target = (self.only, self.main(target, here)) if here else ("", None)
            return
        self.only, self.target = only, target
        if only:
            windows = self.scoped()
            if not windows:
                raise RuntimeError(f"{only} has no open window, or it is on your block list.")
            self.target = windows[0][3]

    def main(self, window, here):
        """The window to work in, out of here: this one, or the one it belongs to. A browser's "Restore pages?" lies on
        top of its window and is one of its own. Taken for the browser, it left nothing but "Close" to press."""
        ids = [w[3] for w in here]
        return next(w for w in (self.whole(window), window, self.whole(ids[0]), ids[0]) if w in ids)

    def whole(self, window):
        """The window that a popup belongs to; any other window is its own."""
        return window

    def before(self):
        front = self.front()
        return front, self.describe(front)[0] if front else ""

    def follow(self, before):
        """Working in the background: go on in what was just opened."""
        for n in range(50):
            # Another window comes to the front, or the one there shows something else. When Deepdive's own window makes
            # way, the empty desktop is in front for a moment: that is not it yet.
            front, title = now = self.before()
            app = self.describe(front)[1] if front else ""
            if app and not title.startswith("Deepdive") and not self.is_shell(front) and any(w[1] == app for w in self.windows()):
                if now != before or n >= 25:  # or it was open already
                    if not self.private(title, app):
                        self.aim("", True, front)
                    return
            time.sleep(0.2)

    def is_shell(self, window):
        """The desktop and what belongs to it. Windows calls them windows too."""
        return False

    def private(self, title, app):
        """The block list entry that covers a window, or None."""
        return privacy.match(title, self.blocked) or privacy.match(app, self.blocked)

    def in_scope(self, app):
        return not self.only or app.lower() == self.only.lower()

    def scoped(self):
        """Windows of the shared app, front to back, without anything on the block list."""
        return [w for w in self.windows() if self.in_scope(w[1]) and not self.private(w[0], w[1])]

    def blocked_windows(self):
        """[(entry, rect)] for every visible window the block list covers."""
        if not self.blocked:
            return []
        return [(entry, w[2]) for w in self.windows() if (entry := self.private(w[0], w[1]))]

    def open_apps(self):
        """Names of apps with a titled window, for the share-one-app setting."""
        return sorted({w[1] for w in self.windows() if w[0] and w[1]} - {"Deepdive"}, key=str.lower)

    def picture(self):
        """The whole screen as it is now."""
        return ImageGrab.grab()

    def peek(self):
        """The screen, only to be compared with how it looked a moment ago."""
        return self.picture()

    def capture(self, part=None):
        """A JPEG of what the model may see, its width and its height. part: only this box of the screen, as sharp as
        it is there. The whole screen has to shrink to fit, and small text suffers."""
        screen = self.screen_size()
        if self.only and self.background and not self.shared and not self.scoped():
            # It was closed or minimised since: then this is as on an empty desktop. Or it goes by another name now, as
            # Windows' store apps do once they are up: then the work goes on in the same window.
            self.aim("", True, self.target)
        elif self.only and self.background and (here := self.scoped()) and self.target not in [w[3] for w in here]:
            self.target = self.main(self.target, here)  # only that window was
        if self.only:
            # Each window is asked for its own picture, so nothing else can be in the shot,
            # not even something lying on top of it.
            windows = self.scoped()
            if not windows:
                raise RuntimeError(f"{self.only} has no open window, so there is nothing to look at.")
            first = self.window_image(windows[0])
            scale = first.width / max(1, windows[0][2][2] - windows[0][2][0])
            image = Image.new("RGB", (round(screen[0] * scale), round(screen[1] * scale)), "black")
            for i, window in reversed(list(enumerate(windows[:8]))):
                picture = first if i == 0 else self.window_image(window)
                image.paste(picture, (round(window[2][0] * scale), round(window[2][1] * scale)))
            private = []
        else:
            before = self.blocked_windows()
            image = self.picture().convert("RGB")
            private = before + self.blocked_windows()  # a window that moved during the grab
        left, top, right, bottom = part or (0, 0, *screen)
        if part:
            k = image.width / screen[0]
            image = image.crop([round(n * k) for n in part])
            private = [(entry, r) for entry, r in private if r[0] < right and r[2] > left and r[1] < bottom and r[3] > top]
        self.hidden = sorted({entry for entry, _ in private})
        wide = min(image.width, MAX_WIDTH)
        if part and wide < 640:  # models read a tiny picture badly
            wide = min(640, wide * 3)
        if wide != image.width:
            image = image.resize((wide, max(1, round(image.height * wide / image.width))))
        sx, sy = image.width / (right - left), image.height / (bottom - top)
        # The model never sees our own windows or anything on the block list.
        for l, t, r, b in ([] if self.only else self.our_rects()) + [rect for _, rect in private]:
            ImageDraw.Draw(image).rectangle(((l - left) * sx, (t - top) * sy, (r - left) * sx, (b - top) * sy), fill="black")
        out = io.BytesIO()
        image.save(out, "JPEG", quality=92 if part else JPEG_QUALITY)
        return out.getvalue(), image.width, image.height

    def glance(self):
        """A tiny grey picture of the screen without our own windows (Dip moves all the time)."""
        if self.background and self.target:  # only where the work is: the person may be typing somewhere else
            return self.look_at(self.target).convert("L").resize((192, 108))
        image = self.peek().convert("L")
        screen = self.screen_size()
        sx, sy = image.width / screen[0], image.height / screen[1]
        for l, t, r, b in self.our_rects():
            ImageDraw.Draw(image).rectangle((l * sx, t * sy, r * sx, b * sy), fill=0)
        return image.resize((192, 108))

    def look_at(self, window):
        """A picture of one window, only to be compared."""
        box = next(w[2] for w in self.windows() if w[3] == window)
        image, screen = self.peek(), self.screen_size()
        x, y = image.width / screen[0], image.height / screen[1]
        return image.crop((round(box[0] * x), round(box[1] * y), round(box[2] * x), round(box[3] * y)))

    opening = False  # a page was just opened and may not be there yet

    def empty(self):
        """Whether the window worked in has nothing in it, below its toolbar. A browser shows an empty window until a page
        arrives, and an empty window holds quite still. Left out: the right, where browsers put their popups, and the
        bottom, where they write what they wait for and where a full-size window has a dark edge."""
        window = self.target if self.background else self.front()
        try:
            low, high = self.look_at(window).convert("L").resize((192, 108)).crop((8, 27, 150, 102)).getextrema()
        except Exception:  # it was closed, or gives no picture
            return False
        return high - low < 12

    def settle(self, stop, shortest=0.35, longest=3.0):
        """Wait until the screen stops changing: a page that is still loading is shown finished,
        and a quick one isn't waited for. Gives up after `longest` (a video never stops)."""
        page, self.opening = self.opening, False
        longest += 5 if page else 0
        start, last, calm = time.monotonic(), None, 0
        while not stop.is_set() and time.monotonic() - start < longest:
            try:
                now = self.glance()
            except Exception:  # no picture: fall back to a fixed wait
                stop.wait(0.8)
                return
            calm = calm + 1 if last is not None and changed(last, now) < 0.002 else 0
            if calm >= 2 and time.monotonic() - start >= shortest and not (page and self.empty()):
                return
            last = now
            stop.wait(0.12)

    looked = None  # the window whose buttons were listed last

    def texts(self):
        """What that window says besides its buttons. A page in a browser is all text: of that, only what says that
        something went wrong."""
        try:
            found = [t for t in dict.fromkeys(el.name for el in self.access.texts(self.looked)) if t] if self.looked else []
            app = self.describe(self.looked)[1].lower() if found else ""
        except Exception:  # it closed, or doesn't answer; the picture still works
            return []
        browsers = [name.lower() for exe, mac in BROWSERS.values() for name in ((exe or mac).removesuffix(".exe"), mac)]
        return [t for t in found if app not in browsers or TROUBLED.search(t)][:20]

    def elements(self, width, height):
        """What can be pressed or filled in the target app, named by the app itself."""
        self.looked = None
        if not self.access:
            return []
        try:
            front = self.target if self.only else self.front()
            here = [w for w in self.windows() if w[3] == front]
            if here and here[0][0] == "Deepdive" and here[0][1].lower() in ("deepdive", "python", "pythonw"):
                return []  # our own, which is for the person
            if not here or self.private(here[0][0], here[0][1]) or not self.in_scope(here[0][1]):
                return []
            self.looked, found = front, self.named(front)
            for _ in range(2 if self.background else 0):  # a browser first has to be asked, and then needs a moment
                if found:
                    break
                time.sleep(0.5)
                found = self.named(front)
        except Exception:  # no names to offer; the picture still works
            return []
        screen = self.screen_size()
        for el in found:
            x, y = el.centre
            el.at = (round(x * width / screen[0]), round(y * height / screen[1]))
        return [el for el in found if 0 <= el.at[0] < width and 0 <= el.at[1] < height]

    def named(self, window):
        """Everything with a name in this window, and in the popups that belong to it."""
        popups = [w[3] for w in self.windows() if w[3] != window and self.whole(w[3]) == window and self.in_scope(w[1])
                  and not self.private(w[0], w[1])]
        found = []
        for one in (*popups, window):
            try:
                found += self.access.elements(one)
            except Exception:  # it closed, or doesn't answer; the others still count
                pass
        return found

    def name_at(self, x, y, width, height):
        """The real name of what a click would land on, or "" when the app does not say."""
        try:
            return self.access.name_at(*to_screen(x, y, (width, height), self.screen_size()))
        except Exception:
            return ""

    put = None  # where a click, drag or scroll of ours took the mouse, on a Mac

    def rest(self, longest=1.0):
        """Where the mouse has to be at the next step, unless the person moves it. For a moment after a click macOS can
        still give the old place, most of all while an app opens; taken as it was, the mouse had "moved" one step later."""
        put, self.put = self.put, None
        if put is None:
            return self.pointer()
        end = time.monotonic() + longest
        while time.monotonic() < end:
            x, y = self.pointer()
            if abs(x - put[0]) + abs(y - put[1]) < 5:
                break
            time.sleep(0.01)
        return put

    def our_rects(self):
        return [r for r in (self.own_rect, *self.pet_rects) if r]

    def inside_own(self, x, y):
        return any(l <= x <= r and t <= y <= b for l, t, r, b in self.our_rects())

    def clear(self, *points):
        if self.make_way and any(self.inside_own(x, y) for x, y in points):
            self.make_way(*points)

    def allowed_at(self, x, y):
        """Raises unless Deepdive may click this spot on the screen."""
        if self.inside_own(x, y):
            raise RuntimeError("Refused: that point is on Deepdive's own window.")
        for entry, (l, t, r, b) in self.blocked_windows():
            if l <= x <= r and t <= y <= b:
                raise RuntimeError(f"Refused: {entry} is on your block list.")
        if self.only and not self.in_scope(self.app_at(x, y)):
            raise RuntimeError(f"Refused: you are only sharing {self.only}.")

    def point(self, x, y, width, height):
        p = to_screen(x, y, (width, height), self.screen_size())
        self.clear(p)
        self.allowed_at(*p)
        return p

    def allowed_keys(self):
        """Raises unless Deepdive may type into the app in front."""
        if not self.blocked and not self.only:
            return
        title, app = self.front_window()
        if entry := self.private(title, app):
            raise RuntimeError(f"Refused: {entry} is on your block list.")
        if not self.in_scope(app):
            raise RuntimeError(f"Refused: you are only sharing {self.only}.")

    def allowed_window(self, window):
        title, app = self.describe(window)
        if entry := self.private(title, app):
            raise RuntimeError(f"Refused: {entry} is on your block list.")
        if not self.in_scope(app):
            raise RuntimeError(f"Refused: you are only sharing {self.only}.")

    def press_element(self, el):
        self.allowed_window(el.window)
        rect = self.access.current(el)
        if self.background:
            if not self.access.press(el):
                raise Missed(f"{el} can't be pressed in the background.")
            return
        if at := self.uncovered(el, rect):
            self.click(*at)
        elif not self.access.press(el):  # by its name, which reaches it under the Dock or a window that stays on top
            raise Missed(f"Another window covers {el}.")

    def uncovered(self, el, rect):
        """The middle of a button or field when a click there reaches it, or None."""
        x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        self.clear((x, y))
        if not self.owns(el.window, x, y):
            self.focus(el.window)
            if not self.owns(el.window, x, y):
                return None
        self.allowed_at(x, y)
        return x, y

    def quietly(self, cmd, width, height):
        """A step in the background, without mouse and keyboard. What can't be done that way is a miss, so the model
        tries another way. These used to end the whole request."""
        a = cmd.args
        if cmd.name == "click" and "right" not in a[2:] and "double" not in a[2:]:  # the button at that spot, by its name
            x, y = to_screen(a[0], a[1], (width, height), self.screen_size())
            there = [el for el in self.elements(width, height)
                     if el.rect[0] <= x < el.rect[2] and el.rect[1] <= y < el.rect[3]]
            if not there:
                raise Missed("At that spot is no button I can use in the background.")
            return self.press_element(min(there, key=lambda el: (el.rect[2] - el.rect[0]) * (el.rect[3] - el.rect[1])))
        if not self.target:
            raise Missed("Click the app you want me to work in, then ask again.")
        self.allowed_window(self.target)
        if cmd.name == "type" and (keys := keypad(a[0], self.elements(width, height))):
            for key in keys:
                self.press_element(key)
                time.sleep(0.05)
            try:  # the person wants to see what came out, and a display writes its numbers at the right
                shown = [el.rect for el in self.access.texts(keys[0].window) if re.search(r"\d", el.name)]
                self.clear(*((r - 20, (t + b) // 2) for _, t, r, b in shown))
            except Exception:
                pass
            return
        if cmd.name != "scroll":
            raise Missed(f"In the background I can only use named buttons and fields, not: {cmd}")
        if not self.access.scroll(self.target, a[2]):
            raise Missed("This app can't be scrolled in the background.")

    def fill_element(self, el, text):
        self.allowed_window(el.window)
        if self.background:
            self.access.current(el)
            if not self.access.fill(el, text):
                raise Missed(f"{el} can't be filled in the background.")
            return
        at = self.uncovered(el, self.access.current(el))
        if not at:
            if not self.access.fill(el, text):
                raise Missed(f"Another window covers {el}.")
            return
        self.click(*at)
        time.sleep(0.15)
        self.allowed_keys()
        self.press(["cmd" if MAC else "ctrl", "a"])
        self.type_text(text)

    def run(self, cmd, width, height):
        a = cmd.args
        if cmd.name == "wait":
            time.sleep(min(max(a[0], 0), 10000) / 1000)
            return
        if cmd.name in ("open", "launch"):
            if entry := privacy.match(a[0], self.blocked):
                raise RuntimeError(f"Refused: {entry} is on your block list.")
            if self.shared or (self.only and not self.background):
                raise RuntimeError(f"Refused: I am only working in {self.only}.")
            before = self.before() if self.background else None
            if cmd.name == "open":
                self.open_url(a[0], a[1] if len(a) > 1 else self.browser)
            else:
                self.launch(a[0])
            if self.background:
                self.follow(before)
            self.opening = cmd.name == "open"
            return
        if self.background:
            return self.quietly(cmd, width, height)
        if cmd.name in ("type", "press"):
            self.allowed_keys()
        if cmd.name == "click":
            x, y = self.point(a[0], a[1], width, height)
            self.click(x, y, right="right" in a[2:], double="double" in a[2:])
        elif cmd.name == "drag":
            self.clear(*(to_screen(*p, (width, height), self.screen_size()) for p in ((a[0], a[1]), (a[2], a[3]))))
            self.drag(self.point(a[0], a[1], width, height), self.point(a[2], a[3], width, height))
        elif cmd.name == "scroll":
            x, y = self.point(a[0], a[1], width, height)
            self.scroll(x, y, max(-20, min(20, a[2])))
        elif cmd.name == "type":
            self.type_text(a[0])
        elif cmd.name == "press":
            self.press(a[0].lower().split("+"))


SHORT = {"vs code": "visual studio code", "vscode": "visual studio code", "cmd": "command prompt"}


def best_app(name, apps):
    """The (name, id) that fits best: the same name, then one that starts with it, then one with all its words."""
    want = name.strip().lower()
    if want not in [a[0].lower() for a in apps]:
        want = re.sub(r"^the\s+|\s+app$|\.exe$", "", want)  # "the Discord app"
        want = SHORT.get(want, want)
    apps = sorted((a for a in apps if not a[0].lower().startswith("uninstall")), key=lambda a: len(a[0]))
    for fits in (lambda n: n == want, lambda n: n.startswith(want),
                 lambda n: set(want.split()) <= set(n.split())):
        for app in apps:
            if want and fits(app[0].lower()):
                return app
    return None


# ---------------------------------------------------------------- Windows

WIN_KEYS = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "up": 0x26, "down": 0x28, "left": 0x25,
    "right": 0x27, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "cmd": 0x5B,
    "=": 0xBB, "plus": 0xBB, "-": 0xBD, ",": 0xBC, ".": 0xBE, "/": 0xBF,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2E, 0x5B}


class Windows(Base):
    def __init__(self):
        from ctypes import wintypes as w
        u = self.u = ctypes.windll.user32
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixels on scaled displays
        except (AttributeError, OSError):
            u.SetProcessDPIAware()

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD),
                        ("dwFlags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class Keyboard(ctypes.Structure):
            _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD),
                        ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class Union(ctypes.Union):
            _fields_ = [("mi", Mouse), ("ki", Keyboard)]

        class Input(ctypes.Structure):
            _fields_ = [("type", w.DWORD), ("u", Union)]

        self.Mouse, self.Keyboard, self.Union, self.Input, self.w = Mouse, Keyboard, Union, Input, w
        u.GetForegroundWindow.restype = w.HWND
        u.SetForegroundWindow.argtypes = [w.HWND]
        u.GetAncestor.restype = w.HWND
        u.GetAncestor.argtypes = [w.HWND, w.UINT]
        u.WindowFromPoint.restype = w.HWND
        u.WindowFromPoint.argtypes = [w.POINT]
        self.access = access.WindowsAccess()

    def _describe(self, hwnd):
        """(title, program name) of a window."""
        w, k = self.w, ctypes.windll.kernel32
        title = ctypes.create_unicode_buffer(512)
        self.u.GetWindowTextW(w.HWND(hwnd), title, 512)
        pid = w.DWORD()
        self.u.GetWindowThreadProcessId(w.HWND(hwnd), ctypes.byref(pid))
        if self._class(hwnd) == "ApplicationFrameWindow":  # store apps sit inside a shared frame
            inner = []

            def visit(child, _):
                other = w.DWORD()
                self.u.GetWindowThreadProcessId(w.HWND(child), ctypes.byref(other))
                if other.value != pid.value:
                    inner.append(other.value)
                return not inner

            self.u.EnumChildWindows(w.HWND(hwnd), ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(visit), 0)
            if inner:
                pid.value = inner[0]
        app = ""
        k.OpenProcess.restype = w.HANDLE
        process = k.OpenProcess(0x1000, False, pid.value)
        if process:
            path, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            if k.QueryFullProcessImageNameW(w.HANDLE(process), 0, path, ctypes.byref(size)):
                app = path.value.rsplit("\\", 1)[-1].rsplit(".", 1)[0]
            k.CloseHandle(w.HANDLE(process))
        return title.value, app

    def _class(self, hwnd):
        name = ctypes.create_unicode_buffer(128)
        self.u.GetClassNameW(self.w.HWND(hwnd), name, 128)
        return name.value

    def is_shell(self, hwnd):
        """The desktop and taskbar, which belong to nobody's work."""
        return self._class(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")

    def scoped(self):
        return [w for w in super().scoped() if not self.is_shell(w[3])]

    def whole(self, window):
        return self.u.GetAncestor(self.w.HWND(window), 3) or window if window else window  # 3: the end of its owners

    def look_at(self, window):
        """Its own pixels: other windows may lie on it."""
        return self.window_image(next(w for w in self.windows() if w[3] == window))

    def window_image(self, window):
        """Only this window's own pixels, even when it is covered."""
        u, g, w = self.u, ctypes.windll.gdi32, self.w
        hwnd, (l, t, r, b) = window[3], window[2]
        width, height = r - l, b - t
        for fn in (u.GetDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
            fn.restype = ctypes.c_void_p
        g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = g.DeleteObject.argtypes = [ctypes.c_void_p]
        g.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        g.SelectObject.argtypes = u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u.GetDC.argtypes = [ctypes.c_void_p]
        u.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.UINT]
        g.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.UINT, w.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, w.UINT]
        screen = u.GetDC(None)
        memory = g.CreateCompatibleDC(screen)
        bitmap = g.CreateCompatibleBitmap(screen, width, height)
        before = g.SelectObject(memory, bitmap)
        try:
            drawn = u.PrintWindow(hwnd, memory, 2)  # 2: include GPU-drawn content
            g.SelectObject(memory, before)
            header = (ctypes.c_uint32 * 10)(40, width, -height & 0xFFFFFFFF, 1 | 32 << 16)
            data = ctypes.create_string_buffer(width * height * 4)
            if not drawn or not g.GetDIBits(memory, bitmap, 0, height, data, header, 0):
                raise RuntimeError(f"{window[1]} would not let me take its picture.")
            return Image.frombuffer("RGB", (width, height), data.raw, "raw", "BGRX", 0, 1)
        finally:
            g.DeleteObject(bitmap)
            g.DeleteDC(memory)
            u.ReleaseDC(None, screen)

    def _root_at(self, x, y):
        return self.u.GetAncestor(self.u.WindowFromPoint(self.w.POINT(x, y)), 2)

    def app_at(self, x, y):
        return self.describe(self._root_at(x, y))[1]

    def owns(self, window, x, y):
        return self._root_at(x, y) == window

    def launch(self, name):
        """Straight from Windows' list of installed apps. Nothing is typed, so nothing can land in the wrong window."""
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitialize()
            ours = True
        except OSError:  # reading the buttons on screen has set this thread up already, in another way that also works
            ours = False
        try:
            folder = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder")
            items = folder.Items()
            apps = [(items.Item(i).Name, items.Item(i).Path) for i in range(items.Count)]
        finally:
            if ours:
                comtypes.CoUninitialize()
        found = best_app(name, apps)
        if not found:
            raise NoApp(f"I could not find an app called {name}.")
        if entry := privacy.match(found[0], self.blocked):
            raise RuntimeError(f"Refused: {entry} is on your block list.")
        before = {w[3] for w in self.windows()}
        os.startfile("shell:AppsFolder\\" + found[1])
        for _ in range(100):  # until its window is there, so the next picture shows it. A cold start can take a while.
            time.sleep(0.2)
            if new := [w for w in self.windows() if w[3] not in before and w[0]]:
                time.sleep(0.6)
                self.focus(new[0][3])
                return
            title, app = self.front_window()  # it was open already, and Windows brought it forward
            if found[0].lower() in (title + " " + app).lower():
                time.sleep(0.6)
                return
        raise Missed(f"{found[0]} is starting, but it has no window yet.")

    def windows(self):
        """[(title, program, rect, handle)] for every window that can be seen, front to back."""
        w, found = self.w, []
        dwm = ctypes.windll.dwmapi

        def visit(hwnd, _):
            if not self.u.IsWindowVisible(w.HWND(hwnd)) or self.u.IsIconic(w.HWND(hwnd)):
                return True
            cloaked = ctypes.c_int()
            dwm.DwmGetWindowAttribute(w.HWND(hwnd), 14, ctypes.byref(cloaked), 4)
            if not cloaked.value:  # not parked on another virtual desktop
                rect = w.RECT()
                self.u.GetWindowRect(w.HWND(hwnd), ctypes.byref(rect))
                if rect.right > rect.left and rect.bottom > rect.top:
                    title, app = self._describe(hwnd)
                    found.append((title, app, (rect.left, rect.top, rect.right, rect.bottom), hwnd))
            return True

        callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(visit)
        if not self.u.EnumWindows(callback, 0):
            raise RuntimeError("Could not check your block list, so I did not look at the screen.")
        return found

    def front_window(self):
        hwnd = self.u.GetForegroundWindow()
        return self._describe(hwnd) if hwnd else ("", "")

    def describe(self, hwnd):
        return self._describe(hwnd) if hwnd else ("", "")

    def _send(self, event):
        if self.u.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
            raise RuntimeError("Windows blocked the input (is the target running as administrator?)")

    def _mouse(self, flags, data=0):
        self._send(self.Input(0, self.Union(mi=self.Mouse(0, 0, data & 0xFFFFFFFF, flags, 0, 0))))

    def _key(self, vk=0, scan=0, flags=0):
        if vk:  # some apps ignore keys that arrive without a hardware scan code
            scan = self.u.MapVirtualKeyW(vk, 0)
        self._send(self.Input(1, self.Union(ki=self.Keyboard(vk, scan, flags, 0, 0))))

    def screen_size(self):
        return self.u.GetSystemMetrics(0), self.u.GetSystemMetrics(1)

    def pointer(self):
        p = self.w.POINT()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def move(self, x, y):
        self.u.SetCursorPos(x, y)
        time.sleep(0.05)

    def click(self, x, y, right=False, double=False):
        self.move(x, y)
        down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
        for _ in range(2 if double else 1):
            self._mouse(down)
            self._mouse(up)

    def drag(self, start, end):
        self.move(*start)
        self._mouse(0x0002)
        try:
            for i in range(1, 11):
                self.move(*(round(s + (e - s) * i / 10) for s, e in zip(start, end)))
        finally:
            self._mouse(0x0004)

    def scroll(self, x, y, notches):
        self.move(x, y)
        self._mouse(0x0800, -120 * notches)

    def type_text(self, text):
        for ch in text:
            if ch == "\n":
                self.press(["enter"])
                continue
            stroke = self._layout_key(ch)
            if stroke:
                # Real keys. Unicode packets get garbled when an app (Windows 11 Notepad) lags.
                vk, shift = stroke
                if shift:
                    self._key(vk=0x10)
                    time.sleep(0.02)
                try:
                    self._key(vk=vk)
                    self._key(vk=vk, flags=2)
                finally:
                    if shift:
                        time.sleep(0.02)
                        self._key(vk=0x10, flags=2)
                time.sleep(0.01)
                continue
            units = ch.encode("utf-16-le")
            for i in range(0, len(units), 2):
                unit = int.from_bytes(units[i:i + 2], "little")
                self._key(scan=unit, flags=0x0004)
                self._key(scan=unit, flags=0x0006)
            time.sleep(0.05)  # give the app time to read each packet

    def _layout_key(self, ch):
        """(virtual key, needs shift) on the target's keyboard layout, or None."""
        u = self.u
        u.GetKeyboardLayout.restype = ctypes.c_void_p
        u.VkKeyScanExW.argtypes = [self.w.WCHAR, ctypes.c_void_p]
        u.VkKeyScanExW.restype = ctypes.c_short
        u.MapVirtualKeyExW.argtypes = [self.w.UINT, self.w.UINT, ctypes.c_void_p]
        if ord(ch) > 0xFFFF:
            return None
        thread = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None)
        layout = u.GetKeyboardLayout(thread)
        scan = u.VkKeyScanExW(ch, layout)
        vk, mods = scan & 0xFF, (scan >> 8) & 0xFF
        if scan == -1 or mods > 1 or u.MapVirtualKeyExW(vk, 2, layout) & 0x80000000:
            return None  # not on this layout, needs AltGr, or is a dead key
        shift = bool(mods)
        if ch.isalpha() and u.GetKeyState(0x14) & 1:  # Caps Lock flips letters
            shift = not shift
        return vk, shift

    def press(self, keys):
        codes = []
        for key in keys:
            if key in WIN_KEYS:
                codes.append(WIN_KEYS[key])
            elif len(key) == 1 and key.isascii() and key.isalnum():
                codes.append(ord(key.upper()))
            else:
                raise Missed(f"Unknown key: {key}")
        held = []
        try:
            for vk in codes:
                self._key(vk=vk, flags=1 if vk in EXTENDED else 0)
                held.append(vk)
        finally:
            for vk in reversed(held):
                self._key(vk=vk, flags=2 | (1 if vk in EXTENDED else 0))

    def key_down(self, name):
        code = 0x01 if name == "mouse" else WIN_KEYS.get(name) or ord(name.upper())
        return bool(self.u.GetAsyncKeyState(code) & 0x8000)

    def front(self):
        return self.u.GetForegroundWindow()

    def focus(self, handle):
        """Bring a window to the front, and wait until it is there: a click sent before that can get lost."""
        w, u = self.w, self.u
        if not handle:
            return False
        if u.IsIconic(w.HWND(handle)):
            u.ShowWindow(w.HWND(handle), 9)  # SW_RESTORE
        for attempt in range(3):
            if u.GetForegroundWindow() == handle:
                break
            front = u.GetWindowThreadProcessId(w.HWND(u.GetForegroundWindow()), None)
            me = ctypes.windll.kernel32.GetCurrentThreadId()
            # Windows only lets the program in front pass the front on, so join its input for a moment
            joined = attempt and front and front != me and u.AttachThreadInput(me, front, True)
            try:
                u.BringWindowToTop(w.HWND(handle))
                u.SetForegroundWindow(w.HWND(handle))
            finally:
                if joined:
                    u.AttachThreadInput(me, front, False)
            for _ in range(10):
                if u.GetForegroundWindow() == handle:
                    break
                time.sleep(0.03)
        time.sleep(0.15)
        return u.GetForegroundWindow() == handle

    def missing_permissions(self):
        return []

    def request_permission(self, name):
        pass

    def open_again(self):
        pass


# ---------------------------------------------------------------- macOS

BUNDLE = "app.deepdive.desktop"  # as in packaging/build.py
MAC_KEYS = dict(zip("asdfhgzxcv", range(10)))
MAC_KEYS.update({"b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19,
                 "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "plus": 24, "9": 25, "7": 26,
                 "-": 27, "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "enter": 36,
                 "return": 36, "l": 37, "j": 38, "k": 40, ",": 43, "/": 44, "n": 45, "m": 46,
                 ".": 47, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "escape": 53,
                 "cmd": 55, "win": 55, "shift": 56, "alt": 58, "option": 58, "ctrl": 59,
                 "control": 59, "home": 115, "pageup": 116, "delete": 117, "del": 117, "end": 119,
                 "pagedown": 121, "left": 123, "right": 124, "down": 125, "up": 126,
                 "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98,
                 "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111})
MAC_FLAGS = {55: 0x100000, 56: 0x20000, 58: 0x80000, 59: 0x40000}


def mac_letters():
    """{character: key code} for this Mac's own keyboard. The codes above are places on an American one: on a German
    keyboard cmd+z pressed cmd+y, and on a French one cmd+a pressed cmd+q. Only for the main thread."""
    try:
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        ptr, u16, u32 = ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint32
        for name, res, args in (("TISCopyCurrentASCIICapableKeyboardLayoutInputSource", ptr, []),
                                ("TISGetInputSourceProperty", ptr, [ptr, ptr]), ("CFDataGetBytePtr", ptr, [ptr]),
                                ("LMGetKbdType", ctypes.c_uint8, []), ("CFRelease", None, [ptr]),
                                ("UCKeyTranslate", ctypes.c_int32, [ptr, u16, u16, u32, u32, u32, ptr, ctypes.c_ulong, ptr, ptr])):
            fn = getattr(carbon, name)
            fn.restype, fn.argtypes = res, args
        source = carbon.TISCopyCurrentASCIICapableKeyboardLayoutInputSource()
        layout = carbon.CFDataGetBytePtr(carbon.TISGetInputSourceProperty(
            source, ptr.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData")))
        found = {}
        for code in range(51):
            dead, length, text = u32(0), ctypes.c_ulong(0), (u16 * 4)()
            if not carbon.UCKeyTranslate(layout, code, 3, 0, carbon.LMGetKbdType(), 1, ctypes.byref(dead), 4,
                                         ctypes.byref(length), text) and length.value == 1:
                found.setdefault(chr(text[0]).lower(), code)
        carbon.CFRelease(source)
    except Exception:  # the places on an American keyboard
        return {}
    letters = {k: v for k, v in found.items() if len(k) == 1 and k in MAC_KEYS}
    if "+" in found:  # where the plus has a key of its own, that one zooms in
        letters["plus"] = letters["="] = found["+"]
    return letters


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGRect(ctypes.Structure):
    _fields_ = [("origin", CGPoint), ("size", CGPoint)]


class Mac(Base):
    def __init__(self):
        cg = self.cg = ctypes.CDLL(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        ptr, u32, i32 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32

        def sig(name, res, *args):
            fn = getattr(cg, name)
            fn.restype, fn.argtypes = res, list(args)

        sig("CGMainDisplayID", u32)
        sig("CGDisplayBounds", CGRect, u32)
        sig("CGEventCreate", ptr, ptr)
        sig("CGEventGetLocation", CGPoint, ptr)
        sig("CGEventCreateMouseEvent", ptr, ptr, u32, CGPoint, u32)
        sig("CGEventCreateKeyboardEvent", ptr, ptr, ctypes.c_uint16, ctypes.c_bool)
        # The "2" form is not variadic, so ctypes can call it safely on Apple silicon.
        sig("CGEventCreateScrollWheelEvent2", ptr, ptr, u32, u32, i32, i32, i32)
        sig("CGEventKeyboardSetUnicodeString", None, ptr, ctypes.c_ulong, ptr)
        sig("CGEventSetIntegerValueField", None, ptr, u32, ctypes.c_int64)
        sig("CGEventSetFlags", None, ptr, ctypes.c_uint64)
        sig("CGEventPost", None, u32, ptr)
        sig("CGEventSourceKeyState", ctypes.c_bool, i32, ctypes.c_uint16)
        sig("CGEventSourceButtonState", ctypes.c_bool, i32, u32)
        sig("CFRelease", None, ptr)
        self.access = access.MacAccess()
        self.keys = {**MAC_KEYS, **mac_letters()}
        self.access.a = self.keys["a"]

    def _post(self, event):
        if not event:
            raise RuntimeError("macOS could not create the input event.")
        self.cg.CGEventPost(0, event)
        self.cg.CFRelease(event)
        time.sleep(0.01)

    def _mouse(self, kind, x, y, button=0, clicks=1):
        self.put = round(x), round(y)
        event = self.cg.CGEventCreateMouseEvent(None, kind, CGPoint(x, y), button)
        self.cg.CGEventSetIntegerValueField(event, 1, clicks)
        self._post(event)

    def screen_size(self):
        size = self.cg.CGDisplayBounds(self.cg.CGMainDisplayID()).size
        return int(size.x), int(size.y)

    def pointer(self):
        event = self.cg.CGEventCreate(None)
        p = self.cg.CGEventGetLocation(event)
        self.cg.CFRelease(event)
        return round(p.x), round(p.y)

    def click(self, x, y, right=False, double=False):
        self._mouse(5, x, y)
        down, up, button = (3, 4, 1) if right else (1, 2, 0)
        for n in range(1, 3 if double else 2):
            self._mouse(down, x, y, button, n)
            self._mouse(up, x, y, button, n)

    def drag(self, start, end):
        self._mouse(5, *start)
        self._mouse(1, *start)
        x, y = start
        try:
            for i in range(1, 11):
                x, y = (s + (e - s) * i / 10 for s, e in zip(start, end))
                self._mouse(6, x, y)
        finally:
            self._mouse(2, x, y)

    def scroll(self, x, y, notches):
        self._mouse(5, x, y)
        self._post(self.cg.CGEventCreateScrollWheelEvent2(None, 1, 1, -3 * notches, 0, 0))

    def type_text(self, text):
        for ch in text:
            if ch == "\n":
                self.press(["enter"])
                continue
            units = ch.encode("utf-16-le")
            buf = (ctypes.c_uint16 * (len(units) // 2)).from_buffer_copy(units)
            for down in (True, False):
                event = self.cg.CGEventCreateKeyboardEvent(None, 0, down)
                self.cg.CGEventKeyboardSetUnicodeString(event, len(buf), buf)
                self.cg.CGEventSetFlags(event, 0)
                self._post(event)

    def press(self, keys):
        unknown = [k for k in keys if k not in self.keys]
        if unknown:
            raise Missed(f"Unknown key: {unknown[0]}")
        flags, held = 0, []

        def send(code, down):
            event = self.cg.CGEventCreateKeyboardEvent(None, code, down)
            self.cg.CGEventSetFlags(event, flags)
            self._post(event)

        try:
            for code in (self.keys[k] for k in keys):
                flags |= MAC_FLAGS.get(code, 0)
                send(code, True)
                held.append(code)
        finally:
            for code in reversed(held):
                flags &= ~MAC_FLAGS.get(code, 0)
                send(code, False)
        if len(keys) > 1:
            time.sleep(0.25)  # a web page carries out a shortcut a moment later: select all took the next letter with it

    def key_down(self, name):
        if name == "mouse":
            return self.cg.CGEventSourceButtonState(0, 0)
        return self.cg.CGEventSourceKeyState(0, self.keys[name])

    def open_apps(self):
        """Without the Dock, Control Center and other parts of macOS, which have their windows above all apps."""
        return sorted({w[1] for w in self.windows(19) if w[0] and w[1]} - {"Deepdive"}, key=str.lower)

    def windows(self, top=25):
        """[(title, app, rect, (pid, window number))], front to back."""
        import Quartz
        listed = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
        if listed is None:  # fail closed: no list, no screenshot
            raise RuntimeError("Could not check your block list, so I did not look at the screen.")
        found = []
        for w in listed:
            if w.get("kCGWindowLayer", 0) > top or not w.get("kCGWindowAlpha", 1):
                continue  # the menu bar and other system layers
            box = w["kCGWindowBounds"]
            x, y = int(box["X"]), int(box["Y"])
            found.append((str(w.get("kCGWindowName") or ""), str(w.get("kCGWindowOwnerName") or ""),
                          (x, y, x + int(box["Width"]), y + int(box["Height"])),
                          (int(w["kCGWindowOwnerPID"]), int(w["kCGWindowNumber"]))))
        return found

    def photo(self, *options):
        """A picture taken by macOS's own screenshot tool, or None when it refused."""
        import subprocess
        import tempfile
        if "Screen Recording" in self.missing_permissions():
            # Older versions of macOS hand over a picture without the windows then. And without their titles, which
            # need the same permission, the block list could not cover a website.
            raise Unseen
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "photo.bmp")  # as it is: packing it as a PNG took longer than the picture
            try:
                done = subprocess.run(["screencapture", "-x", "-t", "bmp", *options, path], capture_output=True, text=True, timeout=10)
            except subprocess.TimeoutExpired:
                raise RuntimeError("macOS took too long to take a picture of the screen. Try again.") from None
            if done.returncode or not os.path.exists(path):
                if sys.stderr:  # the window says it in plain words; the log keeps what really happened
                    print(f"screencapture: {done.returncode} {done.stderr.strip()}", file=sys.stderr)
                return None
            with Image.open(path) as image:
                return image.convert("RGB")

    refused = False  # macOS says the permission is there, and still gave no picture

    def picture(self):
        self.refused = False
        for wait in (0, 0.3, 0.8):  # it can fail for a moment, permission or not, while another app opens
            time.sleep(wait)
            if image := self.photo():
                self.uncover()
                return image
        self.refused = True
        raise Unseen

    def peek(self):
        """Straight from macOS, small and grey. Its screenshot tool takes a good part of a second each time, and this is
        done at least three times after every step. What the model gets still comes from that tool: it says so when it
        may not look, and this doesn't."""
        try:
            import Quartz
            shot = Quartz.CGDisplayCreateImage(Quartz.CGMainDisplayID())
            wide, tall = 768, round(768 * Quartz.CGImageGetHeight(shot) / Quartz.CGImageGetWidth(shot))
            dots = bytearray(wide * tall)
            paper = Quartz.CGBitmapContextCreate(dots, wide, tall, 8, wide, Quartz.CGColorSpaceCreateDeviceGray(),
                                                 Quartz.kCGImageAlphaNone)
            Quartz.CGContextDrawImage(paper, Quartz.CGRectMake(0, 0, wide, tall), shot)
            return Image.frombytes("L", (wide, tall), bytes(dots))
        except Exception:  # a macOS that no longer has it
            return self.picture()

    ASKING = ("UserNotificationCenter", "universalAccessAuthWarn")  # the programs that show macOS's own questions
    spilled = False  # our window hangs over the edge of a small screen

    def question(self, owners):
        """Where a question of macOS's is on the screen -> (left, top, right, bottom), or None."""
        import Quartz
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
            if w.get("kCGWindowOwnerName") in owners:
                b = w["kCGWindowBounds"]
                return b["X"], b["Y"], b["X"] + b["Width"], b["Y"] + b["Height"]

    def uncover(self):
        """Our window floats higher than macOS's own questions, so one can lie behind it, unseen. Then it steps aside.
        macOS 15 asks one at the first picture, and again every month."""
        if not self.make_way:
            return
        if box := self.question(self.ASKING[:1]):  # the microphone, or direct access: waits for an answer now
            l, t, r, low = box
            self.make_way((l, t), (r, t), (l, low), (r, low), spill=True)
            if not self.spilled:
                self.spilled = True
                threading.Thread(target=self._come_back, daemon=True).start()
        elif box := self.question(self.ASKING[1:]):  # can stay open for long, behind System Settings
            l, t, r, low = box
            self.make_way((l, t), (r, t), (l, low), (r, low))
            self.make_way(((l + r) / 2, t), ((l + r) / 2, low))  # a small screen: at least its middle

    def _come_back(self):
        while self.question(self.ASKING[:1]):
            time.sleep(0.5)
        self.spilled = False
        self.make_way()

    def window_image(self, window):
        image = self.photo("-o", f"-l{window[3][1]}")
        if image is None:
            raise RuntimeError(f"{window[1]} would not let me take its picture.")
        return image

    def front_window(self):
        """The app in front can have no window open (Finder over an empty desktop): its name, with no title."""
        from AppKit import NSWorkspace
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is None:
            raise RuntimeError("Could not tell which app is in front, so I did not type.")
        pid = int(front.processIdentifier())
        for title, app, _, window in self.windows():
            if window[0] == pid:
                return title, app
        return "", str(front.localizedName() or "")

    def describe(self, window):
        """window is a process id, or (pid, window number)."""
        for title, app, _, w in self.windows():
            if w == window or w[0] == window:
                return title, app
        return "", ""

    def elements(self, width, height):
        if not self.only:  # front() is a process here; find its first window
            front = self.front()
            self.target = next((w[3] for w in self.windows() if w[3][0] == front), None)
        real, self.front = self.front, lambda: self.target
        try:
            return super().elements(width, height)
        finally:
            self.front = real

    def hit(self, x, y):
        """(app, process id) that a click there would reach, as macOS itself decides it. Its list of windows can't
        tell: the Dock has one over the whole screen that lets clicks through."""
        import Quartz
        from AppKit import NSWindow
        number = NSWindow.windowNumberAtPoint_belowWindowWithWindowNumber_((x, self.screen_size()[1] - y), 0)
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, number) or []:
            return str(w.get("kCGWindowOwnerName") or ""), int(w["kCGWindowOwnerPID"])
        return "", None

    def clear(self, *points):
        """macOS moves our window a moment after it is told to; until then a click there would land on it."""
        super().clear(*points)
        for _ in range(30):
            if all(self.hit(x, y)[1] != os.getpid() for x, y in points):
                break
            time.sleep(0.03)

    def app_at(self, x, y):
        return self.hit(x, y)[0]

    def owns(self, window, x, y):
        """Any window of the same app: its menus, sheets and panels are windows of their own."""
        return self.hit(x, y)[1] == window[0]

    def is_shell(self, window):
        return False

    def launch(self, name):
        before = self.front()
        if not self.opened(name, "-a", name):  # it knows an app only by its whole name
            app = best_app(name, self.installed())
            if not app or not self.opened(app[0], app[1]):
                raise NoApp(f"I could not find an app called {name}.")
            name = app[0]
        self.arrive(before, name)

    def opened(self, name, *what):
        """Whether macOS opened it. The first time a downloaded app is opened, macOS asks the person first, and `open`
        waits for that answer without end. It is theirs to give, so they are told."""
        import subprocess
        try:
            return subprocess.run(["open", *what], capture_output=True, timeout=12).returncode == 0
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{name} hasn't opened yet. If your Mac is asking whether it may open, answer that, then ask me again.") from None

    def installed(self):
        """[(name, path)] of the apps on this Mac, also those one folder down, such as Utilities."""
        import pathlib
        places = (pathlib.Path("/Applications"), pathlib.Path("/System/Applications"), pathlib.Path.home() / "Applications")
        return [(p.stem, str(p)) for place in places for look in ("*.app", "*/*.app") for p in place.glob(look)
                if ".app" not in p.parent.name]

    def arrive(self, before, name, longest=8):
        """Until the app that was just opened is in front and has a window. The next picture then shows it, instead of
        a turn being spent on looking at a screen where it isn't yet."""
        from AppKit import NSWorkspace
        end, name = time.monotonic() + longest, name.lower()
        while time.monotonic() < end:
            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            # on a German Mac Calculator is called Rechner, but its file is still Calculator.app
            file = app.bundleURL() if app else None
            here = [str(n).lower() for n in (app and app.localizedName(), file and file.lastPathComponent()) if n]
            if self.front() != before or any(name in n or n.removesuffix(".app") in name for n in here):
                if any(w[3][0] == self.front() and w[2][3] - w[2][1] > 60 for w in self.windows()):
                    return
            time.sleep(0.1)

    def front(self):
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(app.processIdentifier()) if app else None

    def focus(self, handle):
        from AppKit import NSRunningApplication
        pid = handle[0] if isinstance(handle, tuple) else handle
        if pid:
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
            if app:
                app.activateWithOptions_(2)
                time.sleep(0.2)

    def missing_permissions(self):
        missing = []
        self.cg.AXIsProcessTrusted.restype = ctypes.c_bool
        if not self.cg.AXIsProcessTrusted():
            missing.append("Accessibility")
        try:
            self.cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
            if self.refused or not self.cg.CGPreflightScreenCaptureAccess():
                missing.append("Screen Recording")
        except AttributeError:
            pass
        return missing

    PANES = {"Screen Recording": "ScreenCapture", "Accessibility": "Accessibility"}
    started_over = ()  # permissions already taken off the list since Deepdive was opened

    def request_permission(self, name):
        """Put Deepdive on the permission's list (macOS shows its own prompt the first time), then open that
        page of System Settings, where it is switched on."""
        import subprocess
        if name not in self.PANES:
            return
        if self.make_way:  # our window floats above macOS's question and System Settings, and hid them
            wide, tall = self.screen_size()
            self.make_way((wide // 2, tall * 3 // 10), (wide // 2, tall // 2), (wide * 7 // 10, tall // 2))
        if getattr(sys, "frozen", False) and name in self.missing_permissions() and name not in self.started_over:
            # macOS ties a permission to one exact build of an app that Apple didn't sign. After an update the old
            # switch stays on and does nothing, so it has to go before macOS asks about this build. Once only: the
            # permission given after that shows here only when Deepdive is opened again.
            self.started_over += (name,)
            # While a question of macOS's is still open, even one an earlier copy left behind, it ignores the next.
            # Closing it answers nothing.
            subprocess.run(["killall", "universalAccessAuthWarn"], capture_output=True, timeout=10)
            time.sleep(0.5)
            subprocess.run(["tccutil", "reset", self.PANES[name], BUNDLE], capture_output=True, timeout=10)
        try:
            if name == "Screen Recording":
                self.cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
                self.cg.CGRequestScreenCaptureAccess()
            else:
                from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
                AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
        except (AttributeError, ImportError):
            pass
        if name in self.missing_permissions():
            subprocess.Popen(["open", f"x-apple.systempreferences:com.apple.preference.security?Privacy_{self.PANES[name]}"])

    def open_again(self):
        """Open Deepdive once this copy has ended: macOS lets only a newly opened app use Screen Recording."""
        import subprocess
        if getattr(sys, "frozen", False):
            from AppKit import NSBundle
            # -n: for a moment macOS still counts the copy that ended as running, and only tells that one to come
            # forward. Then a look whether one is there, and again if not.
            how = ('for i in 1 2 3; do open -n "$1" || open -n -b "$2"; sleep 5; '
                   'pgrep -f "Contents/MacOS/Deepdive$" > /dev/null && break; done'), str(NSBundle.mainBundle().bundlePath()), BUNDLE
        else:
            how = '"$1" -m deepdive', sys.executable
        subprocess.Popen(["/bin/sh", "-c", f'while kill -0 "$0" 2> /dev/null; do sleep 0.2; done; {how[0]}', str(os.getpid()),
                          *how[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def get():
    if sys.platform == "win32":
        return Windows()
    if MAC:
        return Mac()
    raise SystemExit("Deepdive runs on Windows and macOS.")
