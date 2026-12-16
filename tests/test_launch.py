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
