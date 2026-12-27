"""The notice that a newer version is out."""
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
import urllib.error
from unittest import mock

from deepdive import __version__, app, news

ROOT = pathlib.Path(__file__).parent.parent


class Look(unittest.TestCase):
    def look(self, answer, than="0.6.5"):
        def reply(req, timeout):
            self.asked = req
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(answer)
        with mock.patch("urllib.request.urlopen", reply), contextlib.redirect_stderr(io.StringIO()) as said:
            found = news.newer(than)
        self.assertEqual(said.getvalue(), "")  # a line here would push a real error out of the kept logs
        return found

    def test_only_a_newer_one_counts(self):
        for there, found in (("0.6.6", "0.6.6"), ("0.10.0", "0.10.0"), ("1.0.0", "1.0.0"), ("0.6.5", ""), ("0.6.4", ""), ("0.5.9", "")):
            self.assertEqual(self.look(json.dumps({"version": there}).encode()), found, there)

    def test_anything_else_is_ignored(self):
        for answer in (b"", b"<html>not found</html>", b"[]", b"{}", b'{"version": 7}', b'{"version": "9.9"}', b'{"version": "9.9.9 <b>"}',
                       b'{"version": "https://example.com"}', b'{"version": "' + b"9" * 5000 + b'"}', urllib.error.URLError("offline"), TimeoutError()):
            self.assertEqual(self.look(answer), "", answer)

    def test_nothing_is_sent_along(self):
        self.look(b"{}")
        self.assertEqual(self.asked.full_url, "https://getdeepy.netlify.app/version.json")
        self.assertEqual((self.asked.data, dict(self.asked.header_items())), (None, {"User-agent": "Deepdive"}))

    def test_the_website_names_this_version(self):
        """packaging/sync_site.py writes it. Forgotten, nobody would hear of a release."""
        self.assertEqual(json.loads((ROOT / "website" / "version.json").read_text(encoding="utf-8")), {"version": __version__})


class Doctor(unittest.TestCase):
    def test_it_says_what_the_notice_keeps_quiet_about(self):
        from deepdive import doctor
        for answer, says in (("9.0.0", "9.0.0 is out"), (__version__, "you have it"), (urllib.error.URLError("offline"), "couldn't look it up")):
            with mock.patch.object(news, "newest", side_effect=[answer]):
                ok, _, detail = doctor.version()
            self.assertIsNone(ok)  # none of these is a fault to fix
            self.assertIn(says, detail)


class Notice(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.told = []
        self.c = app.Controller(mock.Mock(), lambda *a: self.told.append(a), mock.Mock(), pathlib.Path(folder.name))
        self.c.settings["onboarded"] = True

    def watch(self, rounds=1):
        """Let the watcher look that many times, without waiting."""
        waits = []

        def wait(seconds):
            waits.append(seconds)
            if len(waits) > rounds:
                raise StopIteration
        with mock.patch.object(news, "newer", return_value="9.0.0") as looked, mock.patch.object(self.c.look_now, "wait", wait):
            with self.assertRaises(StopIteration):
                self.c.news_watch()
        return looked.call_count, waits

    def test_it_looks_at_the_start_and_once_a_day(self):
        self.assertEqual(self.watch(2), (2, [8, news.DAY, news.DAY]))
        self.assertEqual(self.told[0], ("newer", "9.0.0"))
        state = self.c.state()
        self.assertEqual((state["version"], state["newer"]), (__version__, "9.0.0"))

    def test_switched_off_it_never_looks(self):
        self.c.newer = "9.0.0"
        self.assertEqual(self.c.save({"updates": False})["newer"], "")
        self.assertEqual((self.watch()[0], self.told, self.c.look_now.is_set()), (0, [], False))
        self.c.save({"updates": True})
        self.assertTrue(self.c.look_now.is_set())  # switched on again it looks at once

    def test_not_before_the_introduction_is_done(self):
        self.c.settings["onboarded"] = False
        self.assertEqual(self.watch()[0], 0)

    def test_update_downloads_from_our_own_site_only(self):
        self.c.newer = "9.0.0"
        self.c.desk.screen_size = lambda: (1470, 956)
        self.assertFalse(self.c.get_newer())  # from source there is nothing to install: the page
        with mock.patch.object(app.sys, "frozen", True, create=True):
            for mac in (True, False):
                with mock.patch.object(app.desktop, "MAC", mac):
                    self.assertTrue(self.c.get_newer())
        self.assertEqual([call.args[0] for call in self.c.desk.open_url.call_args_list], [
            "https://getdeepy.netlify.app/#download", "https://getdeepy.netlify.app/download/Deepdive.dmg",
            "https://getdeepy.netlify.app/download/Deepdive-Setup.exe"])
        self.assertTrue(hasattr(app.Api(self.c), "get_newer"))
        for wide, tall in ((1024, 768), (1280, 800), (1470, 956), (1728, 1117), (2560, 1440)):
            self.c.desk.screen_size = lambda: (wide, tall)
            self.c.get_newer()
            x, y = app.desktop.aside((wide // 2 - 210, 26, wide // 2 + 210, 726), self.c.desk.make_way.call_args.args, (wide, tall))
            self.assertTrue(x + 420 < wide // 2 or x > wide * 2 // 3, "it hides the browser's question")

    def test_check_for_updates_looks_at_once(self):
        self.c.settings["updates"] = False  # pressing the button is asking
        with mock.patch.object(news, "newest", side_effect=["9.0.0", __version__, "0.0.1", urllib.error.URLError("offline")]):
            self.assertEqual([self.c.check_newer() for _ in range(4)], ["9.0.0", "", "", None])
        self.assertTrue(hasattr(app.Api(self.c), "check_newer"))


if __name__ == "__main__":
    unittest.main()
