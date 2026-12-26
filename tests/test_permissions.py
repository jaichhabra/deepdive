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
        self.allowed, self.works, self.trusted, self.ran = True, True, True, []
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
            if not self.works:
                return subprocess.CompletedProcess(args, 1, "", "could not create image from display\n")
            Image.new("RGB", (400, 200), "white").save(args[-1])
        return subprocess.CompletedProcess(args, 0, "", "")

    def test_a_picture(self):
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

    def test_reopen_waits_for_this_copy_to_end(self):
        done = []
        c = app.Controller(None, lambda *_: None, None, pathlib.Path(tempfile.mkdtemp()))
        c.desk = types.SimpleNamespace(open_again=lambda: done.append("open again"))
        c.quit = lambda: done.append("quit")
        app.Api(c).reopen()
        self.assertEqual(done, ["open again", "quit"])


if __name__ == "__main__":
    unittest.main()
