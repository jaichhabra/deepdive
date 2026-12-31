"""Opening apps by name, without typing into the Start menu."""
import contextlib
import pathlib
import re
import subprocess
import sys
import threading
import unittest

from deepdive.desktop import aside, best_app

APPS = [("Calculator", "calc"), ("Notepad", "note"), ("Uninstall Notepad++", "bad"), ("Notepad++", "plus"),
        ("Visual Studio Code", "code"), ("Microsoft Edge", "edge"), ("Git CMD", "git"), ("Command Prompt", "cmd")]


@contextlib.contextmanager
def modules(**fakes):
    """Stand-ins for modules. mock.patch.dict puts the whole list back, and drops what another thread is importing."""
    was = {name: sys.modules.get(name, contextlib) for name in fakes}
    sys.modules.update(fakes)
    try:
        yield
    finally:
        for name, module in was.items():
            if module is contextlib:  # it was not there
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


class Launch(unittest.TestCase):
    def test_finds_the_right_app(self):
        for asked, want in (("calculator", "calc"), ("Notepad", "note"), ("notepad++", "plus"), ("edge", "edge"),
                            ("visual studio", "code"), ("studio code", "code"), ("VS Code", "code"), ("cmd", "cmd"),
                            ("git cmd", "git"), ("the Notepad app", "note"), ("notepad.exe", "note")):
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


class OneCopy(unittest.TestCase):
    """The installed Mac app opened a second Deepdive whenever Python started one of its own helper processes."""

    def test_helpers_are_diverted_before_anything_else(self):
        code = (pathlib.Path(__file__).parent.parent / "deepdive" / "__main__.py").read_text(encoding="utf-8")
        self.assertLess(code.index("multiprocessing.freeze_support()"), code.index('["--child"]'))

    def test_whisper_gives_its_memory_back_when_nobody_talks(self):
        from unittest import mock
        from deepdive import voice
        now, made = [0.0], []

        def nap(seconds):
            now[0] += seconds
            if now[0] == 300:  # somebody says something in between
                with voice._loading:
                    voice._load()
        with mock.patch.object(voice, "_whisper", None), mock.patch.object(voice, "_used", 0.0), \
                mock.patch.object(voice, "_model_class", lambda: lambda *a, **k: made.append(a) or "model"), \
                mock.patch.object(voice, "threading") as threads, mock.patch.object(voice.time, "sleep", nap), \
                mock.patch.object(voice.time, "monotonic", lambda: now[0]):
            self.assertEqual(voice._load(), "model")
            self.assertEqual(voice._load(), "model")
            threads.Thread.assert_called_once()
            threads.Thread.call_args.kwargs["target"]()  # its own thread, run here
            self.assertEqual((voice._whisper, now[0], len(made)), (None, 960, 1))
            voice._load()
            self.assertEqual(len(made), 2)

    def test_whisper_does_not_take_a_lock_between_processes(self):
        from deepdive import voice
        try:
            voice._model_class()
            import tqdm
        except ImportError:
            self.skipTest("Whisper is not installed")
        import threading
        self.assertIsInstance(tqdm.tqdm.get_lock(), type(threading.RLock()))

    def second_copy(self, running, listed=""):
        """What a second copy does. running(show, state) plays the first one; state["held"] is its lock."""
        import tempfile
        import types
        from unittest import mock
        from deepdive import app
        state, home, killed = {"held": True}, pathlib.Path(tempfile.mkdtemp()), []

        def flock(*_):
            if state["held"]:
                raise BlockingIOError

        def sleep(_):
            running(home / "show", state)

        def kill(pid, _):
            killed.append(pid)
            state["held"] = False

        fake = types.SimpleNamespace(flock=flock, LOCK_EX=2, LOCK_NB=4)
        with modules(fcntl=fake), mock.patch.object(app, "HOME", home), \
                mock.patch.object(app, "SHOW", home / "show"), mock.patch.object(app, "PATIENCE", 0.05), \
                mock.patch.object(app.time, "sleep", sleep), mock.patch.object(app.os, "kill", kill), \
                mock.patch("signal.SIGKILL", 9, create=True), \
                mock.patch.object(app, "holders", lambda written, real=app.holders: real(written, listed)):
            runs = app.mac_only_copy()
            app.mac_only_copy.held.close()
        return runs, killed

    OLD = "  812 02:10:44 /Applications/Deepdive.app/Contents/MacOS/Deepdive\n"

    def test_a_second_copy_steps_aside(self):
        self.assertEqual(self.second_copy(lambda show, state: show.unlink(missing_ok=True), self.OLD), (False, []))

    def test_a_copy_that_was_just_closing_is_waited_for(self):
        self.assertEqual(self.second_copy(lambda show, state: state.update(held=False), self.OLD), (True, []))

    def test_a_copy_that_no_longer_answers_is_replaced(self):
        self.assertEqual(self.second_copy(lambda show, state: None, self.OLD), (True, [812]))

    def test_a_copy_that_is_still_starting_is_left_alone(self):
        young = "  812 00:09 /Applications/Deepdive.app/Contents/MacOS/Deepdive\n"
        self.assertEqual(self.second_copy(lambda show, state: None, young), (False, []))

    def test_only_deepdive_is_ever_ended(self):
        from deepdive import app
        listed = self.OLD + ("  813 02:10:43 /Applications/Deepdive.app/Contents/MacOS/Deepdive --child pet\n"
                             "  900 1-02:10:43 /usr/bin/vim deepdive.txt\n  901 05:00 /Applications/Safari.app/Contents/MacOS/Safari\n")
        self.assertEqual(app.holders("", listed), [812])
        self.assertEqual(app.holders("812", listed), [812])
        self.assertEqual(app.holders("901", listed), [])  # the number was given to another program since


class MacQuit(unittest.TestCase):
    def test_a_call_that_is_never_answered_does_not_keep_it_running(self):
        """The window library answers the Quit button after the window is gone, and waits for ever."""
        import subprocess
        import sys
        code = ("import threading, types; from deepdive import app\n"
                "threading.Thread(target=threading.Semaphore(0).acquire).start()\n"
                "nothing = types.SimpleNamespace(stop=lambda: None, close=lambda: None)\n"
                "app.gone(types.SimpleNamespace(stop_flag=threading.Event(), speaker=nothing, busy=lambda: False), nothing)")
        done = subprocess.run([sys.executable, "-c", code], timeout=60, cwd=pathlib.Path(__file__).parent.parent)
        self.assertEqual(done.returncode, 0)

    def test_it_ends_even_when_closing_goes_wrong(self):
        import subprocess
        import sys
        for stop in ("lambda: 1 / 0", "threading.Semaphore(0).acquire"):  # fails, hangs
            code = ("import threading, types; from deepdive import app\n"
                    "threading.Thread(target=threading.Semaphore(0).acquire).start()\n"
                    f"c = types.SimpleNamespace(stop_flag=threading.Event(), busy=lambda: False, speaker=types.SimpleNamespace(stop={stop}))\n"
                    "app.gone(c, types.SimpleNamespace(close=lambda: None))")
            done = subprocess.run([sys.executable, "-c", code], timeout=60, capture_output=True,
                                  cwd=pathlib.Path(__file__).parent.parent)
            self.assertEqual(done.returncode, 0, stop)

    def test_quit_in_the_dock_ends_it(self):
        import types
        from deepdive import app

        class AppDelegate:  # the window library's: it closes the window, which only hides ours
            def applicationShouldTerminate_(self, _):
                return 0

        view, left, shown = types.SimpleNamespace(AppDelegate=AppDelegate), [], threading.Event()
        with modules(**{"webview.platforms.cocoa": types.SimpleNamespace(BrowserView=view)}):
            app.answer_the_dock(lambda: left.append(True), shown.set)
        self.assertEqual(view.AppDelegate().applicationShouldTerminate_(None), 1)
        self.assertEqual(left, [True])
        self.assertFalse(view.AppDelegate().applicationShouldHandleReopen_hasVisibleWindows_(None, False))
        self.assertTrue(shown.wait(3))  # opened again from the Dock: the window comes back

    def test_hiding_hands_the_keyboard_back_on_a_mac(self):
        import types
        from unittest import mock
        from deepdive import app
        gone = mock.Mock(isTerminated=lambda: True)
        there = mock.Mock(isTerminated=lambda: False, isHidden=lambda: False)
        for active, other, refused in ((True, None, False), (True, gone, False), (True, there, False), (True, there, True),
                                       (False, there, False)):
            there.reset_mock()
            state = {"active": active}
            mac = mock.Mock(isActive=lambda: state["active"], isHidden=lambda: True, windows=lambda: [])
            there.activateFromApplication_options_.side_effect = lambda *_: state.update(active=refused)
            kit = types.SimpleNamespace(NSApplication=types.SimpleNamespace(sharedApplication=lambda: mac),
                                        NSRunningApplication=mock.Mock())
            tools = types.SimpleNamespace(AppHelper=types.SimpleNamespace(callAfter=lambda do: do(), callLater=lambda _, do: do()))
            with modules(AppKit=kit, PyObjCTools=tools), mock.patch.object(app, "came_from", other):
                app.step_back()
                # another app is in front already: leave it there
                self.assertEqual(there.activateFromApplication_options_.called, active and other is there)
                self.assertEqual(mac.hide_.called, active and (other is not there or refused))
                app.come_forward()
            mac.unhide_.assert_called_once()
            mac.activate.assert_called_once()

    def test_it_knows_which_app_the_person_came_from(self):
        import os
        import types
        from unittest import mock
        from deepdive import app
        made = lambda pid, kind=0: mock.Mock(activationPolicy=lambda: kind, processIdentifier=lambda: pid)
        editor, browser, ours, icon = made(1), made(2), made(os.getpid()), made(3, 1)
        watching = []
        centre = types.SimpleNamespace(addObserverForName_object_queue_usingBlock_=lambda *a: watching.append(a[3]))
        space = types.SimpleNamespace(frontmostApplication=lambda: editor, notificationCenter=lambda: centre)
        kit = types.SimpleNamespace(NSWorkspace=types.SimpleNamespace(sharedWorkspace=lambda: space),
                                    NSWorkspaceDidActivateApplicationNotification="front")
        with modules(AppKit=kit), mock.patch.object(app, "came_from", None):
            app.remember_the_app()
            self.assertIs(app.came_from, editor)
            for front, expected in ((ours, editor), (browser, browser), (icon, browser), (ours, browser)):
                watching[0](types.SimpleNamespace(userInfo=lambda: {"NSWorkspaceApplicationKey": front}))
                self.assertIs(app.came_from, expected)


class Start(unittest.TestCase):
    def test_the_app_starts_without_what_only_its_helpers_use(self):
        import subprocess
        import sys
        out = subprocess.run([sys.executable, "-c", "import sys, deepdive.app; print('tkinter' in sys.modules)"],
                             capture_output=True, text=True, timeout=60, cwd=pathlib.Path(__file__).parent.parent)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_the_drawing_helper_starts_when_it_is_needed(self):
        from unittest import mock
        from deepdive import overlay
        with mock.patch.object(overlay, "child", return_value=None) as child:
            pointer = overlay.Pointer()
            pointer.hide()
            child.assert_not_called()
            pointer.show(1, 2)
            pointer.start()
            child.assert_called_once()

    def test_the_icon_draws_so_a_second_helper_is_not_started(self):
        from unittest import mock
        from deepdive import overlay
        sent = []
        with mock.patch.object(overlay, "child", return_value=None) as child:
            pointer = overlay.Pointer()
            pointer.pet = mock.Mock(send=lambda **m: sent.append(m), alive=lambda: True)
            self.assertFalse(pointer.hide())  # nothing to hide: the picture needs no wait
            pointer.show(1, 2, "Here")
            pointer.draw("circle", [5, 6, 20])
            self.assertTrue(pointer.hide())
            self.assertFalse(pointer.hide())
            child.assert_not_called()
            pointer.pet.alive = lambda: False  # the icon's process ended
            pointer.show(1, 2)
            child.assert_called_once()
        self.assertEqual(sent, [{"shape": "ring", "at": [1, 2], "label": "Here"},
                                {"shape": "circle", "at": [5, 6, 20], "label": ""}, {"hide": True}])

    def test_the_glass_icon_stands_still_unless_something_changes(self):
        """Its picture was made again 22 times a second, all day."""
        from deepdive import tile
        for mood in ("idle", "happy", "love", "shy", "sleeping", "oops", "surprised", "thinking"):
            for i in range(0, 40, 1 if mood == "idle" else 7):
                same = tile.frame(mood, i, 40)
                self.assertEqual(tile.render(mood, i / 40, 60).tobytes(), tile.render(mood, same / 40, 60).tobytes(), (mood, i))
        self.assertEqual(len({tile.frame("idle", i, 40) for i in range(40)}), 3)  # as it is, and two for the blink

    def test_a_model_is_kept_until_the_settings_change(self):
        """Its connection stays open, and Claude's library takes seconds to load."""
        import tempfile
        from unittest import mock
        from deepdive import app
        c = app.Controller(None, lambda *_: None, None, pathlib.Path(tempfile.mkdtemp()))
        c.key = "k"
        with mock.patch.object(app.models, "make", side_effect=lambda *what: list(what)) as make:
            c.settings.update(provider="Gemini", model="gemini-3.8-flash")
            c.prepare()
            first = c._model()
            self.assertIs(first, c._model())
            make.assert_called_once()
            c.settings["model"] = "gemini-3.5-flash-lite"
            self.assertIsNot(first, c._model())
            c.key = "another"
            self.assertEqual(c._model(), ["Gemini", "gemini-3.5-flash-lite", "another"])

    def test_an_answer_is_shown_while_it_is_written(self):
        import tempfile
        from unittest import mock
        from deepdive import app
        shown = []
        c = app.Controller(None, lambda *what: shown.append(what), None, pathlib.Path(tempfile.mkdtemp()))
        with mock.patch.object(app.time, "monotonic", side_effect=[10, 10, 10.01, 10.2, 10.2]):
            for words in ("It op", "It opens", "It opens at 7"):
                c.saying(words)
        self.assertEqual(shown, [("saying", "It op"), ("saying", "It opens at 7")])  # not for every single letter
        c.tucked = True
        c.saying("It opens at 7:45")
        self.assertEqual((len(shown), c.said), (2, []))


class SavedKey(unittest.TestCase):
    """A Mac asks for the password before it hands out a key, and the window used to wait for that."""

    def controller(self, stored):
        import tempfile
        from unittest import mock
        from deepdive import app
        asked = []

        def keychain(provider, value=None):
            asked.append((provider, value))
            if value is not None:
                stored[provider] = value
            return stored.get(provider, "") if value is None else ""

        patch = mock.patch.object(app, "keychain", keychain)
        patch.start()
        self.addCleanup(patch.stop)
        c = app.Controller(None, lambda *_: None, None, pathlib.Path(tempfile.mkdtemp()))
        c.desk = type("D", (), {"missing_permissions": lambda self: []})()
        c.settings.update(provider="Gemini", remember_key=True)
        return c, asked

    def test_the_window_does_not_wait_for_the_keychain(self):
        c, asked = self.controller({"Gemini": "k"})
        self.assertTrue(c.state()["has_key"])
        self.assertEqual(asked, [])

    def test_it_is_asked_for_once(self):
        c, asked = self.controller({"Gemini": "k"})
        self.assertEqual([c.saved_key(), c.saved_key()], ["k", "k"])
        self.assertEqual(len(asked), 1)

    def test_a_missing_key_is_reported_once_that_is_known(self):
        c, _ = self.controller({})
        self.assertEqual(c.saved_key(), "")
        self.assertFalse(c.state()["has_key"])

    def test_other_settings_do_not_write_the_key_again(self):
        c, asked = self.controller({})
        c.save({"key": "new"})
        self.assertEqual(c.saved_key(), "new")
        before = len(asked)
        c.save({"mode": "teach"})
        self.assertEqual(len(asked), before)


class Certificates(unittest.TestCase):
    def run_on_a_mac(self, env, **fakes):
        import os
        import sys
        from unittest import mock
        from deepdive import __main__ as main
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.dict(os.environ, env, clear=True), \
                modules(**fakes), mock.patch("os.path.exists", return_value=True):
            main.certificates()
            return os.environ.get("SSL_CERT_FILE")

    def test_the_mac_itself_judges_connections(self):
        from unittest import mock
        truststore = mock.Mock()
        self.assertIsNone(self.run_on_a_mac({}, truststore=truststore))
        truststore.inject_into_ssl.assert_called_once()

    def test_without_that_it_uses_the_list_macos_keeps(self):
        self.assertEqual(self.run_on_a_mac({}, truststore=None), "/etc/ssl/cert.pem")
        self.assertEqual(self.run_on_a_mac({"SSL_CERT_FILE": "/mine.pem"}, truststore=None), "/mine.pem")

    def test_gemini_calls_a_wrong_key_a_bad_request(self):
        from deepdive import models
        wrong = models.ProviderError(400, '{"error": {"code": 400, "message": "Please pass a valid API key"}}')
        self.assertIn("didn't accept the key", models.explain(wrong, "Gemini"))
        self.assertIn("image", models.explain(models.ProviderError(400, "image too large"), "Gemini"))

    def test_a_certificate_problem_is_not_called_a_missing_internet_connection(self):
        import contextlib
        import io
        import socket
        import ssl
        import urllib.error
        from deepdive import models
        bad = ssl.SSLCertVerificationError(1, "CERTIFICATE_VERIFY_FAILED")
        wrapped = type("APIConnectionError", (Exception,), {})("Connection error.")
        wrapped.__cause__ = bad
        with contextlib.redirect_stderr(io.StringIO()) as log:
            for error in (bad, urllib.error.URLError(bad), wrapped):
                self.assertIn("didn't trust the connection", models.explain(error, "Gemini"))
            for error in (urllib.error.URLError(socket.gaierror(8, "no name")), socket.gaierror(8, "no name"), TimeoutError()):
                self.assertIn("internet connection", models.explain(error, "Gemini"))
        self.assertIn("CERTIFICATE_VERIFY_FAILED", log.getvalue())


class MacLayers(unittest.TestCase):
    def test_everything_we_draw_floats_above_the_apps(self):
        """Tk does that for the first window only: in 0.6.10 rings were behind the app in front, answers for longer."""
        import types
        from unittest import mock
        from deepdive import layer
        for level in (19, 26, 101):
            sheet = mock.Mock(title=lambda: "Deepdive drawing", level=lambda: 0)
            other = mock.Mock(title=lambda: "Deepdive pet")
            app = types.SimpleNamespace(windows=lambda: [other, sheet])
            kit = types.SimpleNamespace(NSApplication=types.SimpleNamespace(sharedApplication=lambda: app), NSColor=mock.Mock())
            made = object.__new__(layer.Layer)
            made.__dict__.update(window=mock.Mock(title=lambda: "Deepdive drawing"), paper=None, click_through=True, level=level)
            with modules(AppKit=kit, Quartz=mock.Mock()):
                made._mac_paint((10, 10), "picture")
                sheet.setLevel_.assert_called_once_with(level)
                sheet.level = lambda: level
                made._mac_paint((10, 10), "picture")
                sheet.setLevel_.assert_called_once_with(level)
            other.setLevel_.assert_not_called()


class MacPhotos(unittest.TestCase):
    def test_an_empty_top_of_the_window_is_noticed(self):
        import importlib.util
        from PIL import Image, ImageDraw
        path = pathlib.Path(__file__).parent.parent / "packaging" / "tap.py"
        spec = importlib.util.spec_from_file_location("tap", path)
        tap = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tap)
        for scale in (1, 2):  # an ordinary screen, and one with twice the dots
            photo = Image.new("RGB", (1024 * scale, 768 * scale), (224, 241, 246))
            box = (302, 31, 420, 680)
            self.assertFalse(tap.drawn(photo, box, scale)[0])
            draw = ImageDraw.Draw(photo)
            draw.rectangle([v * scale for v in (302, 200, 722, 290)], fill=(80, 200, 225))
            self.assertFalse(tap.drawn(photo, box, scale)[0])  # water, but no Dip
            draw.rectangle([v * scale for v in (430, 115, 630, 150)], fill=(35, 50, 55))
            self.assertTrue(tap.drawn(photo, box, scale)[0])


class Logs(unittest.TestCase):
    def test_earlier_runs_are_kept(self):
        import tempfile
        from unittest import mock
        from deepdive import __main__ as main
        with tempfile.TemporaryDirectory() as home, mock.patch("pathlib.Path.home", return_value=pathlib.Path(home)):
            for words in ("one", "", "two", "three", "four", "five", ""):  # a run with nothing to say pushes nothing out
                with main.log() as f:
                    f.write(words)
            folder = pathlib.Path(home) / ".deepdive"
            self.assertEqual({p.name: p.read_text() for p in folder.iterdir()},
                             {"deepdive.log": "", "deepdive.1.log": "five", "deepdive.2.log": "four", "deepdive.3.log": "three"})

    def test_opening_it_again_while_it_runs_loses_nothing(self):
        import tempfile
        from unittest import mock
        from deepdive import __main__ as main
        with tempfile.TemporaryDirectory() as home, mock.patch("pathlib.Path.home", return_value=pathlib.Path(home)):
            for words in ("one", "two"):
                with main.log() as f:
                    f.write(words)
            with main.log() as running:
                running.write("running\n")
                for _ in range(4):
                    main.log().close()
                running.write("still\n")
            kept = {p.read_text() for p in (pathlib.Path(home) / ".deepdive").iterdir()}
            self.assertLessEqual({"one", "two", "running\nstill\n"}, kept)


class BlockedFile(unittest.TestCase):
    def test_claude_works_where_windows_blocks_jiter(self):
        """Smart App Control refuses its unsigned library, and with it the whole Claude library used to fail."""
        code = ("import sys, importlib.abc\n"
                "class Block(importlib.abc.MetaPathFinder):\n"
                "    def find_spec(self, name, *a):\n"
                "        if name.split('.')[0] == 'jiter': raise ImportError('An Application Control policy has blocked this file.')\n"
                "sys.meta_path.insert(0, Block())\n"
                "from deepdive import models\n"
                "models.Claude('claude-opus-5-5', 'k')\n"
                "import anthropic.lib.streaming._beta_messages, jiter\n"
                "print(jiter.from_json(b'{\"a\": 1}', partial_mode='trailing-strings'))")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=100)
        self.assertEqual(out.stdout.strip(), "{'a': 1}", out.stderr[-800:])


class Water(unittest.TestCase):
    def test_the_title_can_always_be_read(self):
        """The title is white in the water and dark above it. A waterline running through it leaves neither."""
        code = (pathlib.Path(__file__).parent.parent / "deepdive" / "ui" / "sea.js").read_text(encoding="utf-8")
        table = code[code.index("const HOME"):code.index("window.Sea")]
        lines = [int(n) for n in re.findall(r"\[(-?\d+), [\d.]+[,\]]", table)]
        self.assertGreater(len(lines), 14)
        self.assertEqual([n for n in lines if 15 < n < 45], [])

    def test_dead_graphics_never_stop_the_window(self):
        """They hand out a WebGL context on which createShader returns null, and the next call throws. That ended the
        script of the whole window on an Intel Mac, up to 0.6.10."""
        ui = pathlib.Path(__file__).parent.parent / "deepdive" / "ui"
        sea, mask = ((ui / name).read_text(encoding="utf-8") for name in ("sea.js", "mask.js"))
        self.assertRegex(sea, r"failing = [^\n]*try \{ step\(\.\.\.on\); \} catch \{ flat\(\);")
        self.assertRegex(sea, r"build = failing\(\(\) => \{[\s\S]*?gl\.shaderSource[\s\S]*?failing\(\(\) => ready\(")
        self.assertRegex(mask, r"gl\.createShader\(kind\);\s+if \(!s\) return null;")
        self.assertNotIn("HIGH_FLOAT).precision", mask)  # null there

    def test_settings_is_drawn_whole_on_macos_26(self):
        """It redraws only part of a page that turns visible, so a closed page is see-through and inert instead."""
        css = (pathlib.Path(__file__).parent.parent / "deepdive" / "ui" / "app.css").read_text(encoding="utf-8")
        closed = re.search(r"^\.over \{.*?\}", css, re.M)[0]
        self.assertNotIn("visibility", closed)
        self.assertIn("pointer-events: none", closed)


if __name__ == "__main__":
    unittest.main()
