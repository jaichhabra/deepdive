"""The microphone's permission on a Mac: macOS asks first, Deepdive listens after the answer, and a no is said plainly."""
import pathlib
import tempfile
import types
import unittest
from unittest import mock

from deepdive import app, voice


class Apple:
    """macOS's side: the answer comes after a while. The status may go on saying "not asked yet"."""

    def __init__(self, now=0, answer=3, after=2):
        self.now, self.answer, self.after, self.asked = now, answer, after, 0

    def authorizationStatusForMediaType_(self, kind):
        return self.now

    def requestAccessForMediaType_completionHandler_(self, kind, done):
        self.asked += 1
        self.done = done

    def wait(self, seconds):
        self.after -= 1
        if self.after == 0:
            self.done(self.answer == 3)


class Permission(unittest.TestCase):
    def mac(self, apple):
        for p in (mock.patch.object(voice, "_apple", return_value=apple), mock.patch.object(voice.sys, "platform", "darwin"),
                  mock.patch.object(voice.sys, "frozen", True, create=True), mock.patch.object(voice, "answers", []),
                  mock.patch.object(voice.time, "sleep", apple.wait)):
            p.start()
            self.addCleanup(p.stop)
        return apple

    def test_windows_has_nothing_to_ask(self):
        with mock.patch.object(voice.sys, "platform", "win32"):
            self.assertFalse(voice.unasked())
            voice.permit()

    def test_it_waits_for_the_answer_and_keeps_the_question_in_sight(self):
        apple, looks = self.mac(Apple()), []
        voice.permit(lambda: looks.append(1))
        self.assertEqual(apple.asked, 1)
        self.assertTrue(looks)
        self.assertFalse(voice.unasked())

    def test_a_no_says_where_to_switch_it_on(self):
        self.mac(Apple(answer=2))
        with self.assertRaisesRegex(RuntimeError, "System Settings > Privacy & Security > Microphone"):
            voice.permit()

    def test_when_it_cant_ask_the_microphone_simply_opens(self):
        apple = self.mac(Apple())
        apple.requestAccessForMediaType_completionHandler_ = mock.Mock(side_effect=TypeError)
        voice.permit()
        self.assertFalse(voice.unasked())

    def test_the_answer_goes_to_a_real_function(self):  # PyObjC refuses built-in ones, such as list.append
        apple = self.mac(Apple())
        voice.permit()
        self.assertEqual(type(apple.done).__name__, "function")

    def test_an_earlier_no_is_not_asked_again(self):
        apple = self.mac(Apple(now=2))
        with self.assertRaises(RuntimeError):
            voice.permit()
        self.assertEqual(apple.asked, 0)

    def test_a_question_nobody_answers_ends(self):
        self.mac(Apple(after=10 ** 6))
        with self.assertRaisesRegex(RuntimeError, "still asks"):
            voice.permit(wait=0)

    def controller(self):
        said = []
        c = app.Controller(None, lambda *a: said.append(a), None, pathlib.Path(tempfile.mkdtemp()))
        c.desk, c.recorder = types.SimpleNamespace(uncover=lambda: None, missing_permissions=lambda: []), mock.Mock(level=0)
        now = mock.patch.object(app.threading, "Thread", lambda target, args=(), daemon=None: types.SimpleNamespace(
            start=lambda: target(*args) if target == c._first_talk else None))
        now.start()
        self.addCleanup(now.stop)
        return c, said

    def test_the_first_talk_listens_only_after_allow(self):
        apple = self.mac(Apple())
        c, _ = self.controller()
        c.recorder.start = lambda: self.assertTrue(voice.answers[-1])
        c.talk_start(auto=True)
        self.assertTrue(c.listening)

    def test_after_dont_allow_it_does_not_listen(self):
        self.mac(Apple(answer=2))
        c, said = self.controller()
        c.talk_start(auto=True)
        self.assertFalse(c.listening)
        self.assertIn(("error", voice.REFUSED), said)
        self.assertNotIn("Nothing was heard", str(said))
        self.assertIn("Microphone", c.mic_test(True))

    def test_held_keys_are_asked_for_again(self):
        self.mac(Apple())
        c, said = self.controller()
        c.talk_start()
        self.assertFalse(c.listening)
        self.assertIn("Hold the keys again", str(said))


if __name__ == "__main__":
    unittest.main()
