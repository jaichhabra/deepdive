"""The microphone is opened once, and never left open. A forgotten stream keeps recording and then crashes the app."""
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

from deepdive import app, voice


class Stream:
    """A pretend microphone that takes a moment to open and to close, like a real one."""
    running, most = set(), 0

    def __init__(self, callback=None, **_):
        self.callback = callback

    def start(self):
        time.sleep(0.05)
        Stream.running.add(self)
        Stream.most = max(Stream.most, len(Stream.running))

    def stop(self):
        time.sleep(0.02)

    def close(self):
        Stream.running.discard(self)


def together(*jobs):
    threads = [threading.Thread(target=j) for j in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


class Microphone(unittest.TestCase):
    def setUp(self):
        Stream.running, Stream.most = set(), 0
        for patch in (mock.patch.dict(sys.modules, sounddevice=types.SimpleNamespace(RawInputStream=Stream)),
                      mock.patch.object(voice, "warm")):  # it would load Whisper while the modules are put back
            patch.start()
            self.addCleanup(patch.stop)

    def controller(self):
        c = app.Controller(mock.Mock(), lambda *a: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        c._hear = lambda audio: None
        return c

    def test_two_starts_at_once_open_it_once(self):
        c = self.controller()
        together(c.talk_start, c.talk_start, lambda: c.mic_test(True), c.talk_start)
        self.assertEqual((Stream.most, len(Stream.running), c.listening), (1, 1, True))
        c.talk_stop(discard=True)
        self.assertEqual((len(Stream.running), c.listening), (0, False))

    def test_starting_and_stopping_fast_never_leaves_it_open(self):
        c = self.controller()
        for _ in range(8):
            together(c.talk_start, lambda: c.talk_stop(discard=True), c.talk_start, c.stop, c.talk_stop)
            c.talk_stop(discard=True)
            self.assertEqual((len(Stream.running), c.listening), (0, False))
        self.assertEqual(Stream.most, 1)

    def test_recorder_itself_closes_the_one_before(self):
        r = voice.Recorder()
        together(r.start, r.start, r.start)
        self.assertEqual(len(Stream.running), 1)
        together(r.stop, r.stop)
        self.assertEqual(len(Stream.running), 0)

    def test_a_missing_microphone_can_be_tried_again(self):
        c = self.controller()
        with mock.patch.object(Stream, "start", side_effect=OSError("none")):
            c.talk_start()
        self.assertFalse(c.listening)
        c.talk_start()
        self.assertTrue(c.listening)
        c.talk_stop(discard=True)


if __name__ == "__main__":
    unittest.main()
