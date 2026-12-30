"""Whole tasks through the real controller, with a pretend screen and a scripted model."""
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from deepdive import app

TASKS = {
    "play Blinding Lights on Spotify": [
        'open "spotify:search:Blinding Lights The Weeknd"\n',
        'click 300 200 "Play Blinding Lights"\n',
        'done "Playing Blinding Lights."\n'],
    "open Chrome and find the cheapest domain for deepdive": [
        'launch "Chrome"\n',
        'press ctrl+l\ntype "https://example.com/search?q=deepdive\\n"\n',
        'say "deepdive.homes is $1.54, then $14.21 a year"\ndone "That is the cheapest."\n'],
    "find the cheapest flight from Delhi to Paris tomorrow": [
        'open "https://example.com/flights"\n',
        'click 688 254 "Cheapest"\n',
        'done "26,781 rupees."\n'],
}


class Screen:
    hidden, background, only, target, own_rect, pet_rects = [], False, "", 1, None, []

    def __init__(self):
        self.ran, self.shots, self.blocked = [], 0, []

    def capture(self):
        self.shots += 1
        return b"%d" % self.shots, 1280, 720

    def run(self, cmd, width, height):
        self.ran.append(cmd.name)

    def elements(self, *_):
        return []

    def name_at(self, *_):
        return ""

    def screen_size(self):
        return 1280, 720

    def rest(self):
        return self.pointer()

    def pointer(self):
        return 5, 5

    def aim(self, *_):
        pass

    focus = aim


class Tasks(unittest.TestCase):
    def go(self, task, replies, ask):
        shown, screen = [], Screen()
        c = app.Controller(screen, lambda kind, *a: shown.append((kind, a)), mock.Mock(),
                           home=pathlib.Path(tempfile.mkdtemp()))
        c.settings.update(mode="do", live=True, ask=ask)
        replies = list(replies)
        c._model = lambda: mock.Mock(grid=0, stream=lambda *_: iter([replies.pop(0)]))
        c.run(task)
        answered, end = 0, time.monotonic() + 20
        while c.busy() and time.monotonic() < end:
            if sum(kind == "confirm" for kind, _ in shown) > answered:
                answered += 1
                time.sleep(0.05)
                c.answer(True)
            time.sleep(0.02)
        self.assertFalse(c.busy(), shown)
        self.assertEqual([s for s in shown if s[0] == "error"], [])
        return screen.ran, answered, c.said

    def test_all_of_them_finish(self):
        for task, replies in TASKS.items():
            for ask in (False, True):
                with self.subTest(task, ask=ask):
                    ran, answered, said = self.go(task, replies, ask)
                    self.assertGreaterEqual(len(ran), 2)
                    self.assertGreaterEqual(answered, len(ran) if ask else 1)  # opening something always asks
                    self.assertTrue(said)


if __name__ == "__main__":
    unittest.main()
