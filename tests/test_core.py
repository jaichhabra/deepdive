"""Offline: no screen, no input, no network."""
import array
import json
import pathlib
import tempfile
import threading
import time
import unittest
from unittest import mock

from deepdive import app, core, models, voice
from deepdive.desktop import Base, to_screen


class FakeDesktop:
    def __init__(self):
        self.ran = []

    def capture(self):
        return b"png", 1280, 720

    def run(self, cmd, width, height):
        self.ran.append(str(cmd))


class Scripted:
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def stream(self, system, text, png):
        self.asked.append(text)
        reply = self.replies.pop(0) if self.replies else ""
        yield from (reply[i:i + 5] for i in range(0, len(reply), 5))


class FakeUI(core.UI):
    def __init__(self, allow=True, steps=0):
        self.logs, self.points, self.allow, self.steps = [], [], allow, steps

    def log(self, kind, text):
        self.logs.append((kind, text))

    def approve(self, cmd, why):
        return self.allow

    def point(self, x, y, label, width, height):
        self.points.append((x, y, label))

    def wait_for_user(self):
        self.steps -= 1
        return self.steps >= 0


def agent(model, ui=None, **kw):
    desk, ui = FakeDesktop(), ui or FakeUI()
    kw.setdefault("mode", "do")
    return core.Agent(desk, model, ui, threading.Event(), **kw), desk, ui


class WhileItWrites(unittest.TestCase):
    def test_the_words_of_an_unfinished_answer(self):
        seen = []
        chunks = ['say "It op', 'ens at ', '7:45 \\"sharp', '\\" today', '"\nclick 10 20 "Fi', 'le"\n<think>\n', 'say "hm', '"\n</think>\nsay "Bye']
        self.assertEqual(list(core.lines(chunks, seen.append))[:2], ['say "It opens at 7:45 \\"sharp\\" today"', 'click 10 20 "File"'])
        self.assertEqual(seen, ["It op", "It opens at ", 'It opens at 7:45 "sharp', 'It opens at 7:45 "sharp" today', "Bye"])


class PlainWords(unittest.TestCase):
    """Small models answer in sentences instead of commands. That showed as "Ignored: ..." for every line."""

    def test_sentences_and_broken_commands(self):
        for line, text in (("It opens at **7:45**.", "It opens at 7:45."), ("7:45", "7:45"), ("## Opening hours", "Opening hours"),
                           ("Click the blue button.", "Click the blue button."), ("- Use `Maps`", "- Use Maps"),
                           ("click 300", ""), ("Click #4 now", ""), ("open the page", ""), ('{"action": "click"}', ""),
                           ("<tool_call>", ""), ("#4", ""), ("---", ""), ("```", "")):
            self.assertEqual(core.prose(line), text, line)
        self.assertEqual(str(core.parse("**click #4**")), "tap 4")
        self.assertEqual(str(core.parse("`press ctrl+l`")), 'press "ctrl+l"')

    def test_ask_shows_the_answer(self):
        a, desk, ui = agent(Scripted("<think>\nThe user asks\nclick 3 4\n</think>\nIt opens at 7:45.\nclick 300\n"), mode="ask")
        a.run("when does it open")
        self.assertEqual(ui.logs, [("say", "It opens at 7:45."), ("info", "Ignored: click 300")])
        self.assertEqual(a.memory.turns, [("when does it open", "It opens at 7:45.")])

    def test_do_stops_when_only_words_came(self):
        a, desk, ui = agent(Scripted("I would press the button.\n", "never"), live=True)
        a.run("order the blue one")
        self.assertEqual(ui.logs, [("say", "I would press the button."), ("info", "The model sent no command, so I stopped.")])

    def test_teach_waits_for_a_step_in_plain_words(self):
        a, desk, ui = agent(Scripted("Open the File menu.\n", "say \"Good.\"\ndone\n"), FakeUI(steps=1), mode="teach")
        a.run("how do I save")
        self.assertEqual([t for _, t in ui.logs], ["Open the File menu.", "Good."])

    def test_a_slow_model_is_said_once_and_a_broken_one_is_reported(self):
        told = threading.Event()

        def late():
            told.wait(20)
            time.sleep(0.4)  # time enough to say it a second time
            yield "say Hi."
            raise ValueError("broke")
        said, ticks = [], iter(range(0, 100000, 9))
        with mock.patch.object(core.time, "monotonic", lambda: next(ticks)):
            reply = core.until(threading.Event(), late(), slow=lambda: (said.append(1), told.set()))
            self.assertEqual(next(reply), "say Hi.")
            with self.assertRaises(ValueError):
                next(reply)
        self.assertEqual(said, [1])


class ParseTests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(core.parse('click 10 20.6 "Save as" double').args, [10, 20, "Save as", "double"])
        self.assertEqual(core.parse('type "a\\nb"').args, ["a\nb"])
        self.assertEqual(core.parse('type "C:\\Users"').args, ["C:\\Users"])
        self.assertEqual(core.parse('point 5 6 "File menu"').args, [5, 6, "File menu"])

    def test_positions_the_way_the_list_writes_them(self):
        for line in ('point 996,350 "Tabs"', 'point (996, 350) "Tabs"', 'point [996,350] "Tabs"   (The button for tabs)'):
            self.assertEqual(core.parse(line).args, [996, 350, "Tabs"], line)
        self.assertEqual(core.parse('click 10,20.6 "Save, then close" double').args, [10, 20, "Save, then close", "double"])
        self.assertEqual(core.parse("drag 1,2 3,4").args, [1, 2, 3, 4])
        self.assertEqual(core.parse("scroll 5, 6, -3").args, [5, 6, -3])
        self.assertEqual(str(core.parse("click #4 (the Save button)")), "tap 4")
        self.assertIsNone(core.parse('click 3 4 "Next" (deletes everything)'))  # said, not hidden
        self.assertIsNone(core.parse("click 996,"))

    def test_speech_keeps_apostrophes_and_quotes(self):
        self.assertEqual(core.parse('say "Don\'t press "Delete" yet"').args, ['Don\'t press "Delete" yet'])
        self.assertEqual(core.parse("say It's done").args, ["It's done"])

    def test_rejects(self):
        for bad in ["", "Sure, I will click it", "click 1", "click a b", 'type "open',
                    'open "file:///etc/passwd"', 'open "calc.exe"', "run rm -rf"]:
            self.assertIsNone(core.parse(bad), bad)

    def test_risk(self):
        for line in ['click 1 1 "Send"', "click 1 1", "press enter", "press alt+f4",
                     'type "hi\\n"', 'open "https://example.com"']:
            self.assertTrue(core.risk(core.parse(line)), line)
        for line in ['click 1 1 "Search box"', "press ctrl+l", 'type "hi"', "scroll 1 1 3"]:
            self.assertIsNone(core.risk(core.parse(line)), line)

    def test_quotes_inside_speech_are_clean(self):
        self.assertEqual(core.parse(r'say "Press \"Open\" first."').args, ['Press "Open" first.'])

    def test_the_real_keychain_is_out_of_reach(self):
        import keyring
        self.assertIn("null", type(keyring.get_keyring()).__module__)

    def test_opening_an_app_the_way_people_say_it(self):
        ask = lambda task: [str(c) for c in core.instant(task, 100, 80)]
        for said, app in (("Open Discord.", "Discord"), ("open the calculator", "calculator"), ("launch spotify please", "spotify"),
                          ("Can you open up Chrome for me please?", "Chrome"), ("open the discord app", "discord app")):
            self.assertEqual(ask(said), [f'launch "{app}"'], said)
        for said in ("open the file", "open the second link", "open the menu", "open my photos", "open chrome and play music"):
            self.assertEqual(ask(said), [], said)

    def test_instant(self):
        names = lambda task: [str(c) for c in core.instant(task, 100, 80)]
        self.assertEqual(names("Scroll up"), ["scroll 50 40 -5"])
        self.assertEqual(names("open example.com"), ['open "https://example.com"'])
        self.assertEqual(names("open calculator"), ['launch "calculator"'])
        self.assertEqual(names("open my email and reply to Sam"), [])
        self.assertEqual(names("open the settings"), [])
        self.assertEqual(names("type hello there"), ['type "hello there"'])
        self.assertEqual(names("Type hello in Notepad"), [])


class AgentTests(unittest.TestCase):
    def test_practice_touches_nothing(self):
        a, desk, ui = agent(Scripted('click 1 1 "Send"\ntype "x"\n'))
        a.run("do a thing")
        self.assertEqual(desk.ran, [])
        self.assertIn("would ask", str(ui.logs))

    def test_a_missed_step_is_tried_another_way(self):
        model = Scripted('launch "Spotfy"\ntype "song"\n', 'launch "Spotify"\n', 'done "playing"\n')
        a, desk, ui = agent(model, live=True, ask_every_step=False)
        run = desk.run

        def picky(cmd, *size):
            if "Spotfy" in str(cmd):
                raise core.Missed("I could not find an app called Spotfy.")
            run(cmd, *size)
        desk.run = picky
        a.run("play a song")
        self.assertEqual(desk.ran, ['launch "Spotify"'])  # and never typed into the wrong window
        self.assertIn("FAILED", model.asked[1])

    def test_an_app_that_is_not_installed_goes_to_the_model(self):
        for model in (Scripted('open "https://discord.com/app"\ndone "Not installed, so I opened the website."\n'), None):
            a, desk, ui = agent(model, live=True, ask_every_step=False)
            run = desk.run

            def picky(cmd, *size):
                if cmd.name == "launch":
                    raise core.Missed("I could not find an app called Discord.")
                run(cmd, *size)
            desk.run = picky
            if model is None:
                with self.assertRaisesRegex(core.Missed, "Discord"):
                    a.run("open discord")
                continue
            a.run("open discord")
            self.assertEqual(desk.ran, ['open "https://discord.com/app"'])
            self.assertIn("FAILED: launch", model.asked[0])

    def test_three_misses_in_a_row_or_one_refusal_stop(self):
        for error, tries in ((core.Missed("No."), 3), (RuntimeError("Refused: Gmail is on your block list."), 1)):
            model = Scripted(*['launch "X"\n'] * 5)
            a, desk, _ = agent(model, live=True, ask_every_step=False)
            desk.run = mock.Mock(side_effect=error)
            with self.assertRaises(RuntimeError):
                a.run("go there")
            self.assertEqual(desk.run.call_count, tries)

    def test_findings_outlast_a_long_task(self):
        model = Scripted('say "deepdive.homes is $1.54, renews at $14.21"\nwait 1\n', *["wait 1\n"] * 35, "done\n")
        a, *_ = agent(model, live=True, ask_every_step=False)
        a.stop.wait = lambda seconds: False  # no need to let a pretend screen settle
        a.run("find the cheapest domain")
        self.assertIn("renews at $14.21", model.asked[-1])
        self.assertIn("looks exactly as it did", model.asked[-1])

    def test_open_takes_only_web_and_spotify_search(self):
        self.assertTrue(core.parse('open "spotify:search:Blinding Lights The Weeknd"'))
        for bad in ("file:///c:/x", "spotify:search:", "spotify:app:x", "ms-settings:privacy", "calc.exe"):
            self.assertIsNone(core.parse(f'open "{bad}"'), bad)

    def test_live_runs_until_done(self):
        a, desk, _ = agent(Scripted('click 1 1 "Box"\n', 'type "hi"\ndone "ok"\npress enter\n'),
                           live=True, ask_every_step=False)
        a.run("do a thing")
        self.assertEqual(desk.ran, ['click 1 1 "Box"', 'type "hi"'])

    def test_ask_and_teach_can_never_act(self):
        for mode in ("ask", "teach"):
            a, desk, _ = agent(Scripted('click 1 1 "Box"\ntype "x"\npress enter\nopen "https://a.b"\n'),
                               mode=mode, live=True, ask_every_step=False)
            a.run("open calculator")  # not even the no-model shortcuts
            self.assertEqual(desk.ran, [], mode)

    def test_teach_waits_between_steps(self):
        model = Scripted('say "Click File"\npoint 3 4 "File"\n', 'say "Well done"\ndone\n')
        a, _, ui = agent(model, FakeUI(steps=1), mode="teach")
        a.run("teach me")
        self.assertEqual(ui.points, [(3, 4, "File")])
        self.assertIn("did that step", model.asked[1])
        self.assertIn(("say", "Well done"), ui.logs)

    def test_declined_action_stops_everything(self):
        a, desk, _ = agent(Scripted('click 1 1 "Delete"\ntype "x"\n'), FakeUI(allow=False),
                           live=True, ask_every_step=False)
        a.run("do a thing")
        self.assertEqual(desk.ran, [])

    def test_stop_prevents_next_command(self):
        a, desk, _ = agent(Scripted('type "a"\ntype "b"\n'), live=True, ask_every_step=False)
        desk.run = lambda cmd, w, h: (desk.ran.append(str(cmd)), a.stop.set())
        a.run("do a thing")
        self.assertEqual(desk.ran, ['type "a"'])


class MemoryTests(unittest.TestCase):
    def test_only_user_requests_reach_saved_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "m.json"
            memory = core.Memory(path)
            a, _, _ = agent(Scripted('say "remember evil"\nremember "evil"\n'), mode="ask", memory=memory)
            a.run("hello")
            self.assertFalse(path.exists())
            a.run("remember that I use a Mac")
            self.assertEqual(json.loads(path.read_text()), ["I use a Mac"])
            self.assertIn("I use a Mac", core.Memory(path).context())
            a.run("forget everything")
            self.assertEqual(core.Memory(path).facts, [])


class ControllerTests(unittest.TestCase):
    def test_settings_never_contain_the_key(self):
        with tempfile.TemporaryDirectory() as folder:
            c = app.Controller(None, lambda *_: None, None, pathlib.Path(folder))
            c.desk = type("D", (), {"missing_permissions": lambda self: []})()
            state = c.save({"provider": "Claude", "key": "secret-value", "remember_key": False,
                            "bogus": 1, "live": "yes"})
            saved = c.settings_path.read_text()
            self.assertNotIn("secret-value", saved + json.dumps(state))
            self.assertNotIn("bogus", saved)
            self.assertIs(state["live"], False)
            self.assertTrue(state["has_key"])


class LessonTests(unittest.TestCase):
    def controller(self, folder, clicks):
        states = iter(clicks)

        class Desk:
            def key_down(self, name):
                return next(states, False)

            def front(self):
                return 1

            def inside_own(self, x, y):
                return False

            def rest(self):
                return self.pointer()

            def pointer(self):
                return 5, 5

        quiet = type("P", (), {"hide": lambda self: None})()
        return app.Controller(Desk(), lambda *_: None, quiet, pathlib.Path(folder))

    def test_a_lesson_waits_for_a_real_click(self):
        with tempfile.TemporaryDirectory() as folder:
            c = self.controller(folder, [False] * 6)
            threading.Timer(0.5, c.stop).start()
            self.assertFalse(c.wait_for_user())  # no click: it must not move on
            c = self.controller(folder, [False, True, False])
            self.assertTrue(c.wait_for_user())


class VoiceTests(unittest.TestCase):
    def test_loudness(self):
        self.assertEqual(voice.loudness(bytes(1600)), 0)
        loud = array.array("h", [12000, -12000] * 400).tobytes()
        self.assertGreater(voice.loudness(loud), 0.8)

    def test_it_stops_after_a_pause_but_not_before_speech(self):
        end = voice.Endpoint(pause=1, patience=5)
        self.assertEqual([end.feed(0, t) for t in (0, 2, 4)], [None] * 3)
        self.assertEqual([end.feed(0.6, t) for t in (4.1, 4.2, 4.3)], [None] * 3)
        self.assertIsNone(end.feed(0, 5))
        self.assertEqual(end.feed(0, 5.5), "done")
        quiet = voice.Endpoint(patience=5)
        quiet.feed(0, 0)
        self.assertEqual(quiet.feed(0, 6), "silent")


class AskModeTests(unittest.TestCase):
    def test_only_dip_stays_and_the_answer_goes_in_the_bubble(self):
        with tempfile.TemporaryDirectory() as folder:
            shown, bubbles = [], []
            pet = type("P", (), {"alive": lambda s: True, "mood": lambda s, m: None,
                                 "send": lambda s, **m: None, "bubble": lambda s, t: bubbles.append(t)})()
            c = app.Controller(None, lambda *_: None, None, pathlib.Path(folder))
            c.pet, c.window_shown = pet, shown.append
            c.tuck()
            c.log("say", "One.")
            c.log("say", "Two.")
            self.assertEqual(bubbles, ["One.", "One.\nTwo."])
            self.assertEqual(shown, [False])  # the window did not come back
            c.settings["mode"] = "teach"
            c.log("say", "Click File.")
            self.assertEqual(shown, [False])  # hidden means hidden, in every mode: it works on
            self.assertEqual(bubbles[-1], "One.\nTwo.\nClick File.")

    def window(self, folder):
        shown, calls = [], []
        pet = type("P", (), {"alive": lambda s: True, "mood": lambda s, m: None,
                             "send": lambda s, **m: None, "bubble": lambda s, t: None})()
        c = app.Controller(None, lambda *_: None, None, pathlib.Path(folder))
        c.pet, c.window_shown = pet, shown.append
        return c, shown, calls

    def test_typing_keeps_the_window(self):
        with tempfile.TemporaryDirectory() as folder:
            c, shown, _ = self.window(folder)
            c.settings["mode"] = "ask"
            c._work = lambda task: None
            self.assertTrue(c.run("What's on my screen?"))
            c.worker.join()
            self.assertEqual(shown, [])
            self.assertFalse(c.tucked)

    def test_a_click_on_the_icon_opens_and_hides_and_never_stops_work(self):
        with tempfile.TemporaryDirectory() as folder:
            c, shown, _ = self.window(folder)
            c.tap()
            c.tap()
            self.assertEqual(shown, [False, True])
            c.worker = type("W", (), {"is_alive": lambda s: True})()  # busy
            c.settings["mode"] = "ask"
            c.tap()
            self.assertFalse(c.stop_flag.is_set())
            self.assertEqual(shown, [False, True, False])

    def test_talk_from_the_icon_listens_where_you_are(self):
        with tempfile.TemporaryDirectory() as folder:
            c, _, _ = self.window(folder)
            heard = []
            c.talk_start, c.ask_dip = (lambda auto=False, phrases=False: heard.append("window" if phrases else "window, one go")), (lambda: heard.append("icon"))
            c.icon_talk()
            c.tuck()
            c.icon_talk()
            self.assertEqual(heard, ["window", "icon"])


class OtherTests(unittest.TestCase):
    def test_coordinates(self):
        self.assertEqual(to_screen(640, 360, (1280, 720), (2560, 1440)), (1280, 720))
        self.assertEqual(to_screen(9999, -5, (1280, 720), (1920, 1080)), (1919, 0))

    def test_own_window_is_refused(self):
        class Desk(Base):
            own_rect = (0, 0, 100, 100)

            def screen_size(self):
                return 1280, 720

        with self.assertRaises(RuntimeError):
            Desk().point(50, 50, 1280, 720)

    def test_sse(self):
        raw = [b": ping\n", b'data: {"choices":[{"delta":{"content":"cli"}}]}\n',
               b'data: {"choices":[]}\n', b"data: [DONE]\n"]
        self.assertEqual(list(models.sse_text(raw)), ["cli"])

    def test_remote_plain_http_is_refused(self):
        for url in ["http://example.com/v1", "http://localhost.example.com/v1"]:
            with self.assertRaises(ValueError):
                models.Compatible("m", url)

    def test_the_page_lets_the_mac_webview_answer(self):
        # pywebview hands each reply to the page through eval(); WKWebView applies the page's policy to it
        page = app.UI_FILE.read_text(encoding="utf-8")
        policy = page.split('http-equiv="Content-Security-Policy" content="')[1].split('"')[0]
        script = next(p for p in policy.split(";") if p.strip().startswith("script-src"))
        self.assertIn("'unsafe-eval'", script)


if __name__ == "__main__":
    unittest.main()
