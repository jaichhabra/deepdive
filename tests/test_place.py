"""Where the window opens on Windows: all of it on the screen, whatever its size and zoom."""
import socket
import unittest
from unittest import mock

from deepdive import app


class Place(unittest.TestCase):
    def test_all_of_it_is_on_the_screen(self):
        for wide, tall, scale in ((1920, 1080, 1), (1366, 768, 1), (1366, 768, 1.25), (1024, 768, 1), (1920, 1080, 1.5),
                                  (2560, 1600, 2), (3840, 2160, 3)):
            bar = 48 * scale
            for area in ((0, 0, wide, tall - bar), (0, bar, wide, tall), (bar, 0, wide, tall)):  # the taskbar can be anywhere
                spot = app.place(area, scale)
                left, top = spot["x"] * scale, spot["y"] * scale
                right, low = left + (spot["width"] - 16) * scale, top + (spot["height"] - 39) * scale
                self.assertTrue(area[0] <= left and area[1] <= top and right <= area[2] and low <= area[3], (area, scale, spot))
                self.assertLess(abs((left + right) - (area[0] + area[2])), 4 * scale)
        self.assertEqual(app.place((0, 0, 1920, 1032), 1), {"width": 436, "height": 739, "x": 750, "y": 166})


class Port(unittest.TestCase):
    def test_browsers_accept_the_port_of_our_page(self):
        """The highest one that browsers refuse is 10080."""
        for _ in range(200):
            self.assertTrue(10080 < app.free_port() < 65536)

    def test_a_taken_port_is_passed_over(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            busy = taken.getsockname()[1]
            with mock.patch.object(app.random, "randint", side_effect=[busy, busy, 23456, 23457, 23458]):
                self.assertIn(app.free_port(), (23456, 23457, 23458))


if __name__ == "__main__":
    unittest.main()
