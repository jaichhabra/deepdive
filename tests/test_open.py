"""Opening the window: the shortcut that works in every app, starting with the computer, and the check-up in Settings."""
import os
import pathlib
import plistlib
import re
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

from deepdive import app, doctor, hotkey, startup
from tests.test_launch import modules

ROOT = pathlib.Path(__file__).parent.parent


def controller(test, **settings):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    c = app.Controller(mock.Mock(), mock.Mock(), mock.Mock(), pathlib.Path(folder.name))
    c.settings.update(settings)
    c.pet = mock.Mock(alive=lambda: True)
    c.window_shown = mock.Mock()
    return c


class Key(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_listens_tells_and_lets_go(self):
        import ctypes
        pressed, codes = threading.Event(), {"d": 0x87, "space": 0x86}  # F24 and F23: no keyboard here has them
        one, two = hotkey.Shortcut(pressed.set, codes), hotkey.Shortcut(lambda: None, codes)
        self.addCleanup(one.drop)
        self.addCleanup(two.drop)
        self.assertTrue(one.use("Ctrl+Alt+D"))
        self.assertFalse(two.use("Ctrl+Alt+D"))  # taken, and it says so
        self.assertTrue(two.use("Ctrl+Alt+Space"))
        ctypes.windll.user32.PostThreadMessageW(one.thread, 0x312, 1, 0)  # what Windows sends when it is pressed
        self.assertTrue(pressed.wait(3))
        self.assertTrue(one.use("Off"))
        self.assertTrue(two.use("Ctrl+Alt+D"))  # free again

    def test_it_opens_brings_forward_and_hides(self):
        c = controller(self)
        c.tucked = True
        c.key_pressed()
        self.assertEqual((c.tucked, c.window_shown.call_args.args), (False, (True,)))
        c.key_pressed()  # open, but another app is in front of it
        self.assertEqual((c.tucked, c.window_shown.call_args.args), (False, (True,)))
        c.in_front = lambda: True
        c.key_pressed()
        self.assertEqual((c.tucked, c.window_shown.call_args.args), (True, (False,)))

    def test_changing_it_in_settings_counts_at_once(self):
        c = controller(self)
        c.open_key = mock.Mock(use=lambda name: name == "Off")
        self.assertTrue(c.save({"open_key": "Ctrl+Alt+Space"})["key_taken"])
        self.assertFalse(c.save({"open_key": "Off"})["key_taken"])

    def test_the_window_offers_what_there_is(self):
        self.assertIn(app.DEFAULTS["open_key"], hotkey.KEYS)
        script = (ROOT / "deepdive" / "ui" / "app.js").read_text(encoding="utf-8")
        offered = re.search(r'for \(const key of \[(.*?)\]\) \$\("open_key"\)', script)[1]
        self.assertEqual(re.findall(r'"([^"]+)"', offered), list(hotkey.KEYS))


class Start(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = pathlib.Path(folder.name)

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_shortcut(self):
        with mock.patch.dict(os.environ, APPDATA=str(self.home)), mock.patch.object(startup, "_switched_off", return_value=False) as off:
            self.assertFalse(startup.on())
            startup.switch(True)
            self.assertTrue(startup.on())
            off.assert_any_call(forget=True)  # a yes here counts more than an old no in Task Manager
            link = startup.place().read_bytes().decode("utf-16-le", "ignore") + startup.place().read_bytes()[1:].decode("utf-16-le", "ignore")
            self.assertIn("-m deepdive --hidden", link)
            off.return_value = True
            self.assertFalse(startup.on())
            startup.switch(False)
            startup.switch(False)  # off already
            self.assertFalse(startup.place().exists())

    def test_mac_file(self):
        with mock.patch.object(startup, "MAC", True), mock.patch.object(pathlib.Path, "home", lambda: self.home):
            startup.switch(True)
            made = plistlib.loads(startup.place().read_bytes())
            self.assertEqual((made["Label"], made["RunAtLoad"], made["ProgramArguments"][1:]), ("app.deepdive.desktop", True, ["-m", "deepdive", "--hidden"]))
            self.assertTrue(startup.on())
            bundle = lambda path: types.SimpleNamespace(NSBundle=types.SimpleNamespace(mainBundle=lambda: types.SimpleNamespace(bundlePath=lambda: path)))
            with mock.patch.object(startup.sys, "frozen", True, create=True):
                with modules(AppKit=bundle("/Applications/Deepdive.app")):
                    startup.switch(True)
                    self.assertEqual(plistlib.loads(startup.place().read_bytes())["ProgramArguments"],
                                     ["/usr/bin/open", "-g", "-a", "/Applications/Deepdive.app", "--args", "--hidden"])
                for gone in ("/Volumes/Deepdive/Deepdive.app", "/private/var/folders/x/AppTranslocation/y/d/Deepdive.app"):
                    with modules(AppKit=bundle(gone)), self.assertRaisesRegex(RuntimeError, "Applications"):
                        startup.switch(True)

    def test_the_mac_name_is_the_one_the_app_is_built_with(self):
        self.assertIn(f'identifier={startup.BUNDLE}"', (ROOT / "packaging" / "build.py").read_text(encoding="utf-8"))

    def test_a_problem_is_said_in_words(self):
        c = controller(self)
        with mock.patch.object(startup, "switch", side_effect=RuntimeError("Drag it there first.")):
            self.assertEqual(c.start_with(True), "That didn't work. Drag it there first.")
        with mock.patch.object(startup, "switch"):
            self.assertEqual(c.start_with(True), "")

    def test_uninstalling_takes_it_along(self):
        self.assertIn("startup.switch(False)", (ROOT / "deepdive" / "uninstall.py").read_text(encoding="utf-8"))


class CheckUp(unittest.TestCase):
    def test_it_leaves_a_running_request_alone(self):
        c = controller(self)
        c.desk = types.SimpleNamespace(only="Excel", target=5)
        c.saved_key = lambda: "k"
        with mock.patch.object(doctor, "checks", return_value=[(True, "Seeing the screen", "works")]) as checks:
            found = c.check()
        desk, key = checks.call_args.args
        self.assertEqual((desk.only, desk.target, key), ("", None, "k"))
        self.assertEqual((c.desk.only, c.desk.target), ("Excel", 5))
        self.assertEqual(found["lines"], [(True, "Seeing the screen", "works")])
        self.assertIn("Everything looks ready.", found["text"])

    def test_what_is_shared_says_nothing_about_who_you_are(self):
        home = str(pathlib.Path.home())
        name = pathlib.Path.home().name
        text = doctor.clean(f'File "{home}\\x.py", {home.replace(chr(92), "/")}/y, C:\\\\Users\\\\{name}\\\\z; by {name}; '
                            "sk-" "ant-api03-abcDEF_123456 AIzaSyA1234567890 key=abcdef123456 ann.b+c@mail.example.com")
        for secret in (home, home.replace("\\", "/"), "api03-abc", "SyA123", "abcdef123456", "ann.b", "mail.example"):
            self.assertNotIn(secret, text)
        if len(name) > 2:
            self.assertNotIn(name, text)
        self.assertIn("~", text)

    def test_the_shared_words_have_the_end_of_the_log_and_no_microphone_name(self):
        found = [(None, "Deepdive", "0.7.0"), (False, "Key", "none saved"), (True, "Microphone", "Ann's AirPods")]
        with mock.patch.object(doctor, "logs", return_value=["old\n", "line one\n\nTraceback: it broke\n"]):
            shared, own = doctor.words(found, share=True), doctor.words(found)
        self.assertIn("!!  Key: none saved", shared)
        self.assertIn("1 thing to fix", shared)
        self.assertTrue(shared.endswith("old\nline one\nTraceback: it broke"))
        self.assertNotIn("Ann", shared)
        self.assertIn("Ann's AirPods", own)
        self.assertNotIn("it broke", own)

    def test_reporting_only_opens_the_page(self):
        c = controller(self)
        c.report()
        c.desk.open_url.assert_called_once_with("https://github.com/jaichhabra/deepdive/issues/new")


if __name__ == "__main__":
    unittest.main()
