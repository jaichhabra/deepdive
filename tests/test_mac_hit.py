"""Which app a click reaches on a Mac, and noticing that the person took the mouse. Runs on any computer."""
import os
import types
import unittest
from unittest import mock

from deepdive import app, desktop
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


class Mouse(unittest.TestCase):
    def test_moving_the_mouse_during_a_wait_stops_the_next_step(self):
        at, did = [100, 100], []

        def run(cmd, *_):
            did.append(cmd.name)
            if cmd.name == "wait":
                at[0] += 200
        c = mock.Mock(expected_pointer=None, settings={"blocked": "", "browser": ""})
        c.desk = mock.Mock(background=False, run=run, pointer=lambda: tuple(at))
        guarded = app.Guarded(c)
        for name in ("press", "wait", "press"):
            guarded.run(Command(name, ["a"]), 1, 1)
        self.assertEqual(did, ["press", "wait"])
        c.stop_flag.set.assert_called_once()


if __name__ == "__main__":
    unittest.main()
