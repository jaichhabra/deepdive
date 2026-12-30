"""The model that is asked: one that can answer, said in plain words when it can't, and the demo never passed off as real."""
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from deepdive import app, core, doctor, live, models, voice  # noqa: E402

CALLS_ONLY = ("gemini-live-1", "gemini-4-live", "gemini-3.8-live-extended-thinking", "gemini-live-duplex-1", "gemini-4-live-translate",
              "gemini-3.1-flash-live-preview", "lyria-4", "genie-4", "gemini-nano-banana-3", "gemini-omni-1.2-flash",
              "gemini-decision-2", "antigravity-preview-latest", "gemini-robotics-er-2-streaming-preview", "deep-research-preview-04-2026")
ANSWER = ("gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-4-helium", "gemini-pro-latest", "gemma-4-31b-it", "gpt-4o",
          "claude-opus-5-5", "llama3.2-vision", "olive-7b", "deliver-1")


def controller(shown=None):
    c = app.Controller(None, lambda *what: shown is not None and shown.append(what), None, pathlib.Path(tempfile.mkdtemp()))
    c.settings["remember_key"] = False
    c.desk = types.SimpleNamespace(missing_permissions=lambda: [])
    return c


class Models(unittest.TestCase):
    def test_only_models_that_answer_requests_are_offered(self):
        for name in CALLS_ONLY:
            self.assertTrue(models.NOT_CHAT.search(name), name)
        for name in ANSWER:
            self.assertFalse(models.NOT_CHAT.search(name), name)

    def test_a_model_for_calls_gives_way_to_the_usual_one(self):
        """It was offered in the list, and then every typed request ended in an error."""
        self.assertEqual(models.usable("Gemini", "gemini-live-1"), models.GEMINI)
        self.assertEqual(models.usable("Gemini", "gemini-3.8-flash"), "gemini-3.8-flash")
        self.assertEqual(models.usable("Gemini", ""), "")  # make() takes the usual one
        self.assertEqual(models.usable("OpenRouter", "someone/live"), "someone/live")  # nothing better is known there

    def test_a_saved_choice_is_put_right_when_the_app_opens_and_when_it_is_changed(self):
        path = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
        path.write_text('{"provider": "Gemini", "model": "gemini-live-1", "live_model": "gemini-4-live"}', encoding="utf-8")
        s = app.load_settings(path)
        self.assertEqual((s["model"], s["live_model"]), (models.GEMINI, "gemini-4-live"))  # calls keep theirs
        c = controller()
        c.save({"provider": "Gemini", "model": "gemini-live-1"})
        self.assertEqual(c.settings["model"], models.GEMINI)

    def test_gemini_needs_no_model_name(self):
        self.assertEqual(models.make("Gemini", "", "k").model, models.GEMINI)

    def test_without_a_key_it_says_where_to_get_one(self):
        with mock.patch.dict(models.os.environ, clear=True), self.assertRaises(ValueError) as e:
            models.make("Gemini", "", "")
        self.assertIn("aistudio.google.com", str(e.exception))

    def test_a_refusal_is_one_sentence_not_a_reply_in_brackets(self):
        raw = '[{\n  "error": {\n    "code": 400,\n    "message": "models/x is only available through the Interactions API.",\n'
        said = models.explain(models.ProviderError(400, raw), "Gemini")
        self.assertIn("only available through the Interactions API. Another model may work", said)
        self.assertNotIn("{", said)

    def test_a_model_that_never_answers_is_not_blamed_on_the_internet(self):
        with mock.patch.object(models.sys, "stderr", None):
            said = models.explain(TimeoutError("The read operation timed out"), "Gemini")
            self.assertIn("too busy", said)
            self.assertIn(models.GEMINI, said)
            self.assertIn("internet connection", models.explain(TimeoutError("timed out"), "Gemini"))
        self.assertNotIn(models.GEMINI, models.explain(models.ProviderError(429, "x"), "OpenAI"))


class ThePretendModel(unittest.TestCase):
    def test_it_never_clicks_or_types(self):
        for system in ("Mode ASK", "Mode TEACH", "Mode DO"):
            words = "".join(models.Demo().stream(system, "Request: open discord", b"")).lower()
            for act in ("click ", "type ", "key ", "launch "):
                self.assertFalse(any(line.startswith(act) for line in words.splitlines()), (system, act))
            self.assertIn("settings", words)

    def test_a_call_asks_for_a_real_model(self):
        shown = []
        c = controller(shown)
        c.settings["provider"] = "Demo (no key)"
        self.assertFalse(c.live_start())
        self.assertFalse(c.chat)
        self.assertIn("real model", shown[-1][1])


class Places(unittest.TestCase):
    """Gemini names places from 0 to 1000 whatever the size of the picture: none of its clicks landed where it meant."""

    def test_every_command_with_a_place(self):
        for said, meant in (("click 328 167 \"New folder\"", "click 504 144 \"New folder\""), ("point 500 500 \"x\"", "point 768 432 \"x\""),
                            ("drag 0 0 1000 1000", "drag 0 0 1535 863"), ("arrow 100 100 200 200 \"x\"", "arrow 154 86 307 173 \"x\""),
                            ("circle 500 500 100 \"x\"", "circle 768 432 115 \"x\""), ("scroll 500 500 3", "scroll 768 432 3"),
                            ("wait 900", "wait 900"), ("press ctrl+l", 'press "ctrl+l"'), ("click 1296 744 \"Cancel\"", "click 1296 744 \"Cancel\"")):
            self.assertEqual(str(core.to_pixels(core.parse(said), 1000, 1536, 864)), meant)
        self.assertEqual(str(core.to_pixels(core.parse("click 328 167"), 0, 1536, 864)), "click 328 167")  # pixels stay pixels

    def test_who_answers_that_way(self):
        for provider, name, grid in (("Gemini", "gemma-4-31b-it", 1000), ("Gemini", "", 1000), ("OpenRouter", "google/gemini-3.8-flash", 1000),
                                     ("OpenAI", "gpt-4o", 0), ("OpenRouter", "openai/gpt-4o", 0)):
            self.assertEqual(models.make(provider, name, "k").grid, grid, name)
        self.assertEqual((live.GeminiLine.grid, live.OpenAILine.grid), (1000, 0))

    def request(self, grid):
        asked, ran = [], []

        class Model:
            def stream(self, system, text, png):
                asked.append((system, text))
                return iter(['click 500 500 "Import"\n'] if len(asked) == 1 else ["done\n"])

        class Element:
            name, at = "Help", (1152, 216)
            def __str__(self): return 'button "Help"'
        desk = types.SimpleNamespace(capture=lambda: (b"", 1536, 864), elements=lambda w, h: [Element()], run=lambda cmd, w, h: ran.append(str(cmd)))
        model, ui = Model(), core.UI()
        model.grid, ui.approve = grid, lambda *a: True
        core.Agent(desk, model, ui, __import__("threading").Event(), "do", True, False).run("click import")
        return asked, ran

    def test_a_request_speaks_the_models_way_from_start_to_end(self):
        asked, ran = self.request(1000)
        self.assertEqual(ran, ['click 768 432 "Import"'])
        self.assertIn("from 0 to 1000 across", asked[0][0])
        self.assertNotIn("pixels", asked[0][0])
        self.assertIn('#1 button "Help" at 750,250', asked[0][1])
        self.assertNotIn("1536", asked[0][1])
        self.assertIn('click 500 500 "Import"', asked[1][1])  # its own numbers come back to it
        asked, ran = self.request(0)
        self.assertEqual(ran, ['click 500 500 "Import"'])
        self.assertIn("Screenshot size: 1536x864", asked[0][1])
        self.assertIn("at 1152,216", asked[0][1])

    def test_a_call_says_it_too(self):
        for mode in live.MODES.values():
            self.assertNotIn("pixels", core.on_grid(live.RULES + mode, 1000))


class CheckUp(unittest.TestCase):
    def ask(self, stream, wait=5):
        with mock.patch.object(models, "make", return_value=types.SimpleNamespace(stream=stream)):
            return doctor.answers("Gemini", "gemini-x", "k", wait)

    def test_it_asks_the_chosen_model(self):
        self.assertTrue(self.ask(lambda *a: iter(["ready"]))[0])
        self.assertFalse(self.ask(lambda *a: iter([""]))[0])

        def refuses(*a):
            raise models.ProviderError(400, '{"error": {"message": "Not this one."}}')
        ok, _, said = self.ask(refuses)
        self.assertFalse(ok)
        self.assertIn("Not this one.", said)

    def test_it_does_not_wait_for_ever(self):
        import threading
        hold = threading.Event()
        self.addCleanup(hold.set)
        ok, _, said = self.ask(lambda *a: iter([str(hold.wait(20))]), 0.2)
        self.assertFalse(ok)
        self.assertIn("busy", said)


def heard(code, sure, **odds):
    return types.SimpleNamespace(language=code, language_probability=sure, all_language_probs=list(odds.items()))


class Language(unittest.TestCase):
    """A few words with an accent came out in Korean letters, and no command matches that."""

    def setUp(self):
        voice._spoken.clear()
        self.addCleanup(voice._spoken.clear)

    def test_a_doubtful_guess_gives_way_to_a_language_used_here(self):
        with mock.patch.object(voice, "own_languages", return_value={"en", "hi"}):
            self.assertEqual(voice.likely(heard("ko", 0.4, ko=0.4, en=0.3, hi=0.1)), "en")
            self.assertEqual(voice.likely(heard("ur", 0.5, ur=0.5, en=0.1, hi=0.3)), "hi")
            self.assertIsNone(voice.likely(heard("hi", 0.4, hi=0.4, en=0.3)))  # used here

    def test_a_clear_one_is_kept_and_remembered(self):
        with mock.patch.object(voice, "own_languages", return_value={"en"}):
            self.assertIsNone(voice.likely(heard("ko", 0.97, ko=0.97)))
            self.assertIsNone(voice.likely(heard("ko", 0.5, ko=0.5, en=0.3)))

    def test_it_is_read_again_in_the_likely_language(self):
        asked = []

        class Whisper:
            def transcribe(self, sound, language=None, **_):
                asked.append(language)
                said = "open chrome" if language == "en" else "?"
                return iter([types.SimpleNamespace(text=said)]), heard(language or "ko", 1 if language else 0.4, ko=0.4, en=0.3)
        with mock.patch.object(voice, "_load", return_value=Whisper()), mock.patch.object(voice, "_samples", return_value=[]), \
                mock.patch.object(voice, "own_languages", return_value={"en"}):
            self.assertEqual(voice.local_transcribe(b""), "open chrome")
            self.assertEqual((asked, voice.heard_language), ([None, "en"], "en"))

    def test_english_is_always_one_of_them(self):
        self.assertIn("en", voice.own_languages())


if __name__ == "__main__":
    unittest.main()
