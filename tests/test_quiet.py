"""Work in the background: what can't be done without mouse and keyboard is tried another way, and never ends the request.
And finding an app on a Mac by the name people use."""
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from deepdive import core, desktop  # noqa: E402
from deepdive.access import Element  # noqa: E402
from tests.test_core import FakeDesktop, Scripted, agent  # noqa: E402
from tests.test_scope import TwoApps  # noqa: E402


class InTheBackground(unittest.TestCase):
    def setUp(self):
        self.desk = TwoApps()
        self.desk.aim("", True, 1)
        whole, button = Element("group", "Sheet", (0, 0, 100, 100), 1), Element("button", "Save", (10, 10, 30, 20), 1)
        self.desk.elements = lambda w, h: [whole, button]

    def test_a_click_on_a_spot_presses_the_button_there(self):
        """The picture is twice as large as the screen here."""
        self.desk.run(core.Command("click", [40, 30, "Save"]), 400, 200)
        self.assertEqual((self.desk.access.did, self.desk.clicks), ([("press", "Save")], []))

    def test_what_needs_the_mouse_or_the_keyboard_is_a_miss(self):
        for line in ('type "x"', "press enter", "drag 1 1 5 5", 'click 20 15 "Save" double', 'click 190 90 "nothing there"'):
            with self.assertRaises(desktop.Missed, msg=line):
                self.desk.run(core.parse(line), 200, 100)
        self.assertEqual(self.desk.access.did, [])

    def test_a_button_that_refuses_is_a_miss(self):
        self.desk.access.press = lambda el: False
        with self.assertRaises(desktop.Missed):
            self.desk.press_element(Element("button", "Save", (10, 10, 30, 20), 1))

    def test_an_app_that_was_closed_since_does_not_end_the_request(self):
        self.desk.windows = lambda: [("Chat", "chat", (50, 0, 100, 100), 2)]
        self.desk.picture = lambda: desktop.Image.new("RGB", (200, 100), "white")
        self.desk.capture()
        self.assertEqual((self.desk.only, self.desk.target), ("", None))

    def test_an_app_the_user_shares_alone_is_never_widened_to_the_whole_screen(self):
        self.desk.aim("EXCEL", True, 1)
        self.desk.windows = lambda: [("Chat", "chat", (50, 0, 100, 100), 2)]
        with self.assertRaises(RuntimeError):
            self.desk.capture()

    def test_the_model_is_told(self):
        for quiet in (True, False):
            model = Scripted("done\n")
            asked, stream = [], model.stream
            model.stream = lambda system, text, png: asked.append(text) or stream(system, text, png)
            a, desk, _ = agent(model, live=True)
            desk.background = quiet
            a.run("open discord and say hello")
            self.assertEqual(core.QUIET in asked[0], quiet)


class MacApps(unittest.TestCase):
    """`open -a` knows an app only by its whole name: not "chrome", "vs code" or "the discord app"."""

    def launch(self, name, apps):
        ran = []

        def run(what, **_):
            ran.append(what)
            known = what[1] != "-a" or what[2].lower() in (a[0].lower() for a in apps)
            return types.SimpleNamespace(returncode=0 if known else 1)
        mac = desktop.Mac.__new__(desktop.Mac)
        mac.front, mac.arrive, mac.installed = lambda: 1, lambda before, name: ran.append(name), lambda: apps
        with mock.patch("subprocess.run", run):
            mac.launch(name)
        return ran

    def test_the_names_people_use(self):
        apps = [(n, f"/Applications/{n}.app") for n in ("Google Chrome", "Discord", "Visual Studio Code", "Spotify")]
        for said, app in (("chrome", "Google Chrome"), ("the Discord app", "Discord"), ("vs code", "Visual Studio Code")):
            self.assertEqual(self.launch(said, apps)[1:], [["open", f"/Applications/{app}.app"], app], said)
        self.assertEqual(self.launch("Spotify", apps), [["open", "-a", "Spotify"], "Spotify"])
        with self.assertRaises(desktop.Missed):
            self.launch("Telegram", apps)

    def test_where_apps_are(self):
        home = pathlib.Path(tempfile.mkdtemp())
        for path in ("Chat.app/Contents/Helper.app", "Tools/Clock.app", "notes.txt"):
            (home / "Applications" / path).mkdir(parents=True)
        with mock.patch("pathlib.Path.home", return_value=home):
            found = desktop.Mac.installed(None)
        self.assertEqual({n for n, p in found if str(home) in p}, {"Chat", "Clock"})


if __name__ == "__main__":
    unittest.main()
