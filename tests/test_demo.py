"""The scripted demo belongs to the website. In the app it once started by itself and invented answers."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Demo(unittest.TestCase):
    def test_the_apps_own_page_is_not_a_demo(self):
        self.assertNotIn("data-demo", (ROOT / "deepdive" / "ui" / "index.html").read_text(encoding="utf-8"))

    def test_the_stand_in_starts_in_one_place_only_and_never_by_a_timer(self):
        script = (ROOT / "deepdive" / "ui" / "app.js").read_text(encoding="utf-8")
        starts = [line for line in script.splitlines() if "start(stand_in())" in line]
        self.assertEqual(len(starts), 1)
        self.assertIn('hasAttribute("data-demo")', starts[0])
        self.assertNotIn("setTimeout", starts[0])

    def test_the_websites_copy_is_one(self):
        site = ROOT / "website" / "app" / "index.html"
        if site.exists():  # the source download has no website
            self.assertIn("<html data-demo ", site.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
