"""What went wrong when a run of tasks was recorded with 0.7.3: a sum pressed wrongly over and over, a trip called done
while Google Maps couldn't find a stop, and a window in the way."""
import pathlib
import tempfile
import threading
import unittest
from unittest import mock

from deepdive import access, app, core, desktop
from deepdive.access import Element
from tests.test_core import Scripted, agent
from tests.test_scope import TwoApps

NAMES = ("Zero One Two Three Four Five Six Seven Eight Nine Percent Clear Plus Minus Equals".split()
         + ["Multiply by", "Divide by", "Decimal separator", "Clear entry"])
KEYS = [Element("button", name, (i, 0, i + 1, 9), 1, at=(i, 4)) for i, name in enumerate(NAMES)]
LOST = "Google Maps can't find Anjuna Beach"


def pressed(text, keys=KEYS):
    return [key.name for key in desktop.keypad(text, keys)]


class Sums(unittest.TestCase):
    def test_a_whole_sum_is_entered_on_the_calculators_own_buttons(self):
        self.assertEqual(pressed("2499*0.18="), ["Clear", "Two", "Four", "Nine", "Nine", "Multiply by", "Zero",
                                                 "Decimal separator", "One", "Eight", "Equals"])
        self.assertEqual(pressed("2,499 × 18%\n"), ["Clear", "Two", "Four", "Nine", "Nine", "Multiply by", "One", "Eight", "Percent", "Equals"])

    def test_other_words_and_other_apps_are_left_alone(self):
        for text in ("hello", "1234", "", "=", "12-", "2+x"):  # 1234 could be the PIN of something
            self.assertEqual(pressed(text), [], text)
        self.assertEqual(pressed("2+2=", KEYS[:5]), [])

    def test_type_works_there_in_the_background(self):
        desk = TwoApps()
        desk.aim("", True, 1)
        desk.elements = lambda w, h: KEYS
        with mock.patch("time.sleep"):
            desk.run(core.Command("type", ["8/2="]), 200, 100)
            with self.assertRaises(core.Missed):
                desk.run(core.Command("type", ["hello"]), 200, 100)
        self.assertEqual(desk.access.did, [("press", n) for n in ("Clear", "Eight", "Divide by", "Two", "Equals")])

    def test_what_came_out_is_not_left_under_its_own_window(self):
        desk, away = TwoApps(), []
        desk.aim("", True, 1)
        desk.elements, desk.make_way = lambda w, h: KEYS, lambda *points: away.append(points)
        desk.access.texts = lambda window: [Element("text", "Display is 4", (0, 10, 190, 30), 1), Element("text", "History", (0, 0, 9, 9), 1)]
        for own, moved in (((120, 0, 200, 100), [((170, 20),)]), ((0, 0, 50, 100), [])):
            desk.own_rect, away[:] = own, []
            with mock.patch("time.sleep"):
                desk.run(core.Command("type", ["8/2="]), 200, 100)
            self.assertEqual(away, moved)


class AStoreApp(unittest.TestCase):
    def test_it_is_the_same_window_under_its_new_name(self):
        desk, name = TwoApps(), ["ApplicationFrameHost"]
        desk.windows = lambda: [("Calculator", name[0], (0, 0, 100, 100), 1)]
        desk.aim("", True, 1)
        name[0] = "CalculatorApp"
        desk.capture()
        self.assertEqual((desk.only, desk.target), ("CalculatorApp", 1))
        desk.windows = lambda: [("Chat", "chat", (50, 0, 100, 100), 2)]  # and now it was closed
        desk.picture = lambda: desktop.Image.new("RGB", (200, 100), "white")
        desk.capture()
        self.assertEqual((desk.only, desk.target), ("", None))


class Circles(unittest.TestCase):
    def steps(self, *steps):
        a, _, _ = agent(None)
        a.steps = []
        for step in steps:
            if a.circling(step):
                return True
            a.steps.append(step)
        return False

    def test_the_same_round_again_is_noticed(self):
        self.assertTrue(self.steps(*"1c1c1c"))
        self.assertTrue(self.steps(*"1899x1%=c1899x1%=c"))

    def test_ordinary_work_is_not(self):
        for steps in ("nnnnnnnnnn", "1c1c", "1899x1", "abcabd", "99*99="):  # n: next, next, next
            self.assertFalse(self.steps(*steps), steps)

    def test_it_is_told_once_and_then_ended_in_words(self):
        a, desk, ui = agent(Scripted(*["click 1 1 \"One\"\nclick 2 2 \"Clear\"\n"] * 9), live=True, ask_every_step=False)
        with self.assertRaisesRegex(RuntimeError, "same steps"):
            a.run("work out 18% of 2499")
        self.assertIn("round in circles", " ".join(a.model.asked))
        self.assertLess(len(desk.ran), 12)

    def test_a_list_is_not_pressed_again_and_again(self):
        a, desk, _ = agent(Scripted("click #1\n", "click #1\n", 'done "ok"\n'), live=True, ask_every_step=False)
        desk.elements = lambda w, h: [Element("dropdown", "Sort by", (0, 0, 9, 9), 1)]
        desk.press_element = lambda el: desk.ran.append(el.name)
        a.run("find a mouse")
        self.assertEqual(desk.ran, ["Sort by"])
        self.assertIn("opened already", a.model.asked[2])


class ListsOverSeveralLines(unittest.TestCase):
    def read(self, reply):
        return [core.parse(line) for line in core.lines(reply[i:i + 7] for i in range(0, len(reply), 7)) if line.strip()]

    def test_all_of_it_is_said(self):
        text = 'The three cheapest are:\n1. IndiGo at 6:50 PM for ₹7,222\n\n2. Akasa "Air" for ₹7,238'
        for end in ('"', '"\n', ""):  # one model forgets the last quote
            self.assertEqual(self.read(f'done "{text}{end}'), [core.Command("done", [text])], repr(end))
        a, _, _ = agent(Scripted(f'done "{text}"'), live=True)
        a.run("find flights")
        self.assertEqual(a.said, [text])

    def test_what_comes_after_it_is_still_a_command(self):
        for reply, names in (('say "The 15" laptop"\nclick 1 2 "Buy"\ndone', ["say", "click", "done"]),
                             ('say "One\nTwo"\nsay "Three"\ndone "Four\n', ["say", "say", "done"]),
                             ('say "It opens at nine\ndone', ["say", "done"])):
            self.assertEqual([c.name for c in self.read(reply)], names, reply)

    def test_it_can_be_read_as_it_comes(self):
        seen = []
        list(core.lines(['say "One', '\nTwo', ' and three"', "\n"], seen.append))
        self.assertEqual(seen, ["One", "One\nTwo", "One\nTwo and three"])


class Done(unittest.TestCase):
    MAP = 'open "https://www.google.com/maps/dir/Anjuna+Beach/Chapora+Fort"\n'
    AGAIN = 'open "https://www.google.com/maps/dir/Anjuna+Beach,+Goa/Chapora+Fort,+Goa"\n'

    def go(self, *replies, says=lambda ran: [LOST] if len(ran) == 1 else []):
        a, desk, ui = agent(Scripted(*replies), live=True, ask_every_step=False)
        desk.texts = lambda: says(desk.ran)
        a.run("plan a trip to Goa")
        return a, desk, ui

    def test_a_stop_that_was_not_found_is_put_right_first(self):
        a, desk, _ = self.go(self.MAP + 'done "Your trip is on the map"\n', self.AGAIN, 'done "Your trip is on the map"\n')
        self.assertEqual(len(desk.ran), 2)
        self.assertIn(f'NOT DONE: the screen says "{LOST}"', a.model.asked[1])
        self.assertEqual(a.said, ["Your trip is on the map"])  # once, when it was true

    def test_saying_so_is_enough(self):
        a, _, _ = self.go(self.MAP, 'done "The map could not find Anjuna Beach"\n')
        self.assertEqual((len(a.model.asked), a.said), (2, ["The map could not find Anjuna Beach"]))

    def test_when_it_insists_the_person_is_told(self):
        a, _, ui = self.go(self.MAP, 'done "All set"\n', 'done "All set"\n')
        self.assertIn(("info", f'Check this one: the screen says "{LOST}".'), ui.logs)

    def test_two_pages_in_one_breath_are_looked_at_one_by_one(self):
        a, desk, _ = self.go(self.MAP + self.AGAIN, self.AGAIN, 'done "ok"\n', says=lambda ran: [])
        self.assertEqual(len(desk.ran), 2)
        self.assertIn("first look at what you just opened", a.model.asked[1])

    def test_what_is_a_problem_and_what_is_not(self):
        for text in (LOST, "Google Maps can’t reach the internet", "This site can’t be reached", "Something went wrong"):
            self.assertEqual(core.trouble(["Goa", text]), text)
        for text in ("Can't find what you need?", "Display is 449.82", "I can't find my keys, " + "and so the story goes on " * 5):
            self.assertEqual(core.trouble([text]), "")

    def test_the_display_of_an_app_is_read_and_a_page_only_when_something_is_wrong(self):
        desk = TwoApps()
        desk.looked = 1
        desk.access.texts = lambda window: [Element("text", t, (0, 0, 9, 9), 1) for t in ("Display is 449.82", "Display is 449.82", LOST, "")]
        self.assertEqual(desk.texts(), ["Display is 449.82", LOST])
        desk.describe = lambda window: ("Goa", "Google Chrome")
        self.assertEqual(desk.texts(), [LOST])

    def test_its_own_window_is_not_part_of_the_screen(self):
        desk = TwoApps()
        desk.front, desk.access.elements = lambda: 1, lambda window: [Element("button", "Stop", (0, 0, 9, 9), 1)]
        for app_name, found in (("pythonw", 0), ("Deepdive", 0), ("explorer", 1)):  # a folder can be called Deepdive too
            desk.windows = lambda: [("Deepdive", app_name, (0, 0, 100, 100), 1)]
            self.assertEqual((len(desk.elements(200, 100)), bool(desk.looked)), (found, bool(found)), app_name)

    def test_a_price_says_which_ticket_it_is_for(self):
        rows = [Element("link", f"From {n} Indian rupees", (0, n, 9, n + 9), 1, at=(5, n)) for n in (14737, 14947, 15129)]
        for ticket in ("Round trip", "One way"):
            told = core.cheapest("cheapest flights to Goa", [Element("dropdown", f"Change ticket type. {ticket}", (0, 0, 9, 9), 1), *rows])
            self.assertIn(f"They are {ticket.lower()}: say that", told)
        self.assertNotIn("They are", core.cheapest("cheapest mouse", rows))

    def test_a_mac_reads_its_texts_on_the_way(self):
        mac = access.MacAccess.__new__(access.MacAccess)
        mac.read, mac._box = {}, lambda *_: (0, 0, 9, 9)
        empty = dict.fromkeys(mac.ALL)
        mac._walk = lambda window: [(1, {**empty, "AXRole": "AXStaticText", "AXValue": "449.82"}),
                                    (2, {**empty, "AXRole": "AXButton", "AXTitle": "Two"})]
        self.assertEqual(([el.name for el in mac.elements((7, 1))], [el.name for el in mac.texts((7, 1))], mac.texts((8, 1))), (["Two"], ["449.82"], []))


class OutOfTheWay(unittest.TestCase):
    AREA = (0, 0, 1920, 1032)

    def test_it_leaves_the_middle_for_the_nearer_side(self):
        self.assertEqual(desktop.at_side((696, 146, 1224, 1070), self.AREA), (1920 - 528 - 24, 108))  # and stays above the taskbar
        self.assertEqual(desktop.at_side((400, 100, 836, 839), self.AREA), (24, 100))

    def test_it_stays_where_the_person_put_it(self):
        for rect in ((24, 100, 460, 839), (1460, 100, 1896, 839), (2200, 100, 2636, 839), (-1000, 100, -564, 839)):  # others: another screen
            self.assertIsNone(desktop.at_side(rect, self.AREA), rect)
        self.assertIsNone(desktop.at_side((200, 0, 636, 700), (0, 0, 800, 700)))  # a small screen: no side to go to

    def test_what_it_covers_there_sends_it_to_the_other_side(self):
        for points, left in ([(1490, 210), (1880, 160)], 24), ([(100, 210), (1500, 160)], 720 - 24):  # and the middle only when both are needed
            self.assertEqual(desktop.aside((1368, 104, 1896, 1000), points, (1920, 1080))[0], left)

    def test_only_when_it_really_works(self):
        for mode, live, moves in (("do", True, 1), ("do", False, 0), ("ask", True, 0), ("teach", True, 0)):
            c = app.Controller(mock.Mock(background=False), lambda *_: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
            c.settings.update(mode=mode, live=live)
            c._model, went = lambda: mock.Mock(), []
            c.to_side = lambda: went.append(1)
            with mock.patch.object(app, "Agent"):
                c._work("open youtube")
            self.assertEqual(len(went), moves, (mode, live))


class AllAtOnce(unittest.TestCase):
    def test_enter_in_a_chat_sends_and_so_it_asks(self):
        for place, line, serious in (("Ana - WhatsApp - Google Chrome chrome", 'type "Hi\\n"', True), ("general | Discord Discord", "press enter", True),
                                     ("Google - Google Chrome chrome", 'type "goa\\n"', False), ("Ana - WhatsApp", 'type "Hi"', False)):
            asked = []
            a, desk, ui = agent(None, live=True)
            desk.place, ui.approve = lambda: place, lambda cmd, why: asked.append(core.serious(why)) or True
            a.do(core.parse(line), 100, 100)
            self.assertEqual(asked, [serious], (place, line))

    def test_booking_is_serious(self):
        for name, serious in (("Book now", True), ("Reserve a table", True), ("Subscribe", True), ("Booking options", False), ("Cheapest", False)):
            self.assertEqual(core.serious(core.element_risk("tap", Element("button", name, (0, 0, 9, 9), 1))), serious, name)

    def test_in_a_call_the_same_steps_are_what_is_asked_for(self):
        a, desk, _ = agent(None, live=True, ask_every_step=False)
        for _ in range(4):
            for label in ("Play", "Pause"):
                a.act(core.Command("click", [1, 1, label]), 100, 100)
        self.assertEqual(len(desk.ran), 8)

    def test_a_yes_to_everything_never_reaches_a_serious_step(self):
        c = app.Controller(mock.Mock(), lambda *_: None, mock.Mock(), home=pathlib.Path(tempfile.mkdtemp()))
        for routine in (False, True):
            c.approval, c.routine = (threading.Event(), []), routine
            c.answer("rest")
            self.assertEqual((c.trusted, c.approval[1]), (routine, [True]))


if __name__ == "__main__":
    unittest.main()
