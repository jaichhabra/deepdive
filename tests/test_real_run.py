"""What went wrong when the real app was given a list of requests on a real computer, 31 December 2026."""
import pathlib
import subprocess
import sys
import threading
import types
import unittest
from unittest import mock

from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from deepdive import access, core, desktop, models  # noqa: E402
from deepdive.access import Element  # noqa: E402
from deepdive.core import Command  # noqa: E402
from tests.test_core import Scripted, agent  # noqa: E402
from tests.test_scope import TwoApps  # noqa: E402

TIMEOUT, REFUSED = -2146233083, -2147220991


def says_no(number):
    if access.COMError is OSError:  # a Mac
        return OSError(number, "no")
    return access.COMError(number, None, (None, None, None, 0, None))


class AnAppThatSaysNo(unittest.TestCase):
    """The person saw "(-2146233083, None, (None, None, None, 0, None))" and the request was over."""

    def setUp(self):
        self.service = access.WindowsAccess()
        names = ("Toggle", "Invoke", "SelectionItem", "ExpandCollapse", "LegacyIAccessible", "Value", "Scroll")
        self.uia = mock.MagicMock()
        self.service._uia = lambda: (self.uia, types.SimpleNamespace(**{f"IUIAutomation{n}Pattern": n for n in names}))
        self.button = Element("button", "Search", (0, 0, 9, 9), 1, ref=mock.MagicMock(CurrentName="Search"))

    def pattern(self, **does):
        self.button.ref.GetCurrentPattern.return_value.QueryInterface.return_value = mock.MagicMock(CurrentIsReadOnly=False, **does)

    def test_a_refusal_is_a_miss_so_another_way_is_tried(self):
        self.pattern(**{"Toggle.side_effect": says_no(REFUSED), "SetValue.side_effect": says_no(REFUSED)})
        for step in (lambda: self.service.press(self.button), lambda: self.service.fill(self.button, "x")):
            with self.assertRaises(core.Missed):
                step()

    def test_a_button_that_is_gone_or_a_window_that_does_not_answer(self):
        self.button.ref.GetCurrentPattern.side_effect = self.uia.ElementFromHandle.side_effect = says_no(REFUSED)
        type(self.button.ref).CurrentIsEnabled = mock.PropertyMock(side_effect=says_no(REFUSED))
        for step in (lambda: self.service.press(self.button), lambda: self.service.scroll(1, 3),
                     lambda: self.service.current(self.button)):
            with self.assertRaises(core.Missed) as said:
                step()
            self.assertNotIn("-2147", str(said.exception))

    def test_a_button_whose_dialog_stays_open_was_pressed(self):
        self.pattern(**{"Toggle.side_effect": says_no(TIMEOUT)})
        self.assertTrue(self.service.press(self.button))

    def test_a_number_is_never_all_the_person_gets(self):
        for error in (says_no(TIMEOUT), OSError("[WinError -2147417850] Cannot change thread mode after it is set")):
            self.assertRegex(models.explain(error, "Gemini"), r"^Something on this computer didn't answer")


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class OpeningAppsAfterReadingTheScreen(unittest.TestCase):
    def test_a_model_can_open_an_app(self):
        """Reading the buttons sets a thread up in one way, and opening an app wanted another. From the second request on,
        every app a model tried to open ended in "Cannot change thread mode"."""
        import comtypes  # noqa: F401  the first request did this, and got away with it
        desk, started, wrong = desktop.Windows(), [], []
        desk.windows = lambda: [("Calculator", "CalculatorApp", (0, 0, 9, 9), 1)]
        desk.front_window, desk.focus = lambda: ("Calculator", "CalculatorApp"), lambda w: None

        def work():
            try:
                desk.access._uia()
                desk.launch("calculator")
                desk.launch("the calculator app")
            except Exception as e:
                wrong.append(repr(e))
        with mock.patch("os.startfile", started.append), mock.patch("time.sleep"):
            thread = threading.Thread(target=work)
            thread.start()
            thread.join(60)
        self.assertEqual((wrong, len(started)), ([], 2))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class AnAppThatStartsSlowly(unittest.TestCase):
    def test_no_window_is_not_reported_as_done(self):
        """Paint took longer than eight seconds on a cold computer. The person got a tick and no Paint."""
        for appears, fine in ((60, True), (10 ** 6, False)):
            desk, looks = desktop.Windows(), []

            def windows():
                looks.append(1)
                return [("Untitled - Paint", "mspaint", (0, 0, 9, 9), 5)] if len(looks) > appears else []
            desk.windows, desk.front_window, desk.focus = windows, lambda: ("", ""), lambda w: None
            with mock.patch("os.startfile"), mock.patch("time.sleep"), mock.patch.object(desktop, "best_app", lambda *_: ("Paint", "x")):
                if fine:
                    desk.launch("paint")
                else:
                    with self.assertRaisesRegex(core.Missed, "Paint is starting"):
                        desk.launch("paint")


class OnlyToOpenSomething(unittest.TestCase):
    def test_its_website_is_enough(self):
        """Asked to open Discord, which wasn't installed, it opened the website and then clicked around in it."""
        a, desk, ui = agent(Scripted('open "https://discord.com/app"\nclick 1 1 "Open Discord in your browser"\n', "click 1 1\n"), live=True)
        ran = desk.run

        def run(cmd, *more):
            ran(cmd, *more)
            if cmd.name == "launch":
                raise core.NoApp("I could not find an app called Discord.")
        desk.run = run
        a.run("open discord")
        self.assertEqual([line.split()[0] for line in desk.ran], ["launch", "open"])
        self.assertIn("isn't installed here", " ".join(a.said))


class Browser(TwoApps):
    """A browser with its "Restore pages?" on top, which is a window of its own."""

    def __init__(self):
        super().__init__()
        self.access.elements = lambda window: [Element("button", {7: "Restore", 1: "Cheapest"}[window], (10, 10, 30, 20), window)]

    def windows(self):
        return [("Restore pages?", "chrome", (60, 0, 100, 30), 7), ("Flights", "chrome", (0, 0, 200, 100), 1)]

    def whole(self, window):
        return 1 if window == 7 else window


class ItsPopup(unittest.TestCase):
    def test_the_popup_is_not_taken_for_the_browser(self):
        for at_front in (1, 7):
            desk = Browser()
            desk.aim("", True, at_front)
            self.assertEqual((desk.only, desk.target), ("chrome", 1))
            self.assertEqual([el.name for el in desk.elements(200, 100)], ["Restore", "Cheapest"])

    def test_a_window_that_does_not_answer_hides_nothing_else(self):
        desk, page = Browser(), Element("button", "Cheapest", (10, 10, 30, 20), 1)
        desk.access.elements = lambda window: [page] if window == 1 else (_ for _ in ()).throw(says_no(REFUSED))
        desk.aim("", True, 1)
        self.assertEqual(desk.elements(200, 100), [page])

    def test_the_other_window_of_an_app_takes_over(self):
        desk = Browser()
        desk.aim("", True, 1)
        desk.target = 99  # it was closed
        desk.capture()
        self.assertEqual(desk.target, 1)


class APageThatIsNotThereYet(unittest.TestCase):
    def test_an_empty_window_is_waited_for_after_opening_a_page(self):
        page = Image.new("RGB", (200, 100), "white")
        ImageDraw.Draw(page).rectangle((40, 50, 120, 60), fill="black")
        blank = Image.new("RGB", (200, 100), (56, 59, 60))
        ImageDraw.Draw(blank).rectangle((0, 98, 200, 100), fill="black")  # the edge of a full-size window
        for opened, looks in ((True, 5), (False, 3)):  # an empty document that was not just opened is no reason to wait
            desk, seen = Browser(), []
            desk.aim("", True, 1)
            desk.opening = opened
            desk.look_at = lambda window: seen.append(window) or (blank if len(seen) < 14 else page)
            clock = iter(range(0, 1000))
            with mock.patch("time.monotonic", lambda: next(clock) / 10):
                desk.settle(mock.Mock(is_set=lambda: False, wait=lambda s: None))
            self.assertEqual(len(seen) >= 14, opened, len(seen))
            self.assertFalse(desk.opening)

    def test_a_window_that_closes_while_it_is_waited_for(self):
        desk = Browser()
        desk.aim("", True, 1)
        desk.windows = lambda: []
        self.assertFalse(desk.empty())

    def test_the_empty_desktop_is_not_what_was_opened(self):
        """Its own window made way after Allow, the desktop was in front for a moment, and it took that for the browser."""
        desk = Browser()
        fronts = [9, 9, 0, 0, 0, 1]  # Deepdive, then the desktop, then the browser
        desk.windows = lambda: [("Deepdive", "Deepdive", (0, 0, 50, 90), 9), ("Program Manager", "explorer", (0, 0, 200, 100), 0),
                                ("Flights", "chrome", (0, 0, 200, 100), 1)]
        desk.front = lambda: fronts.pop(0) if len(fronts) > 1 else fronts[0]
        desk.is_shell = lambda window: window == 0
        desk.open_url = lambda *_: None
        desk.aim("", True, None)
        with mock.patch("time.sleep"):
            desk.run(Command("open", ["https://a.b"]), 200, 100)
        self.assertEqual((desk.only, desk.target, desk.opening), ("chrome", 1, True))

    def test_the_same_page_is_not_opened_twice(self):
        a, desk, ui = agent(Scripted('open "https://a.b/?q=x y"\n', 'open "https://a.b/?q=x%20y"\n', 'scroll 1 1 3\n',
                                     'open "https://a.b/?q=x+y"\n', 'click 1 1 "Next"\n', 'open "https://a.b/?q=x y"\n', "done\n"), live=True)
        a.run("find it")
        self.assertEqual([line.split()[0] for line in desk.ran], ["open", "scroll", "click", "open"])


class RoundInCircles(unittest.TestCase):
    def test_going_back_is_fine_but_not_for_ever(self):
        """Asked for the weight of a whale's heart, it went from the article to the search and back until time was up."""
        there, back = 'open "https://a.b/whale"\n', 'open "https://a.b/search"\n'
        a, desk, ui = agent(Scripted(there, back, there, back, there, "scroll 1 1 5\n", "done\n"), live=True)
        a.run("how heavy is its heart")
        self.assertEqual([line.split()[0] for line in desk.ran], ["open"] * 4 + ["scroll"])


class StillFetching(unittest.TestCase):
    def test_prices_are_read_once_they_are_all_there(self):
        """It named three flights as the cheapest while the page said "Checking prices", and the cheapest came later."""
        for busy, looks in ((3, 4), (99, 11)):
            model = Scripted('open "https://a.b/flights"\n', 'done "The cheapest is 15,039."\n')
            a, desk, ui = agent(model, live=True)
            names = iter(["Search"] + ["Cheapest from Fetching results 15388 Indian rupees"] * busy + ["Cheapest from 15039"] * 9)
            seen = []

            def elements(width, height):
                seen.append(next(names))
                return [Element("tab", seen[-1], (0, 0, 9, 9), 1)]
            desk.elements = elements
            with mock.patch.object(a.stop, "wait", lambda *_: False):
                a.run("find the cheapest flight")
            self.assertEqual(len(seen) - 1, looks)  # and not for ever
            self.assertEqual(a.said, ["The cheapest is 15,039."])
        self.assertFalse(core.FETCHING.search("Fetching data in React"))


class TheCheapest(unittest.TestCase):
    ROWS = [("tab", "Cheapest from 15039 Indian rupees"), ("link", "From 15039 Indian rupees round trip total"),
            ("item", "5:10 PM IndiGo Nonstop₹15,388round trip"), ("link", "From 15388 Indian rupees round trip total"),
            ("link", "From 16253 Indian rupees round trip total"), ("link", "From 15299 Indian rupees. 1 stop"), ("button", "Buy for ₹1")]

    def rows(self):
        return [Element(role, name, (0, 0, 9, 9), 1, at=(5, 50 if "15388" in name or "15,388" in name else i))
                for i, (role, name) in enumerate(self.ROWS)]

    def test_the_lowest_come_first_whatever_the_page_puts_first(self):
        self.assertEqual(core.cheapest("tell me the three cheapest", self.rows()),
                         "Prices among these elements, lowest first: 15039 (#2), 15299 (#6), 15388 (#4), 16253 (#5)\n")

    def test_a_tab_that_promises_less_is_opened_first(self):
        rows = [r for r in self.rows() if "15039" not in r.name or r.role == "tab"]
        self.assertIn("a lower price, 15039, less than every price listed here: click #1 now", core.cheapest("the cheapest", rows))
        model = Scripted('click #1\nsay "It is 15,299."\ndone\n', 'done "It is 15,039."\n')
        a, desk, _ = agent(model, live=True)
        views = iter([rows, self.rows()])
        desk.elements, desk.press_element = lambda *_: next(views), lambda el: desk.ran.append(str(el))
        a.run("find the cheapest flight")
        self.assertEqual((desk.ran, a.said), (['tab "Cheapest from 15039 Indian rupees"'], ["It is 15,039."]))

    def test_only_for_a_request_about_price(self):
        self.assertEqual(core.cheapest("find flights to Goa", self.rows()), "")
        self.assertEqual(core.cheapest("the cheapest", self.rows()[:3]), "")

    def test_prices_as_shops_write_them(self):
        for text, price in (("Rs. 1,299.00 only", "1,299.00"), ("$49.99", "49.99"), ("€ 1.299,00", None), ("Room 12", None)):
            m = core.PRICE.search(text)
            self.assertEqual(m and (m[1] or m[2]), price)


class NeverArrived(unittest.TestCase):
    def test_a_page_that_stays_empty_may_be_opened_again(self):
        """A map stayed white for 40 seconds, and "that page is open already" was all it heard."""
        for blank, opened in ((True, 2), (False, 1)):
            a, desk, _ = agent(Scripted('open "https://a.b/map"\n', 'open "https://a.b/map"\n', "done\n"), live=True)
            desk.empty = lambda: blank
            a.run("show the map")
            self.assertEqual(len(desk.ran), opened)


class Twice(unittest.TestCase):
    def test_the_answer_is_said_once(self):
        a, _, ui = agent(Scripted('say "It weighs 180 kg."\ndone "It weighs 180 kg"\n'), live=True)
        a.run("how heavy is it")
        self.assertEqual(a.said, ["It weighs 180 kg."])


class AMacThatAsksFirst(unittest.TestCase):
    def test_its_question_is_passed_on(self):
        """The first time a downloaded app opens, macOS asks the person. Deepdive waited behind that without a word."""
        mac = desktop.Mac.__new__(desktop.Mac)
        mac.front = lambda: 1
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("open", 12)):
            for step in (lambda: mac.launch("Discord"), lambda: mac.opened("Google Chrome", "-a", "Google Chrome", "https://a.b")):
                with self.assertRaisesRegex(RuntimeError, "(Discord|Google Chrome) hasn't opened yet. If your Mac is asking") as said:
                    step()
                self.assertNotIsInstance(said.exception, core.Missed)  # opening its website instead would hide the question


if __name__ == "__main__":
    unittest.main()
