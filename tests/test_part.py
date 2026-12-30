"""Asking about a part of the screen: drawing the box, the picture of it, and finding places in it again."""
import io
import pathlib
import tempfile
import time
import types
import unittest
from unittest import mock

from PIL import Image

from deepdive import app, desktop, overlay
from deepdive.access import Element

RED, WHITE = (230, 20, 20), (255, 255, 255)


class Desk(desktop.Base):
    """A Mac's screen: 1440x900 points, twice as many pixels, white, with a red square at 1000,600 of 100 points."""
    listed = ()

    def screen_size(self):
        return 1440, 900

    def picture(self):
        image = Image.new("RGB", (2880, 1800), WHITE)
        image.paste(RED, (2000, 1200, 2200, 1400))
        return image

    def windows(self):
        return list(self.listed)

    def missing_permissions(self):
        return []

    def focus(self, _):
        pass

    def describe(self, window):
        return "", ""

    def front(self):
        return 1


def near(a, b):
    return all(abs(x - y) < 12 for x, y in zip(a, b))


class Picture(unittest.TestCase):
    def shot(self, desk, part):
        data, width, height = desk.capture(part)
        image = Image.open(io.BytesIO(data)).convert("RGB")
        self.assertEqual(image.size, (width, height))
        return image

    def test_it_is_as_sharp_as_the_screen_and_only_that_part(self):
        image = self.shot(Desk(), (900, 550, 1300, 750))
        self.assertEqual(image.size, (800, 400))  # 400x200 points; in a picture of the whole screen it was 356x178
        self.assertTrue(near(image.getpixel((205, 105)), RED) and near(image.getpixel((395, 295)), RED))
        self.assertTrue(near(image.getpixel((190, 90)), WHITE) and near(image.getpixel((410, 310)), WHITE))

    def test_a_large_part_still_shrinks_and_a_tiny_one_grows(self):
        self.assertEqual(self.shot(Desk(), (0, 0, 1440, 450)).size, (1280, 400))
        self.assertEqual(self.shot(Desk(), (1000, 600, 1040, 620)).size, (240, 120))

    def test_private_windows_stay_black_and_are_named_only_when_they_are_in_it(self):
        desk = Desk()
        desk.blocked = ["whatsapp"]
        desk.listed = [("WhatsApp", "WhatsApp", (0, 0, 1050, 900), 7)]
        image = self.shot(desk, (900, 550, 1300, 750))
        self.assertEqual(desk.hidden, ["whatsapp"])
        self.assertTrue(near(image.getpixel((290, 200)), (0, 0, 0)) and near(image.getpixel((320, 200)), RED))
        self.shot(desk, (1100, 550, 1300, 750))
        self.assertEqual(desk.hidden, [])

    def test_our_own_window_is_black_there_too(self):
        desk = Desk()
        desk.own_rect = (1200, 0, 1440, 900)
        image = self.shot(desk, (900, 550, 1300, 750))
        self.assertTrue(near(image.getpixel((700, 200)), (0, 0, 0)) and near(image.getpixel((580, 200)), WHITE))


class Flow(unittest.TestCase):
    AT = [900, 550, 1300, 750]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.told, self.desk = [], Desk()
        self.c = app.Controller(self.desk, lambda *a: self.told.append(a), mock.Mock(), pathlib.Path(folder.name))
        self.c.settings.update(onboarded=True, share_only="Excel")
        self.c.pet = mock.Mock(alive=lambda: True)
        self.c.window_shown = self.shown = mock.Mock()
        patch = mock.patch.object(app.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def draw(self, at=AT):
        self.assertTrue(self.c.pick())
        self.c.picked(at)

    def test_the_window_makes_way_and_comes_back_with_the_part(self):
        self.assertTrue(self.c.pick())
        self.assertEqual((self.shown.call_args.args, self.c.tucked), ((False,), True))
        self.c.pet.send.assert_called_with(pick=True)
        self.assertFalse(self.c.pick())  # one box at a time
        self.c.key_pressed()  # nor may the shortcut bring the window up in the middle of it
        self.assertEqual(self.shown.call_count, 1)
        self.c.picked(self.AT)
        self.c.pet.send.assert_called_with(pick=False)
        self.assertEqual((self.shown.call_args.args, self.c.tucked, self.c.picking), ((True,), False, False))
        state = self.told[-1]
        self.assertEqual(state[0], "state")
        self.assertTrue(state[1]["part"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(state[1]["share_only"], "Excel")  # as it was, for when the part is taken away

    def test_called_off_leaves_everything_as_it_was(self):
        self.draw(None)
        self.assertEqual((self.c.part, self.c.tucked), (None, False))
        self.c.tuck()
        self.draw(None)
        self.assertTrue(self.c.tucked)  # asked for from the icon with the window hidden
        self.c.picked(self.AT)  # Esc, and the box a moment later
        self.assertIsNone(self.c.part)

    def test_a_picture_that_fails_is_said_and_the_window_returns(self):
        self.desk.picture = mock.Mock(side_effect=RuntimeError("no picture"))
        self.draw()
        self.assertIn(("error", "no picture"), self.told)
        self.assertEqual((self.c.part, self.c.tucked, self.c.picking), (None, False, False))

    def test_asking_uses_that_picture_and_says_what_it_is(self):
        self.draw()
        shot, sent = self.c.part["shot"], []
        self.desk.capture = mock.Mock(side_effect=AssertionError("our window may lie on top of it by now"))
        self.c._model = lambda: mock.Mock(here=False, grid=0, stream=lambda _, text, png: sent.append((text, png)) or iter(['say "red"\n']))
        self.c.run("what colour is this?")
        self.c.worker.join(10)
        self.assertEqual(sent[0][1], shot[0])
        self.assertIn("Screenshot size: 800x400 (only the part of the screen the user picked)", sent[0][0])
        self.assertIn(("say", "red"), self.told)
        self.assertTrue(self.c.part)  # the next question can be about it too

    def test_places_in_it_are_found_on_the_screen(self):
        self.draw()
        self.c.point(400, 200, "here", 800, 400)
        self.c.pointer.show.assert_called_with(1100, 650, "here")
        self.c.draw("circle", [400, 200, 100], "", 800, 400)
        self.c.pointer.draw.assert_called_with("circle", [1100, 650, 50], "")
        self.c.draw("arrow", [0, 0, 800, 400], "", 800, 400)
        self.assertEqual(self.c.pointer.draw.call_args.args[1], [900, 550, 1299, 749])
        self.c.part = None
        self.c.point(640, 400, "", 1280, 800)
        self.c.pointer.show.assert_called_with(720, 450, "")

    def test_only_what_can_be_pressed_inside_it_is_offered(self):
        self.desk.listed = [("Doc", "Word", (0, 0, 1440, 900), 1)]
        self.desk.access = mock.Mock(elements=lambda _: [Element("button", "Save", (1080, 640, 1120, 660), 1),
                                                         Element("button", "Far away", (10, 10, 40, 40), 1)])
        self.draw()
        self.assertEqual([(e.name, e.at) for e in app.Guarded(self.c).elements(800, 400)], [("Save", (400, 200))])

    def test_a_call_sees_that_part_as_it_is_now_and_no_more(self):
        self.draw()
        self.c.talk = mock.Mock()
        self.desk.capture, self.desk.aim = mock.Mock(return_value=(b"now", 800, 400)), mock.Mock()
        self.assertEqual(self.c.look(), (b"now", 800, 400))
        self.assertEqual(app.Guarded(self.c).capture(), (b"now", 800, 400))
        self.assertEqual([call.args for call in self.desk.capture.call_args_list], [(tuple(self.AT),)] * 2)
        self.assertEqual(self.desk.aim.call_args.args[0], "")  # not only Excel: the box was drawn on the whole screen

    def test_it_ends_with_another_mode_a_fresh_start_or_the_button(self):
        for end in (lambda: self.c.save({"mode": "do"}), self.c.fresh, self.c.unpick):
            self.draw()
            self.assertEqual((self.c.settings["mode"], bool(self.c.part)), ("ask", True))
            end()
            self.assertEqual((self.c.part, self.c.state()["part"]), (None, ""))
        self.c.aim = types.MethodType(app.Controller.aim, self.c)
        self.desk.aim = mock.Mock()
        self.c.aim()
        self.assertEqual(self.desk.aim.call_args.args[0], "Excel")

    def test_not_while_working_nor_before_the_introduction(self):
        self.c.worker = mock.Mock(is_alive=lambda: True)
        self.assertFalse(self.c.pick())
        self.c.worker = None
        self.c.settings["onboarded"] = False
        self.assertFalse(self.c.pick())

    def test_the_page_may_call_it(self):
        api = app.Api(self.c)
        for name in ("pick", "unpick", "start_with", "check", "report"):
            self.assertTrue(callable(getattr(api, name)))


class Box(unittest.TestCase):
    """The drawing of the box, without a real window."""

    def setUp(self):
        self.done, self.layers = [], []
        window = mock.Mock(winfo_screenwidth=lambda: 800, winfo_screenheight=lambda: 600)

        class Paper:
            prepare, pack = staticmethod(overlay.Layer.prepare), staticmethod(lambda flat: flat)

            def __init__(layer, _, level):
                layer.shown, layer.open = [], True
                self.layers.append(layer)

            def show(layer, prepared, x, y):
                layer.shown.append(prepared)

            def close(layer):
                layer.open = False
        for patch in (mock.patch("tkinter.Toplevel", lambda *a, **k: window), mock.patch.object(overlay, "Layer", Paper)):
            patch.start()
            self.addCleanup(patch.stop)
        self.p = overlay.Picker(mock.Mock(), 1, self.done.append)
        self.p.begin()

    def at(self, x, y):
        return types.SimpleNamespace(x=x, y=y, x_root=x, y_root=y + 25)  # a Mac's menu bar can push the window down

    def test_a_box_drawn_from_any_corner(self):
        self.p.press(self.at(500, 400))
        self.p.move(self.at(300, 350))
        self.p.release(self.at(200, 100))
        self.assertEqual(self.done, [(200, 125, 500, 425)])
        self.assertFalse(self.layers[0].open)
        self.assertTrue(self.p.on)  # the icon stays away until the picture is taken
        self.p.stop()
        self.assertFalse(self.p.on)

    def test_a_click_is_not_a_box(self):
        self.p.press(self.at(500, 400))
        self.p.release(self.at(503, 402))
        self.assertEqual((self.done, self.layers[0].open), ([], True))
        self.p.finish(None)
        self.assertEqual(self.done, [None])

    def test_the_part_shows_clear_and_can_still_be_clicked(self):
        self.p.step()
        self.p.press(self.at(200, 100))
        self.p.move(self.at(500, 400))
        self.p.step()
        flat = self.layers[0].shown[-1]
        self.assertEqual((flat.getpixel((300, 200)), flat.getpixel((50, 50))), ((0, 0, 0, 1), (0, 0, 0, 110)))
        count = len(self.layers[0].shown)
        self.p.step()
        self.assertEqual(len(self.layers[0].shown), count)  # nothing moved, nothing drawn

    def test_should_the_app_never_answer_the_icon_comes_back(self):
        self.p.finish((1, 2, 300, 400))
        self.p.step()
        self.assertTrue(self.p.on)
        self.p.left_at = time.monotonic() - 6
        self.p.step()
        self.assertFalse(self.p.on)


if __name__ == "__main__":
    unittest.main()
