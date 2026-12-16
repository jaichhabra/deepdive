import unittest
from unittest import mock

from PIL import Image

from deepdive import desktop, privacy
from deepdive.core import Command


class FakeDesk(desktop.Base):
    blocked = privacy.terms("paypal.com")

    def screen_size(self):
        return 200, 100

    def windows(self):
        return [("PayPal - Chrome", "chrome", (0, 0, 100, 100), 1), ("Notes", "notepad", (100, 0, 200, 100), 2)]

    def front_window(self):
        return "PayPal - Chrome", "chrome"


class PrivacyTests(unittest.TestCase):
    def test_matching(self):
        blocked = privacy.terms("https://www.hdfcbank.com/login\nKeePass.exe, x")
        self.assertEqual(privacy.match("HDFC Bank NetBanking - Edge", blocked), "hdfcbank")
        self.assertEqual(privacy.match("keepass", blocked), "keepass")
        self.assertIsNone(privacy.match("Excel - taxes", blocked))  # "x" is a whole word only

    def test_blocked_windows_are_blacked_out_of_the_screenshot(self):
        import io
        white = Image.new("RGB", (200, 100), "white")
        with mock.patch.object(desktop.ImageGrab, "grab", return_value=white):
            desk = FakeDesk()
            png, _, _ = desk.capture()
        shot = Image.open(io.BytesIO(png))
        self.assertEqual(shot.getpixel((50, 50)), (0, 0, 0))
        self.assertEqual(shot.getpixel((150, 50)), (255, 255, 255))
        self.assertEqual(desk.hidden, ["paypal"])

    def test_it_cannot_act_on_blocked_things(self):
        desk = FakeDesk()
        for cmd in (Command("click", [50, 50, "Pay"]), Command("type", ["1234"]),
                    Command("press", ["enter"]), Command("open", ["https://paypal.com"])):
            with self.assertRaisesRegex(RuntimeError, "block list"):
                desk.run(cmd, 200, 100)


if __name__ == "__main__":
    unittest.main()
