"""Talking to the icon: each instruction is cut at a pause and done while the next one is said."""
import pathlib
import tempfile
import threading
import time
import unittest
from unittest import mock

from deepdive import app, voice
from tests.test_tasks import Screen


class PhraseCuts(unittest.TestCase):
    def feed(self, cut, levels, start=0.0):
        out = []
        for i, level in enumerate(levels):
            if verdict := cut.feed(level, start + i * 0.05):
                out.append((round(i * 0.05, 2), verdict))
        return out

    def test_each_pause_ends_one_instruction(self):
        speech, pause = [0.6] * 20, [0.05] * 14
        got = self.feed(voice.Phrases(), speech + pause + speech + pause)
        self.assertEqual([v for _, v in got], ["phrase", "phrase"])

    def test_a_short_breath_inside_a_sentence_does_not_cut_it(self):
        got = self.feed(voice.Phrases(), [0.6] * 20 + [0.05] * 8 + [0.6] * 20 + [0.05] * 14)
        self.assertEqual([v for _, v in got], ["phrase"])

    def test_a_cough_is_not_an_instruction_and_silence_ends_it(self):
        got = self.feed(voice.Phrases(patience=2), [0.6, 0.6] + [0.05] * 60)
        self.assertEqual(got[0][1], "quiet")

    def test_a_long_instruction_is_cut_anyway(self):
        got = self.feed(voice.Phrases(longest=3), [0.6] * 80)
        self.assertEqual(got[0][1], "phrase")


class Mic(voice.Recorder):
    """Says "a", pauses, says "b", pauses: as levels, with matching pieces of sound."""

    def start(self, rate=voice.RATE, give=None):
        self.frames, self.level, self.stream = [], 0.0, True
        plan = [(b"a", 0.7)] * 50 + [(b"\0", 0.02)] * 40 + [(b"b", 0.7)] * 50 + [(b"\0", 0.02)] * 400
        begun = time.monotonic()

        def play():
            for i, (piece, level) in enumerate(plan):
                if not self.stream:
                    return
                self.frames.append(piece * 1600)
                self.level = level
                # by the clock: on a busy Mac a sleep this short takes five times as long, and the pause outlasts patience
                time.sleep(max(0, begun + (i + 1) * 0.02 - time.monotonic()))
        threading.Thread(target=play, daemon=True).start()

    def _close(self):
        self.stream = None


class Talking(unittest.TestCase):
    def setUp(self):
        self.screen = Screen()
        self.c = app.Controller(self.screen, lambda *a: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        self.c.recorder = Mic()
        self.c.settings.update(mode="do", live=True, ask=False)

        def words(audio, key=None, language=None):
            pcm = audio[44:]
            self.languages.append(language)
            voice.heard_language = "en"
            return ("open chrome" if pcm.strip(b"\0")[:1] == b"a" else "scroll down a bit"), "test"
        self.languages = []
        patcher = mock.patch.object(voice, "transcribe", side_effect=words)
        patcher.start()
        self.addCleanup(patcher.stop)

    def wait(self, test, seconds=8):
        end = time.monotonic() + seconds
        while not test() and time.monotonic() < end:
            time.sleep(0.02)

    def test_its_own_voice_is_not_an_instruction(self):
        with mock.patch.object(voice, "Phrases", lambda P=voice.Phrases: P(pause=0.2, patience=1.5)):
            self.c.talk_start(auto=True, phrases=True)
            self.c.speaker.speaking = True  # it reads an answer aloud the whole time
            time.sleep(3)
            self.c.talk_stop(discard=True)
        self.assertEqual(self.screen.ran, [])

    def test_each_instruction_is_done_while_still_listening(self):
        with mock.patch.object(voice, "Phrases", lambda P=voice.Phrases: P(pause=0.2, patience=1.5)):
            self.c.talk_start(auto=True, phrases=True)
            self.wait(lambda: self.screen.ran == ["launch"])
            self.assertTrue(self.c.listening)  # the first was done before the talk ended
            self.wait(lambda: len(self.screen.ran) == 2)
            self.wait(lambda: not self.c.listening)
        self.assertEqual(self.screen.ran, ["launch", "scroll"])
        self.assertEqual(self.languages, [None, "en"])  # guessed once, then kept

    def test_an_instruction_outlasts_the_silence_while_a_long_task_goes_on(self):
        act, run, still = self.screen.run, self.c.run, []

        def long(cmd, width, height):
            act(cmd, width, height)
            if cmd.name == "launch":
                time.sleep(4)  # until the silence after the second one has lasted longer than it waits

        def late(text):
            time.sleep(0.2)  # the moment between two tasks, long enough for the listener to look
            still.append(self.c.listening)
            return run(text)
        self.screen.run, self.c.run = long, late
        with mock.patch.object(voice, "Phrases", lambda P=voice.Phrases: P(pause=0.2, patience=1.5)):
            self.c.talk_start(auto=True, phrases=True)
            self.wait(lambda: len(self.screen.ran) == 2)
            self.wait(lambda: not self.c.listening)
        self.assertEqual((self.screen.ran, still), (["launch", "scroll"], [True, True]))
        self.assertFalse(self.c.listening)

    def test_stopping_drops_what_was_not_done(self):
        with mock.patch.object(voice, "Phrases", lambda P=voice.Phrases: P(pause=0.2, patience=1.5)):
            self.c.talk_start(auto=True, phrases=True)
            self.wait(lambda: self.screen.ran == ["launch"])
            self.c.stop()
            time.sleep(1.2)
        self.assertEqual(self.screen.ran, ["launch"])
        self.assertFalse(self.c.listening)


if __name__ == "__main__":
    unittest.main()
