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
                   'type "flights\\n"\n', 'done "ok"\n']
        c._model = lambda: mock.Mock(stream=lambda *_: iter([replies.pop(0)]))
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
        self.assertEqual(screen.ran, ["click", "press", "click", "type"])
        self.assertEqual(len(asked), 2, asked)  # the first click, then only the Enter
        self.assertTrue(asked[0]["routine"])
        self.assertFalse(asked[1]["routine"])
        c.run("again")  # a new request asks again
        while c.busy():
            time.sleep(0.02)
        self.assertFalse(c.trusted)


if __name__ == "__main__":
    unittest.main()
