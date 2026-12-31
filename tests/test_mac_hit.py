"""Which app a click reaches on a Mac, and noticing that the person took the mouse. Runs on any computer."""
import os
import types
import unittest
from unittest import mock

from deepdive import access, app, desktop
from deepdive.core import Command

WINDOWS = {7: ("Dock", 70), 8: ("Calculator", 80), 9: ("Calculator", 80), 10: ("Mail", 90)}


class Hit(unittest.TestCase):
    def setUp(self):
        self.mac = desktop.Mac.__new__(desktop.Mac)
        self.mac.screen_size = lambda: (1000, 800)
        self.asked, self.number = [], 8

        def at(point, below):
            self.asked.append(point)
            return self.number
        quartz = types.SimpleNamespace(kCGWindowListOptionIncludingWindow=8, CGWindowListCopyWindowInfo=lambda _, n: [
            {"kCGWindowOwnerName": WINDOWS[n][0], "kCGWindowOwnerPID": WINDOWS[n][1]}] if n in WINDOWS else None)
        appkit = types.SimpleNamespace(NSWindow=types.SimpleNamespace(windowNumberAtPoint_belowWindowWithWindowNumber_=at))
        patch = mock.patch.dict("sys.modules", Quartz=quartz, AppKit=appkit)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_menu_or_sheet_of_the_same_app_counts_as_that_app(self):
        for self.number, mine in ((8, True), (9, True), (10, False), (7, False), (0, False)):
            self.assertEqual(self.mac.owns((80, 8), 10, 20), mine)
        self.assertEqual(self.asked[0], (10, 780))  # macOS counts this one from the bottom

    def test_a_click_waits_until_our_window_has_really_moved(self):
        me = {5: ("Deepdive", os.getpid())}
        with mock.patch.dict(WINDOWS, me), mock.patch.object(desktop.time, "sleep", side_effect=lambda _: naps.append(1)):
            naps, self.number = [], 5
            self.mac.own_rect = (0, 0, 100, 100)

            def moved(*_):  # told to move; macOS does it a little later
                self.mac.own_rect = (500, 0, 600, 100)
            self.mac.make_way = moved
            real = self.mac.hit
            self.mac.hit = lambda x, y: (setattr(self, "number", 8) if len(naps) == 4 else None, real(x, y))[1]
            self.mac.clear((10, 20))
            self.assertEqual(len(naps), 4)
            self.assertEqual(self.mac.app_at(10, 20), "Calculator")

    def test_the_app_under_a_spot(self):
        self.assertEqual(self.mac.app_at(10, 20), "Calculator")
        self.number = 0
        self.assertEqual(self.mac.app_at(10, 20), "")


class Opening(unittest.TestCase):
    """The next picture was taken before the app was there, and a turn went into looking at the old screen."""

    def open(self, name, front, windows):
        """front, windows: what macOS says each time it is asked."""
        mac, now = desktop.Mac.__new__(desktop.Mac), [0]
        app_at = lambda: front[min(now[0], len(front) - 1)]
        workspace = types.SimpleNamespace(frontmostApplication=lambda: types.SimpleNamespace(
            localizedName=lambda: app_at()[0], bundleURL=lambda: types.SimpleNamespace(lastPathComponent=lambda: app_at()[2:] and app_at()[2])))
        appkit = types.SimpleNamespace(NSWorkspace=types.SimpleNamespace(sharedWorkspace=lambda: workspace))
        mac.front = lambda: app_at()[1]
        mac.windows = lambda: [("", "", (0, 0, 300, 400), (pid, 1)) for pid in windows[min(now[0], len(windows) - 1)]]
        with mock.patch.dict("sys.modules", AppKit=appkit), \
                mock.patch.object(desktop.time, "monotonic", lambda: now[0] / 10), \
                mock.patch.object(desktop.time, "sleep", lambda _: now.__setitem__(0, now[0] + 1)), \
                mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)):
            mac.launch(name)
        return now[0]

    def test_waits_until_the_app_is_in_front_with_a_window(self):
        mail, sums = ("Mail", 1), ("Calculator", 2)
        self.assertEqual(self.open("calculator", [mail] * 4 + [sums], [{1}] * 7 + [{1, 2}]), 7)
        self.assertEqual(self.open("Calculator", [sums], [{2}]), 0)  # it was in front already
        self.assertEqual(self.open("Calculator", [("Rechner", 2, "Calculator.app")], [{2}]), 0)
        self.assertEqual(self.open("Something else", [mail], [{1}]), 80)  # never came: go on after 8 s


class Buttons(unittest.TestCase):
    """One question to the app for each element. What an element doesn't have comes back as an object with an error."""

    def access(self, tree, together=True):
        self.asked = 0
        missing = object()

        def one(ref, name, _):
            self.asked += 1
            return (0, tree[ref][name]) if name in tree[ref] else (-25212, None)

        def many(ref, names, *_):
            self.asked += 1
            return (0, [tree[ref].get(n, missing) for n in names]) if together else (-25208, None)

        def value(v, kind, _):
            if v is missing or v is None:
                raise TypeError(v)
            return True, v
        ax = types.SimpleNamespace(
            AXUIElementCopyAttributeValue=one, AXUIElementCopyMultipleAttributeValues=many, AXValueGetValue=value,
            AXUIElementCreateSystemWide=lambda: "system", AXUIElementCreateApplication=lambda pid: "app",
            AXUIElementSetMessagingTimeout=lambda *_: 0, AXUIElementSetAttributeValue=lambda *what: self.told.append(what) or -25205, kAXValueCGPointType=1, kAXValueCGSizeType=2)
        with mock.patch.dict("sys.modules", ApplicationServices=ax):
            return access.MacAccess()

    def test_the_same_list_either_way(self):
        at = lambda x: {"AXPosition": types.SimpleNamespace(x=x, y=5), "AXSize": types.SimpleNamespace(width=30, height=20)}
        tree = {"app": {"AXFocusedWindow": "w"}, "w": {"AXRole": "AXWindow", "AXChildren": ["a", "b", "c", "d", "e"]},
                "a": {"AXRole": "AXButton", "AXTitle": "Save", "AXEnabled": True, **at(10)},
                "b": {"AXRole": "AXButton", "AXDescription": "Bold", "AXEnabled": False, **at(50)},
                "c": {"AXRole": "AXTextField", "AXValue": "hello", **at(90)},
                "d": {"AXRole": "AXTextField", "AXSubrole": "AXSecureTextField", "AXTitle": "Password", **at(130)},
                "e": {"AXRole": "AXButton", "AXDescription": "Close", **at(170)}}
        found = []
        for together in (True, False):
            self.told = []
            mac = self.access(tree, together)
            found.append([(e.role, e.name, e.rect, e.has_text) for e in mac.elements((1, 2))])
            self.assertEqual(self.asked <= 8, together)  # the app and its window, then one for each of the six
            self.assertEqual(self.told, [("app", "AXManualAccessibility", True)])  # or Discord offers nothing but its toolbar
        self.assertEqual(found[0], [("button", "Save", (10, 5, 40, 25), False), ("field", "", (90, 5, 120, 25), True),
                                    ("button", "Close", (170, 5, 200, 25), False)])
        self.assertEqual(found[0], found[1])


class OnAPage(Buttons):
    """What GitHub's Macs showed: Chrome says yes to a press and does nothing, Safari says yes to a new text and keeps the old."""

    def setUp(self):
        self.tree, self.keys, self.told = {}, [], []
        self.focus = True
        quartz = types.SimpleNamespace(
            CGEventCreateKeyboardEvent=lambda _, code, down: {"code": code, "down": down},
            CGEventSetFlags=lambda event, flags: event.update(flags=flags),
            CGEventKeyboardSetUnicodeString=lambda event, size, text: event.update(text=text),
            CGEventPostToPid=self.post)
        for patch in (mock.patch.dict("sys.modules", Quartz=quartz), mock.patch.object(access.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    test_the_same_list_either_way = None

    def post(self, pid, event):
        if event["down"]:
            self.keys.append((pid, event["code"], event.get("flags"), event.get("text", "")))
            if event.get("text"):
                self.tree["x"]["AXValue"] = "".join(k[3] for k in self.keys)

    def on(self, role, keeps=False, **about):
        self.tree["x"] = about
        mac = self.access(self.tree)

        def put(ref, name, value):
            if name == "AXFocused":
                self.tree[ref][name] = self.focus
            elif not keeps:
                self.tree[ref][name] = value
            return 0
        mac.ax.AXUIElementSetAttributeValue = put
        mac.ax.AXUIElementPerformAction = lambda ref, action: self.told.append(action) or 0
        mac.a = 12  # a French keyboard, where the American place of the A is the Q
        return mac, access.Element(role, "Cheapest", (0, 0, 9, 9), (70, 1), ref="x")

    def test_a_button_in_chrome_gets_a_key(self):
        for role, code in (("button", 49), ("checkbox", 49), ("link", 36)):
            self.keys = []
            mac, el = self.on(role, ChromeAXNodeId=4)
            self.assertTrue(mac.press(el))
            self.assertEqual([k[:2] for k in self.keys], [(70, code)])
        self.assertEqual(self.told, [])

    def test_a_key_never_lands_elsewhere(self):
        self.focus = False
        mac, el = self.on("button", ChromeAXNodeId=4)
        self.assertFalse(mac.press(el))
        mac, el = self.on("field", keeps=True, AXValue="Pune")
        self.assertFalse(mac.fill(el, "Goa"))
        self.assertEqual(self.keys, [])

    def test_other_apps_are_pressed_by_name(self):
        mac, el = self.on("button")
        self.assertTrue(mac.press(el))
        self.assertEqual((self.told, self.keys), (["AXPress"], []))

    def test_a_field_that_keeps_its_old_text_is_typed_in(self):
        mac, el = self.on("field", keeps=True, AXValue="Pune")
        self.assertTrue(mac.fill(el, "New Delhi, India"))
        self.assertEqual(self.keys[0], (70, 12, 1 << 20, ""))
        self.assertEqual("".join(k[3] for k in self.keys), "New Delhi, India")
        self.keys = []
        mac, el = self.on("field", keeps=True, AXValue="")
        self.assertFalse(mac.fill(el, "one\ntwo"))  # Return would send it
        mac, el = self.on("field", AXValue="Pune")
        self.assertTrue(mac.fill(el, "Goa"))
        self.assertEqual(self.keys, [])


class Mouse(unittest.TestCase):
    def test_moving_the_mouse_during_a_wait_stops_the_next_step(self):
        at, did = [100, 100], []

        def run(cmd, *_):
            did.append(cmd.name)
            if cmd.name == "wait":
                at[0] += 200
        c = mock.Mock(expected_pointer=None, settings={"blocked": "", "browser": ""})
        c.desk = mock.Mock(background=False, run=run, pointer=lambda: tuple(at), rest=lambda: tuple(at))
        guarded = app.Guarded(c)
        for name in ("press", "wait", "press"):
            guarded.run(Command(name, ["a"]), 1, 1)
        self.assertEqual(did, ["press", "wait"])
        c.stop_flag.set.assert_called_once()

    def test_macos_that_still_gives_the_old_place_after_a_click_is_not_the_person(self):
        """GitHub's Mac did that for 138 ms as Calculator opened, and Deepdive stopped by itself after pressing 7."""
        for places, stopped in (([(9, 9)] * 3 + [(300, 200)], False), ([(9, 9)] * 3 + [(700, 200)], True)):
            seen, did = iter(places), []
            desk = desktop.Base.__new__(desktop.Base)
            desk.background, desk.last = False, None

            def pointer():
                desk.last = next(seen, desk.last)
                return desk.last

            def run(cmd, *_):
                did.append(cmd.name)
                if cmd.name == "click":
                    desk.put = (300, 200)
            desk.pointer, desk.run = pointer, run
            c = mock.Mock(expected_pointer=None, settings={"blocked": "", "browser": ""}, desk=desk)
            guarded = app.Guarded(c)
            with mock.patch.object(desktop.time, "monotonic", side_effect=iter(range(0, 1000)).__next__), \
                    mock.patch.object(desk, "rest", lambda: desktop.Base.rest(desk, 20)), mock.patch.object(desktop.time, "sleep"):
                for name in ("click", "type"):
                    guarded.run(Command(name, ["a"]), 1, 1)
            self.assertEqual((did, c.stop_flag.set.called), (["click"] if stopped else ["click", "type"], stopped))

    def test_letters_come_from_this_macs_own_keyboard(self):
        mac = desktop.Mac.__new__(desktop.Mac)
        sent = []
        mac.cg = types.SimpleNamespace(CGEventCreateKeyboardEvent=lambda _, code, down: sent.append((code, down)), CGEventSetFlags=lambda *a: None)
        mac._post = lambda event: None
        with mock.patch.object(desktop.time, "sleep"):
            mac.keys = {**desktop.MAC_KEYS, "a": 12}  # a French one
            mac.press(["cmd", "a"])
        self.assertEqual([code for code, down in sent if down], [55, 12])


if __name__ == "__main__":
    unittest.main()
