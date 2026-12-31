"""The window before its page is there: never empty, and the prepared drawing is kept from one start to the next."""
import contextlib
import io
import pathlib
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

from deepdive import cover, tile

UI = pathlib.Path(cover.__file__).parent / "ui"


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = pathlib.Path(folder.name) / ".deepdive"  # not there yet on a new computer

    def test_the_next_start_finds_what_this_one_prepared(self):
        folder = cover.kept(self.home)
        (folder / "EBWebView").mkdir()
        (folder / "starting").unlink()  # the page was reached
        self.assertEqual(cover.kept(self.home), folder)
        self.assertTrue((folder / "EBWebView").exists())

    def test_after_a_start_that_never_reached_the_page_it_begins_anew(self):
        folder = cover.kept(self.home)
        (folder / "EBWebView").mkdir()
        self.assertEqual(cover.kept(self.home), folder)
        self.assertEqual([p.name for p in folder.iterdir()], ["starting"])
        self.assertEqual([p.name for p in self.home.iterdir()], ["window"])

    @unittest.skipUnless(sys.platform == "win32", "only Windows keeps the folder, and refuses to remove an open file")
    def test_a_folder_in_use_is_left_alone(self):
        """Windows refuses a second browser with other settings there, and the window stayed empty for good."""
        folder = cover.kept(self.home)
        (folder / "EBWebView").mkdir()
        with open(folder / "EBWebView" / "lockfile", "w"):
            self.assertIsNone(cover.kept(self.home))
        self.assertTrue((folder / "EBWebView" / "lockfile").exists())

    def test_after_a_power_cut_the_folder_is_used_again(self):
        """The browser's file stays there then, and looked as if one was running in it for ever."""
        folder = cover.kept(self.home)
        (folder / "EBWebView").mkdir()
        (folder / "starting").unlink()
        (folder / "EBWebView" / "lockfile").touch()
        self.assertEqual(cover.kept(self.home), folder)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["EBWebView", "starting"])

    def test_a_folder_that_cannot_be_made_does_not_stop_the_start(self):
        self.home.mkdir()
        (self.home / "window").write_text("a file")
        self.assertIsNone(cover.kept(self.home))


class Fake(cover.Cover):
    def __init__(self):
        events = types.SimpleNamespace()
        for name in ("before_show", "loaded"):  # += on one of the library's events adds a function
            setattr(events, name, type("Event", (), {"__iadd__": lambda self, f: self})())
        super().__init__(types.SimpleNamespace(events=events, native=None))
        self.panel, self.wrote, self.gone = "panel", [], []
        self.on_its_thread = lambda act: act()
        self.write, self.remove = self.wrote.append, self.gone.append


class TheCover(unittest.TestCase):
    def setUp(self):
        self.cover = Fake()

    def test_it_goes_once(self):
        self.cover.seen()
        self.cover.seen()
        self.assertEqual(self.cover.gone, ["panel"])

    def test_it_goes_by_itself_but_only_once_the_window_could_be_seen(self):
        looks = iter([False] * 6 + [True] * 100)
        self.cover.on_screen = lambda: next(looks)
        with mock.patch("deepdive.cover.time.sleep") as slept:
            self.cover.lift_anyway(1.0)
        self.assertEqual(self.cover.gone, ["panel"])
        self.assertGreaterEqual(slept.call_count, 5 + 5)

    def test_a_long_start_says_so(self):
        with mock.patch("deepdive.cover.time.sleep") as slept:
            self.cover.talk()
        self.assertEqual(self.cover.wrote, [text for _, text in cover.SAYS])
        self.assertGreater(slept.call_args[0][0], 14)

    def test_a_quick_start_says_nothing(self):
        with mock.patch("deepdive.cover.time.sleep", lambda s: self.cover.seen()):
            self.cover.talk()
        self.assertEqual(self.cover.wrote, [])

    def test_a_failed_one_says_what_to_do_and_nothing_after_that(self):
        self.cover.browser(None, types.SimpleNamespace(IsSuccess=False))
        with mock.patch("deepdive.cover.time.sleep"):
            self.cover.talk()
        self.assertEqual(self.cover.wrote, [cover.BROKEN])

    def test_the_log_says_which_part_was_slow(self):
        start = self.cover.times[0][1]
        self.cover.times += [("browser", start + 40), ("page", start + 41)]
        with mock.patch("deepdive.cover.time.monotonic", lambda: start + 54), contextlib.redirect_stderr(io.StringIO()) as log:
            self.cover.seen()
        self.assertEqual(log.getvalue().strip(), "window: slow start, browser 40.0 s, page 1.0 s, picture 13.0 s")

    def test_what_is_typed_is_not_kept_by_the_browser(self):
        settings = types.SimpleNamespace(IsGeneralAutofillEnabled=True)
        self.cover.browser(types.SimpleNamespace(CoreWebView2=types.SimpleNamespace(Settings=settings)),
                           types.SimpleNamespace(IsSuccess=True))
        self.assertFalse(settings.IsGeneralAutofillEnabled)


class ThePage(unittest.TestCase):
    def test_the_same_sky_by_day_and_by_night(self):
        day, night = re.search(r"--sky: light-dark\((#\w+), (#\w+)\)", (UI / "app.css").read_text(encoding="utf-8")).groups()
        self.assertEqual([cover.SKY[False].lower(), cover.SKY[True].lower()], [day, night])
        self.assertAlmostEqual(cover.SIDE, 128 / tile.TILE)
        self.assertIn(cover.night(), (True, False))

    def test_nothing_is_drawn_in_3d_before_the_page_was_seen(self):
        """Preparing it held back the whole page for seconds: the window stayed empty."""
        sea, mask = ((UI / name).read_text(encoding="utf-8") for name in ("sea.js", "mask.js"))
        self.assertIn("window.afterPaint(build)", sea)
        self.assertIn("window.afterPaint(() => this.build())", mask)
        self.assertNotIn("getContext", mask[mask.index("constructor() {"):mask.index("build() {")])
        for code in (sea, mask):  # and nobody waits for it on the spot
            self.assertIn("window.whenBuilt(gl, program,", code)
        app = (UI / "app.js").read_text(encoding="utf-8")  # a slow Mac showed the page only after the mask was ready
        start = app[app.index("async function start("):]
        self.assertLess(start.index("render();"), start.index("full();"))
        self.assertLess(start.index("full();"), start.index("api.seen"))
        self.assertIn("await window.filled", (UI / "mark.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
