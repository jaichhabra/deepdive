"""The wake phrase: matched loosely, heard on this computer, and it starts a talk."""
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from deepdive import app, voice, wake
from tests.test_phrases import Mic
from tests.test_tasks import Screen as Plain


class Screen(Plain):
    def missing_permissions(self):
        return []


class Matching(unittest.TestCase):
    def test_the_phrase_and_what_follows(self):
        self.assertEqual(wake.after("Hey Deepy", "Hey Deepy, open Chrome."), "open Chrome.")
        self.assertEqual(wake.after("Hey Deepy", "Hey, Deepy."), "")
        self.assertEqual(wake.after("Hey Deepy", "hey deepi go to youtube.com"), "go to youtube.com")  # Whisper's spelling
        self.assertEqual(wake.after("Hey Deepy", "Heydeepy scroll down"), "scroll down")  # joined into one word
        self.assertEqual(wake.after("okay computer", "OK, computer! What's this?"), "What's this?")

    def test_other_talk_is_ignored(self):
        for text in ("Hey, did you eat?", "Deepy is a nice name", "open chrome", ""):
            self.assertIsNone(wake.after("Hey Deepy", text), text)


class Listening(unittest.TestCase):
    def test_hearing_it_starts_a_talk_and_runs_the_rest(self):
        screen = Screen()
        c = app.Controller(screen, lambda *a: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        c.settings.update(mode="do", live=True, ask=False, wake_phrase="Hey Deepy")
        heard = []
        c.waker = wake.Wake(c, hear=lambda audio: heard.append(audio) or "Hey Deepy, open Chrome")
        with mock.patch.object(voice, "Recorder", Mic), \
                mock.patch.object(c, "talk_start", side_effect=lambda **k: setattr(c, "listening", True) or
                                  setattr(c, "phrases", mock.Mock())):
            c.save({"wake": True})
            end = time.monotonic() + 8
            while not c.listening and time.monotonic() < end:
                time.sleep(0.02)
            c.save({"wake": False})
        self.assertTrue(heard)
        c.phrases.put.assert_called_once_with("open Chrome")

    def test_off_by_default_and_paused_while_the_microphone_is_in_use(self):
        c = app.Controller(Screen(), lambda *a: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        self.assertFalse(c.settings["wake"])
        self.assertIsNone(c.waker.thread)
        c.listening = True
        self.assertFalse(c.waker._free())


if __name__ == "__main__":
    unittest.main()
