"""Sharing one app, named elements and background work."""
import io
import threading
import unittest

from PIL import Image

from deepdive import core, desktop, privacy
from deepdive.access import Element
from deepdive.core import Command
from tests.test_core import FakeDesktop, FakeUI, Scripted


class FakeAccess:
    def __init__(self):
        self.did = []

    def current(self, el):
        return el.rect

    def press(self, el):
        self.did.append(("press", el.name))
        return True

    def fill(self, el, text):
        self.did.append(("fill", el.name, text))
        return True


class TwoApps(desktop.Base):
    """Excel is partly covered by Chat."""

    def __init__(self):
        self.access, self.clicks = FakeAccess(), []

    def screen_size(self):
        return 200, 100

    def windows(self):
        return [("Chat", "chat", (50, 0, 100, 100), 2), ("Book1", "EXCEL", (0, 0, 100, 100), 1)]

    def window_image(self, window):
        l, t, r, b = window[2]
        return Image.new("RGB", (r - l, b - t), "red" if window[1] == "chat" else "white")

    def describe(self, window):
        return next((w[:2] for w in self.windows() if w[3] == window), ("", ""))

    def front_window(self):
        return "Chat", "chat"

    def app_at(self, x, y):
        return next((w[1] for w in self.windows() if w[2][0] <= x < w[2][2]), "")

    def owns(self, window, x, y):
        return self.describe(window)[1] == self.app_at(x, y)

    def focus(self, window):
        pass

    def click(self, x, y, **_):
        self.clicks.append((x, y))


class ScopeTests(unittest.TestCase):
    def test_only_the_shared_app_is_in_the_picture(self):
        desk = TwoApps()
        desk.aim("excel", False, 2)
        self.assertEqual(desk.target, 1)
        png, _, _ = desk.capture()
        colours = {c for _, c in Image.open(io.BytesIO(png)).getcolors(1 << 16)}
        reddish = [c for c in colours if c[0] - max(c[1], c[2]) > 60]
        self.assertEqual(reddish, [])  # no red: Chat is not in it (JPEG blurs edges, so not exact colours)

    def test_nothing_outside_the_shared_app_can_be_touched(self):
        desk = TwoApps()
        desk.aim("excel", False, 2)
        desk.run(Command("click", [10, 10, "Cell"]), 200, 100)
        self.assertEqual(desk.clicks, [(10, 10)])
        for cmd in (Command("click", [75, 10, "Chat"]), Command("type", ["hi"]),
                    Command("press", ["win"]), Command("launch", ["paint"]),
                    Command("open", ["https://a.b"])):
            with self.assertRaisesRegex(RuntimeError, "only"):
                desk.run(cmd, 200, 100)

    def test_a_blocked_app_cannot_be_shared(self):
        desk = TwoApps()
        desk.blocked = privacy.terms("excel")
        with self.assertRaises(RuntimeError):
            desk.aim("excel", False, None)

    def test_background_uses_names_and_never_the_mouse(self):
        desk = TwoApps()
        desk.aim("", True, 1)  # the app the user was last in
        self.assertEqual(desk.only, "EXCEL")
        button = Element("button", "Sum", (60, 0, 80, 20), 1)  # covered by Chat, still fine
        desk.press_element(button)
        desk.fill_element(button, "42")
        self.assertEqual(desk.access.did, [("press", "Sum"), ("fill", "Sum", "42")])
        with self.assertRaisesRegex(RuntimeError, "background"):
            desk.run(Command("click", [10, 10, "x"]), 200, 100)
        self.assertEqual(desk.clicks, [])

    def test_background_can_open_things_from_an_empty_desktop(self):
        """With nothing to work in, "open Chrome" said "Click the app you want me to work in", again and again."""
        for target, blocked in ((None, ""), (99, ""), (1, "excel")):  # none yet, one that closed or is minimised, blocked
            desk = TwoApps()
            desk.blocked, desk.at_front, opened = privacy.terms(blocked), target, []
            desk.front, desk.picture = lambda: desk.at_front, lambda: Image.new("RGB", (200, 100), "white")

            def opening(name):
                opened.append(name)
                desk.at_front = 2
            desk.launch = opening
            desk.aim("", True, target)
            self.assertEqual((desk.only, desk.target), ("", None))
            desk.capture()
            self.assertEqual(desk.hidden, ["excel"] if blocked else [])
            with self.assertRaisesRegex(RuntimeError, "Click the app"):
                desk.run(Command("scroll", [10, 10, 3]), 200, 100)
            desk.run(Command("launch", ["chat"]), 200, 100)
            self.assertEqual((opened, desk.only, desk.target), (["chat"], "chat", 2))

    def test_background_opens_things_and_goes_on_there(self):
        desk = TwoApps()
        desk.at_front, opened = 1, []
        desk.front = lambda: desk.at_front

        def opening(*what):
            opened.append(what[0])
            desk.at_front = 2
        desk.launch = desk.open_url = opening
        for cmd in (Command("launch", ["chat"]), Command("open", ["https://a.b"])):
            desk.at_front = 1
            desk.aim("", True, 1)
            desk.run(cmd, 200, 100)
            self.assertEqual((desk.only, desk.target, desk.background), ("chat", 2, True))
        self.assertEqual(opened, ["chat", "https://a.b"])
        desk.aim("excel", True, 1)  # sharing one app still keeps it there
        with self.assertRaisesRegex(RuntimeError, "only working"):
            desk.run(Command("launch", ["chat"]), 200, 100)
        desk.blocked = privacy.terms("chat")
        desk.aim("", True, 1)
        with self.assertRaisesRegex(RuntimeError, "block list"):
            desk.run(Command("launch", ["chat"]), 200, 100)

    def test_a_covered_button_is_pressed_by_name_and_never_clicked_through_another_app(self):
        desk, button = TwoApps(), Element("button", "Sum", (60, 0, 80, 20), 1)
        desk.press_element(button)
        desk.fill_element(button, "42")
        self.assertEqual((desk.access.did, desk.clicks), ([("press", "Sum"), ("fill", "Sum", "42")], []))
        desk.access.press = desk.access.fill = lambda *_: False  # an app that doesn't take that
        for act in (lambda: desk.press_element(button), lambda: desk.fill_element(button, "42")):
            with self.assertRaisesRegex(core.Missed, "covers"):
                act()
        self.assertEqual(desk.clicks, [])


class NamedElementTests(unittest.TestCase):
    def agent(self, reply, ui, live=True, mode="do", real=""):
        desk = FakeDesktop()
        listed = [Element("button", "Bold", (0, 0, 10, 10), 1, at=(5, 5)),
                  Element("button", "Delete all", (0, 0, 10, 10), 1, at=(50, 5)),
                  Element("field", "Title", (0, 0, 10, 10), 1, has_text=True, at=(90, 5))]
        desk.elements = lambda w, h: listed
        desk.name_at = lambda x, y, w, h: real
        desk.press_element = lambda el: desk.ran.append(el.name)
        desk.fill_element = lambda el, text: desk.ran.append((el.name, text))
        model = Scripted(reply + "done\n")
        return core.Agent(desk, model, ui, threading.Event(), mode, live, False,
                          instructions="use Outlook for email"), desk, model

    def test_parse(self):
        self.assertEqual(core.parse("click #12"), Command("tap", [12]))
        self.assertEqual(core.parse('fill #3 "a b"'), Command("fill", [3, "a b"]))
        self.assertEqual(core.parse('point #3 "here"'), Command("show", [3, "here"]))
        self.assertEqual(core.parse('arrow 1 2 3 4 "drag"').args, [1, 2, 3, 4, "drag"])
        for bad in ("fill #3", "click #x", 'click #3 "Safe name"', "fill 3 4"):
            self.assertIsNone(core.parse(bad), bad)

    def test_names_reach_the_model_and_the_right_button_is_pressed(self):
        agent, desk, model = self.agent("click #1\n", FakeUI())
        agent.run("make it bold")
        self.assertIn('#1 button "Bold" at 5,5', model.asked[0])
        self.assertIn("use Outlook for email", model.asked[0])
        self.assertEqual(desk.ran, ["Bold"])

    def test_risk_comes_from_the_real_name(self):
        for reply in ("click #2\n", 'fill #3 "x"\n'):
            agent, desk, _ = self.agent(reply, FakeUI(allow=False))
            agent.run("go")
            self.assertEqual(desk.ran, [], reply)
        agent, desk, _ = self.agent('click 5 5 "Harmless"\n', FakeUI(allow=False), real="Send")
        agent.run("go")
        self.assertEqual(desk.ran, [])

    def test_teach_can_draw_but_not_press(self):
        ui = FakeUI()
        drawn = []
        ui.draw = lambda *a: drawn.append(a[:3])
        agent, desk, _ = self.agent('circle 9 9 4 "this"\narrow 1 2 3 4\npoint #1\nclick #1\n', ui, mode="teach")
        agent.run("teach me")
        self.assertEqual(drawn, [("circle", [9, 9, 4], "this"), ("arrow", [1, 2, 3, 4], "")])
        self.assertEqual(ui.points, [(5, 5, "Bold")])
        self.assertEqual(desk.ran, [])


if __name__ == "__main__":
    unittest.main()
