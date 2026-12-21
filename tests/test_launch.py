"""Opening apps by name, without typing into the Start menu."""
import pathlib
import re
import unittest

from deepdive.desktop import aside, best_app

APPS = [("Calculator", "calc"), ("Notepad", "note"), ("Uninstall Notepad++", "bad"), ("Notepad++", "plus"),
        ("Visual Studio Code", "code"), ("Microsoft Edge", "edge")]


class Launch(unittest.TestCase):
    def test_finds_the_right_app(self):
        for asked, want in (("calculator", "calc"), ("Notepad", "note"), ("notepad++", "plus"), ("edge", "edge"),
                            ("visual studio", "code"), ("studio code", "code")):
            self.assertEqual(best_app(asked, APPS)[1], want)

    def test_says_so_when_there_is_none(self):
        for asked in ("Photoshop", "", " "):
            self.assertIsNone(best_app(asked, APPS))


class Quit(unittest.TestCase):
    def test_nothing_keeps_running_after_quit(self):
        """webview waits for the function it starts, so the endless watcher must not be that function."""
        code = (pathlib.Path(__file__).parent.parent / "deepdive" / "app.py").read_text(encoding="utf-8")
        self.assertNotRegex(code, r"webview\.start\(watch")
        self.assertTrue(re.search(r"target=watch[^\n]*daemon=True", code))


class StepAside(unittest.TestCase):
    SCREEN = (1920, 1080)

    def test_stays_when_nothing_is_under_it(self):
        self.assertIsNone(aside((26, 26, 446, 726), [(900, 500)], self.SCREEN))

    def test_moves_off_every_point(self):
        for points in ([(247, 270)], [(247, 270), (1700, 900)], [(100, 100), (1800, 100)]):
            x, y = aside((26, 26, 446, 726), points, self.SCREEN)
            for px, py in points:
                self.assertFalse(x <= px <= x + 420 and y <= py <= y + 700, (points, x, y))


if __name__ == "__main__":
    unittest.main()


class OneCopy(unittest.TestCase):
    """The installed Mac app opened a second Deepdive whenever Python started one of its own helper processes."""

    def test_helpers_are_diverted_before_anything_else(self):
        code = (pathlib.Path(__file__).parent.parent / "deepdive" / "__main__.py").read_text(encoding="utf-8")
        self.assertLess(code.index("multiprocessing.freeze_support()"), code.index('["--child"]'))

    def test_whisper_does_not_take_a_lock_between_processes(self):
        from deepdive import voice
        try:
            voice._model_class()
            import tqdm
        except ImportError:
            self.skipTest("Whisper is not installed")
        import threading
        self.assertIsInstance(tqdm.tqdm.get_lock(), type(threading.RLock()))

    @unittest.skipUnless(__import__("sys").platform == "darwin", "the lock is for macOS")
    def test_a_second_copy_steps_aside(self):
        import subprocess
        import sys
        import tempfile
        home = tempfile.mkdtemp()
        probe = "from deepdive import app; print(app.mac_only_copy()); import sys; sys.stdout.flush(); input()"
        env = {**__import__("os").environ, "HOME": home}
        first = subprocess.Popen([sys.executable, "-c", probe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 text=True, env=env)
        try:
            self.assertEqual(first.stdout.readline().strip(), "True")
            second = subprocess.run([sys.executable, "-c", "from deepdive import app; print(app.mac_only_copy())"],
                                    capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(second.stdout.strip(), "False")
            self.assertTrue((pathlib.Path(home) / ".deepdive" / "show").exists())
        finally:
            first.kill()


class Certificates(unittest.TestCase):
    def test_the_mac_app_uses_the_systems_certificates(self):
        import os
        import sys
        from unittest import mock
        from deepdive import __main__ as main
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.dict(os.environ, {}, clear=True), mock.patch("os.path.exists", return_value=True):
            main.certificates()
            self.assertEqual(os.environ.get("SSL_CERT_FILE"), "/etc/ssl/cert.pem")

    def test_a_certificate_file_the_user_set_is_kept(self):
        import os
        import sys
        from unittest import mock
        from deepdive import __main__ as main
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.dict(os.environ, {"SSL_CERT_FILE": "/mine.pem"}, clear=True):
            main.certificates()
            self.assertEqual(os.environ["SSL_CERT_FILE"], "/mine.pem")
