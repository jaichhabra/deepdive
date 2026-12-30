"""Instant shortcuts, notes for one app, waiting for a still screen, and "Allow the rest"."""
import pathlib
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from deepdive import app, core, desktop
from tests.test_tasks import Screen


class Shortcuts(unittest.TestCase):
    def test_keys_follow_the_computer(self):
        self.assertEqual(str(core.instant("next tab", 100, 100)[0]), 'press "ctrl+tab"')
        self.assertEqual(str(core.instant("Go back.", 100, 100)[0]), 'press "alt+left"')
        self.assertEqual(str(core.instant("go back", 100, 100, mac=True)[0]), 'press "cmd+left"')
        self.assertEqual(str(core.instant("please zoom in", 100, 100, mac=True)[0]), 'press "cmd+="')
        self.assertEqual(core.instant("go back to the email and reply", 100, 100), [])

    def test_again_and_a_little_more_repeat_a_recent_scroll(self):
        self.assertEqual(core.instant("scroll down a lot", 100, 100, now=0)[0].args, [50, 50, 12])
        self.assertEqual(core.instant("again", 100, 100, now=5)[0].args, [50, 50, 12])
        self.assertEqual(core.instant("a little more", 100, 100, now=6)[0].args, [50, 50, 6])
        self.assertEqual(core.instant("again", 100, 100, now=60), [])  # too long ago: that's a new request
        self.assertEqual(core.instant("scroll up 3", 100, 100, now=61)[0].args, [50, 50, -3])
        self.assertEqual(core.instant("scroll to the top", 100, 100, now=62)[0].args, [50, 50, -100])


class AppNotes(unittest.TestCase):
    def test_a_note_is_only_sent_while_its_app_is_in_use(self):
        m = core.Memory()
        self.assertIn("Spotify", m.command("remember for Spotify: always use the desktop app"))
        m.command("remember my name is Jai")
        self.assertIn("desktop app", m.context("Spotify"))
        self.assertIn("Jai", m.context("chrome"))
        self.assertNotIn("desktop app", m.context("chrome"))
        self.assertNotIn("desktop app", m.context(""))
        m.command("remember in Google Chrome: use my work profile")
        self.assertIn("work profile", m.context("chrome.exe"))


class Settle(unittest.TestCase):
    def test_waits_while_the_screen_changes_and_not_much_longer(self):
        class Busy(desktop.Base):
            def __init__(self, changes):
                self.left = changes

            def glance(self):
                self.left -= 1
                return Image.new("L", (192, 108), 255 if self.left > 0 and self.left % 2 else 0)

        stop = threading.Event()
        start = time.monotonic()
        Busy(0).settle(stop)
        quick = time.monotonic() - start
        self.assertLess(quick, 0.8)
        start = time.monotonic()
        Busy(8).settle(stop)
        self.assertGreater(time.monotonic() - start, quick + 0.5)
        start = time.monotonic()
        Busy(10 ** 6).settle(stop, longest=1.0)  # a video never settles
        self.assertLess(time.monotonic() - start, 1.5)


class AllowTheRest(unittest.TestCase):
    def test_ordinary_steps_stop_asking_but_risky_ones_still_do(self):
        shown, screen = [], Screen()
        c = app.Controller(screen, lambda kind, *a: shown.append((kind, a)), mock.Mock(),
                           home=pathlib.Path(tempfile.mkdtemp()))
        c.settings.update(mode="do", live=True, ask=True)
        replies = ['click 100 100 "Search box"\n', 'press ctrl+l\nclick 300 200 "Cheapest"\n',
                   'type "flights\\n"\nclick 300 300 "Buy now"\n', 'done "ok"\n']
        c._model = lambda: mock.Mock(grid=0, stream=lambda *_: iter([replies.pop(0)]))
        c.run("find flights")
        asked, end = [], time.monotonic() + 20
        while c.busy() and time.monotonic() < end:
            if c.approval and len(asked) < len([s for s in shown if s[0] == "confirm" and s[1][0]]):
                value = [s for s in shown if s[0] == "confirm" and s[1][0]][-1][1][0]
                asked.append(value)
                time.sleep(0.05)
                c.answer("rest" if len(asked) == 1 else True)
            time.sleep(0.02)
        self.assertFalse(c.busy())
        self.assertEqual(screen.ran, ["click", "press", "click", "type", "click"])
        self.assertEqual(len(asked), 2, asked)  # the first click, then only buying: Enter no longer asks
        self.assertTrue(asked[0]["routine"])
        self.assertFalse(asked[1]["routine"])
        core._last_scroll.clear()  # "again" would repeat a scroll from the test before
        c.run("again")  # a new request asks again
        while c.busy():
            time.sleep(0.02)
        self.assertFalse(c.trusted)


class CallPermission(unittest.TestCase):
    def controller(self):
        shown = []
        c = app.Controller(Screen(), lambda kind, *a: shown.append((kind, a)), mock.Mock(),
                           home=pathlib.Path(tempfile.mkdtemp()))
        c.settings.update(mode="do", live=True, ask=True)
        return c, shown

    def ask(self, c, cmd, why, answer=False):
        result = []
        t = threading.Thread(target=lambda: result.append(c.approve(core.parse(cmd), why)))
        t.start()
        end = time.monotonic() + 3
        while not c.approval and t.is_alive() and time.monotonic() < end:
            time.sleep(0.01)
        asked = bool(c.approval)
        if asked:
            c.answer(answer)
        t.join(3)
        return asked, result[0]

    def test_a_call_with_the_switch_on_stops_asking_except_for_serious_steps(self):
        c, _ = self.controller()
        c.talk = object()  # a live call is open
        self.assertEqual(self.ask(c, 'open "https://www.youtube.com"', "opens a web address"), (False, True))
        self.assertEqual(self.ask(c, "press enter", "presses enter"), (False, True))
        self.assertEqual(self.ask(c, 'launch "Chrome"', "opens Chrome"), (False, True))
        self.assertEqual(self.ask(c, 'click 5 5 "Buy now"', 'clicks "Buy now"'), (True, False))
        c.settings["call_trust"] = False  # one by one again
        self.assertEqual(self.ask(c, "press enter", "presses enter", True), (True, True))
        c.talk = None
        c.settings["call_trust"] = True
        self.assertEqual(self.ask(c, "press enter", "presses enter"), (True, False))  # only during a call

    def test_serious_steps(self):
        for why in ('clicks "Send"', 'presses "Place order"', 'clicks "Sign in"', 'clicks "Delete chat"'):
            self.assertTrue(core.serious(why), why)
        for why in (None, "presses enter", "opens a web address", 'clicks "Search"', "presses delete"):
            self.assertFalse(core.serious(why), why)


class Browser(unittest.TestCase):
    def test_the_named_browser_is_kept(self):
        c = app.Controller(Screen(), lambda *a: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        c.notice("open youtube in Google Chrome")
        self.assertEqual(c.settings["browser"], "chrome")
        c.notice("play something")
        self.assertEqual(c.settings["browser"], "chrome")

    def test_open_takes_a_browser(self):
        self.assertEqual(core.parse('open "https://a.com" "edge"').args, ["https://a.com", "edge"])
        self.assertIsNone(core.parse('open "notes.txt" "edge"'))

    @unittest.skipIf(desktop.MAC, "Windows")
    def test_open_uses_it_and_falls_back_to_the_default(self):
        base = desktop.Base.__new__(desktop.Base)
        with mock.patch("os.startfile", create=True) as start, mock.patch("webbrowser.open") as default:
            base.open_url("https://a.com/?q=x&y=1", "Google Chrome")
            start.assert_called_once_with("chrome.exe", "open", '"https://a.com/?q=x&y=1"')
            start.side_effect = OSError
            base.open_url("https://a.com", "firefox")
            default.assert_called_once_with("https://a.com")
            base.open_url("https://b.com")
            self.assertEqual(default.call_count, 2)


if __name__ == "__main__":
    unittest.main()
