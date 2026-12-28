"""What happens when macOS doesn't let Deepdive see the screen. Runs on any computer: macOS itself is played."""
import contextlib
import io
import pathlib
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from PIL import Image

from deepdive import app, desktop


class Screen(unittest.TestCase):
    def setUp(self):
        self.allowed, self.works, self.trusted, self.ran, self.fails = True, True, True, [], 0
        self.mac = desktop.Mac.__new__(desktop.Mac)
        ask = types.SimpleNamespace
        self.mac.cg = ask(AXIsProcessTrusted=mock.Mock(side_effect=lambda: self.trusted),
                          CGPreflightScreenCaptureAccess=mock.Mock(side_effect=lambda: self.allowed),
                          CGRequestScreenCaptureAccess=mock.Mock(side_effect=lambda: self.ran.append(["asked"])))
        self.mac.screen_size = lambda: (200, 100)
        self.mac.windows = lambda: []
        for name, fake in (("run", self.command), ("Popen", lambda args, **_: self.ran.append(args))):
            patch = mock.patch.object(subprocess, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        said = contextlib.redirect_stderr(io.StringIO())
        self.said = said.__enter__()
        self.addCleanup(said.__exit__, None, None, None)

    def command(self, args, **_):
        self.ran.append(args)
        if args[0] == "screencapture":
            self.fails -= 1
            if not self.works or self.fails >= 0:
                return subprocess.CompletedProcess(args, 1, "", "could not create image from display\n")
            Image.new("RGB", (400, 200), "white").save(args[-1])
        return subprocess.CompletedProcess(args, 0, "", "")

    def test_a_picture(self):
        self.assertEqual(self.mac.capture()[1:], (400, 200))
        self.assertEqual(self.mac.missing_permissions(), [])

    def test_one_failure_is_not_a_refusal(self):
        self.fails = 2
        self.assertEqual(self.mac.capture()[1:], (400, 200))
        self.assertEqual(self.mac.missing_permissions(), [])

    def test_a_refusal_is_said_in_plain_words(self):
        self.works = False
        with self.assertRaises(desktop.Unseen) as e:
            self.mac.capture()
        self.assertNotIn("screencapture", str(e.exception))
        self.assertIn("could not create image", self.said.getvalue())  # the log keeps the real reason
        self.assertEqual(self.mac.missing_permissions(), ["Screen Recording"])  # whatever macOS says about it
        self.works = True
        self.mac.capture()
        self.assertEqual(self.mac.missing_permissions(), [])

    def test_without_the_permission_no_picture_is_taken(self):
        self.allowed = False  # an older macOS would give one, and no window titles for the block list
        with self.assertRaises(desktop.Unseen):
            self.mac.capture()
        self.assertEqual(self.ran, [])

    def test_a_window_that_says_no_is_not_a_missing_permission(self):
        self.works = False
        with self.assertRaisesRegex(RuntimeError, "Notes would not let me"):
            self.mac.window_image(("", "Notes", (0, 0, 9, 9), (1, 2)))
        self.assertEqual(self.mac.missing_permissions(), [])

    def test_allow_takes_an_old_switch_off_the_list_once(self):
        self.allowed = False
        with mock.patch.object(desktop.sys, "frozen", True, create=True):
            self.mac.request_permission("Screen Recording")
            self.assertEqual(self.ran[0], ["killall", "universalAccessAuthWarn"])  # an open question swallows the next
            self.assertEqual(self.ran[1], ["tccutil", "reset", "ScreenCapture", "app.deepdive.desktop"])
            self.assertEqual(self.ran[2], ["asked"])  # after it, so that macOS asks about this build
            self.assertIn("Privacy_ScreenCapture", self.ran[3][1])
            self.ran.clear()
            self.mac.request_permission("Screen Recording")  # the new one may be on by now: leave it
        self.assertNotIn("tccutil", [r[0] for r in self.ran])

    def test_our_window_leaves_the_question_and_the_list_free(self):
        self.allowed = False
        for screen in ((1024, 768), (1280, 800), (1440, 900), (1512, 982), (1728, 1117), (2560, 1440)):
            window = [(screen[0] - 420) // 2, 40]  # where it opens
            self.mac.screen_size = lambda: screen

            def make_way(*points):
                self.assertNotIn(["asked"], self.ran)  # before macOS asks
                window[:] = desktop.aside((*window, window[0] + 420, window[1] + 700), points, screen) or window
            self.mac.make_way = make_way
            self.ran.clear()
            self.mac.request_permission("Screen Recording")
            left, right = window[0], window[0] + 420
            middle = screen[0] / 2  # macOS's question is 460 wide there, its buttons right of the middle
            self.assertTrue(right <= middle or left >= middle + 230, (screen, window))

    def test_a_question_of_macos_behind_our_window_is_uncovered(self):
        for screen in ((1024, 768), (1440, 900), (1728, 1117)):
            window = [(screen[0] - 420) // 2, 25]
            ask = {"X": screen[0] / 2 - 130, "Y": 104, "Width": 260, "Height": 248}
            rows = [{"kCGWindowOwnerName": "Safari", "kCGWindowBounds": ask}]
            quartz = types.SimpleNamespace(kCGWindowListOptionOnScreenOnly=1, CGWindowListCopyWindowInfo=lambda *_: rows)

            def make_way(*points, spill=False):
                if points:
                    window[:] = desktop.aside((*window, window[0] + 420, window[1] + 681), points, screen, spill=spill) or window
                else:
                    came_back.append(1)
            came_back, self.mac.make_way = [], make_way
            waiting = []
            with mock.patch.dict("sys.modules", Quartz=quartz), mock.patch.object(
                    desktop.threading, "Thread", lambda target, daemon: types.SimpleNamespace(start=lambda: waiting.append(target))):
                before = list(window)
                self.mac.uncover()
                self.assertEqual((window, waiting), (before, []))  # nothing of macOS's there: it stays
                rows.insert(0, {"kCGWindowOwnerName": "UserNotificationCenter", "kCGWindowBounds": ask})
                self.mac.uncover()
                left, right = window[0], window[0] + 420
                self.assertTrue(right < ask["X"] or left > ask["X"] + 260, (screen, window))  # all of it, on every screen
                self.assertGreater(right, 300)  # and enough of our window stays
                there = list(window)
                self.mac.uncover()  # it looks again and again while the question is open
                self.assertEqual((window, came_back, len(waiting)), (there, [], 1))
                with mock.patch.object(desktop.time, "sleep", lambda s: rows.pop(0)):  # the person answers
                    waiting[0]()
                self.assertEqual((came_back, self.mac.spilled), ([1], False))  # back by itself

    def test_a_question_that_stays_open_behind_settings_never_pushes_our_window_over_the_edge(self):
        ask, calls = {"X": 281, "Y": 120, "Width": 462, "Height": 240}, []
        quartz = types.SimpleNamespace(kCGWindowListOptionOnScreenOnly=1, CGWindowListCopyWindowInfo=lambda *_: [
            {"kCGWindowOwnerName": "universalAccessAuthWarn", "kCGWindowBounds": ask}])
        self.mac.make_way = lambda *points, spill=False: calls.append(spill)
        with mock.patch.dict("sys.modules", Quartz=quartz):
            self.mac.uncover()
        self.assertEqual((calls, self.mac.spilled), ([False, False], False))

    def test_a_permission_that_works_is_left_alone(self):
        with mock.patch.object(desktop.sys, "frozen", True, create=True):
            self.mac.request_permission("Screen Recording")
        self.assertEqual(self.ran, [["asked"]])

    def test_from_source_the_list_is_left_alone(self):  # there the permission is the Terminal's
        self.allowed = False
        self.mac.request_permission("Screen Recording")
        self.assertNotIn("tccutil", [r[0] for r in self.ran])


class Window(unittest.TestCase):
    def test_the_note_comes_with_its_buttons(self):
        sent = []
        c = app.Controller(None, lambda *a: sent.append(a), None, pathlib.Path(tempfile.mkdtemp()))
        c.desk = types.SimpleNamespace(missing_permissions=lambda: ["Screen Recording"])
        c.tell("error", str(desktop.Unseen()))
        self.assertEqual(sent, [("permit", {"why": desktop.UNSEEN, "missing": ["Screen Recording"]})])

    def test_macos_asks_its_last_question_when_deepdive_opens(self):
        """Not in the middle of the first task. Once for each version, and only when there is something to see."""
        said, missing, looks = [], ["Screen Recording"], []
        c = app.Controller(None, lambda *a: said.append(a), None, pathlib.Path(tempfile.mkdtemp()))
        c.desk = types.SimpleNamespace(missing_permissions=lambda: missing, picture=lambda: looks.append(1), uncover=lambda: None)
        with mock.patch.object(app.platform, "mac_ver", return_value=("26.7.3", ("", "", ""), "arm64")):
            c.first_look(0)
            self.assertEqual((looks, said), ([], []))
            missing.clear()
            c.first_look(0)
            c.first_look(0)
        self.assertEqual(len(looks), 1)
        self.assertIn("press Allow", said[0][1])

    def test_reopen_waits_for_this_copy_to_end(self):
        done = []
        c = app.Controller(None, lambda *_: None, None, pathlib.Path(tempfile.mkdtemp()))
        c.desk = types.SimpleNamespace(open_again=lambda: done.append("open again"))
        c.quit = lambda: done.append("quit")
        app.Api(c).reopen()
        self.assertEqual(done, ["open again", "quit"])


if __name__ == "__main__":
    unittest.main()
