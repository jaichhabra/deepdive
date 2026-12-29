"""History, shortcuts, the list of models and plain error messages."""
import contextlib
import http.server
import io
import json
import pathlib
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

from deepdive import app, core, models
from deepdive.history import LIMIT, History


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.headers.get("Authorization") == "Bearer good"
        body = {"data": [{"id": "models/b-vision"}, {"id": "a-chat"}, {"id": "text-embedding-3"},
                         {"id": "blind", "architecture": {"input_modalities": ["text"]}}]} if ok else {}
        self.send_response(200 if ok else 401)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args):
        pass


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = pathlib.Path(folder.name)
        self.c = app.Controller(mock.Mock(), lambda *a: None, mock.Mock(), self.home)

    def test_history_survives_and_is_limited(self):
        h = History(self.home / "h.json")
        for n in range(LIMIT + 5):
            h.add("ask", f"q{n}", "a")
        h.add("ask", "no answer", "")
        again = History(self.home / "h.json")
        self.assertEqual((len(again.items), again.items[-1]["q"]), (LIMIT, f"q{LIMIT + 4}"))
        again.remove(again.items[-1]["at"], f"q{LIMIT + 4}")
        self.assertEqual(again.items[-1]["q"], f"q{LIMIT + 3}")

    def test_a_save_that_fails_midway_keeps_the_old_file(self):
        h = History(self.home / "h.json")
        h.add("ask", "first", "kept")
        with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            h.add("ask", "second", "lost")
        self.assertEqual([i["q"] for i in History(self.home / "h.json").items], ["first"])
        h.add("ask", "third", "kept")
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["h.json"])

    def test_damaged_history_is_ignored(self):
        (self.home / "h.json").write_text("[1, {}]")
        self.assertEqual(History(self.home / "h.json").items, [])

    def test_turning_history_off_deletes_it(self):
        self.c.history.add("ask", "q", "a")
        self.c.save({"history": False})
        self.assertFalse((self.home / "history.json").exists())

    def test_a_request_is_kept(self):
        self.c.settings["mode"] = "teach"
        self.c._work("remember that I like tea")
        self.assertEqual(self.c.past()[0]["a"], "I'll remember that.")
        self.c.settings["history"] = False
        self.c._work("remember that I like milk")
        self.assertEqual(len(self.c.past()), 1)

    def test_forget_everything_includes_history(self):
        self.c.history.add("ask", "q", "a")
        self.c._work("forget everything")
        self.assertEqual(self.c.past(), [])

    def test_start_over_forgets_the_conversation(self):
        self.c.memory.add("q", "a")
        self.c.fresh()
        self.assertEqual(self.c.memory.context(), "")

    def test_shortcuts_are_checked(self):
        good = {"mode": "do", "text": "Open calculator"}
        state = self.c.save({"shortcuts": [good, dict(good), {"mode": "sudo", "text": "x"}, "junk", {"mode": "ask", "text": " "}]})
        self.assertEqual(state["shortcuts"], [good])
        self.assertEqual(app.load_settings(self.home / "settings.json")["shortcuts"], [good])


class Models(unittest.TestCase):
    def setUp(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        patch = mock.patch.dict(models.PROVIDERS, {"Gemini": ("", url, "GEMINI_API_KEY_FOR_TEST")})
        patch.start()
        self.addCleanup(patch.stop)

    def test_list(self):
        self.assertEqual(models.available("Gemini", "good"), ["a-chat", "b-vision"])

    def test_a_bad_key_is_explained(self):
        with self.assertRaises(models.ProviderError) as e:
            models.available("Gemini", "bad")
        self.assertIn("didn't accept the key", models.explain(e.exception, "Gemini"))

    def test_no_key(self):
        with self.assertRaises(ValueError):
            models.available("Gemini", "")

    def test_connection_problems(self):
        e = urllib.error.URLError("refused")
        self.assertIn("Start it", models.explain(e, "Ollama (local)"))
        self.assertIn("internet", models.explain(e, "OpenAI"))
        self.assertEqual(models.explain(ValueError("as is"), "OpenAI"), "as is")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertNotIn("isn't answering", models.explain(TimeoutError("timed out"), "Ollama (local)"))


class OnThisComputer(unittest.TestCase):
    """A model that runs here, as with Ollama: slow, and it must stop when the person says so."""

    def setUp(self):
        test = self
        self.asked, self.gone, self.answer = [], threading.Event(), threading.Event()

        class Slow(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.asked.append(body)
                if test.old and "reasoning_effort" in body:
                    self.send_error(400, "unknown")
                    return
                self.connection.settimeout(0.05)
                while not test.answer.is_set():
                    try:
                        if not self.connection.recv(1):  # the other side hung up
                            test.gone.set()
                            return
                    except TimeoutError:
                        pass
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'data: {"choices": [{"delta": {"content": "say Hi."}}]}\n\ndata: [DONE]\n')
        self.old = False
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.answer.set)
        self.model = models.Compatible("m", f"http://127.0.0.1:{server.server_port}")

    def test_stop_ends_the_work_at_once(self):
        stop, said = threading.Event(), []
        reply = core.until(stop, self.model.stream("s", "t", b"p"), self.model.hang_up, lambda: said.append("slow"))
        threading.Timer(0.3, stop.set).start()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(core.Stopped):
            list(reply)
        self.assertTrue(self.gone.wait(5))
        time.sleep(1.3)  # send() must not ask again
        self.assertEqual((len(self.asked), said), (1, []))

    def test_it_can_be_asked_again_and_an_old_server_too(self):
        self.answer.set()
        for self.old, asked in ((False, 1), (True, 3)):
            reply = core.until(threading.Event(), self.model.stream("s", "t", b"p"), self.model.hang_up)
            self.assertEqual("".join(reply), "say Hi.")
            self.assertEqual(len(self.asked), asked)


class Quick(unittest.TestCase):
    """What makes a step slow: a new connection each time, and a model that thinks at length before every click."""

    def setUp(self):
        self.asked, self.lines, self.late, self.short, self.old = [], set(), threading.Event(), False, False
        self.late.set()
        test = self

        class Server(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.asked.append(body)
                test.lines.add(self.client_address)
                test.late.wait(5)
                if test.old and "reasoning_effort" in body:
                    self.send_response(400)
                    self.send_header("Content-Length", "11")
                    self.end_headers()
                    self.wfile.write(b"no such key"[:11].replace(b"key", b"set"))
                    return
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                try:
                    for part in (b'data: {"choices": [{"delta": {"content": "say Hi."}}]}\n\n', b"data: [DONE]\n\n"):
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
                    self.wfile.write(b"0\r\n\r\n")
                except OSError:
                    pass
                self.close_connection = test.short
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.late.set)
        self.model = models.Compatible("gemini-3.8-flash", "https://example.test", "k")
        self.model.kept = models.Kept(f"http://127.0.0.1:{server.server_port}")

    def ask(self, stop=None):
        return "".join(core.until(stop or threading.Event(), self.model.stream("s", "t", b"p"), self.model.hang_up))

    def test_the_steps_of_a_task_share_one_connection_opened_ahead(self):
        self.model.ready()
        first = self.model.kept.line
        self.assertEqual([self.ask() for _ in range(4)], ["say Hi."] * 4)
        self.assertIs(self.model.kept.line, first)
        self.assertEqual((len(self.asked), len(self.lines)), (4, 1))

    def test_a_connection_the_server_closed_meanwhile_is_opened_again(self):
        self.short = True
        with contextlib.redirect_stderr(io.StringIO()), mock.patch("time.sleep") as slept:
            self.assertEqual([self.ask() for _ in range(3)], ["say Hi."] * 3)
        self.assertEqual((len(self.asked), len(self.lines), slept.called), (3, 3, False))

    def test_stop_and_a_new_request_at_once(self):
        self.late.clear()
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        with contextlib.redirect_stderr(io.StringIO()):
            stopped, drop = threading.get_ident(), models.Kept.drop

            def slowly(kept, line):  # the stopped request takes its time to let go
                if threading.get_ident() != stopped:
                    time.sleep(0.2)
                drop(kept, line)
            with mock.patch.object(models.Kept, "drop", slowly):
                with self.assertRaises(core.Stopped):
                    self.ask(stop)
                self.assertIsNone(self.model.kept.line)  # or the next request takes the same connection, and loses it
                self.late.set()
                self.assertEqual(self.ask(), "say Hi.")
            time.sleep(1.3)  # the stopped one must not be asked again
        self.assertEqual((len(self.asked), len(self.lines)), (2, 2))

    def test_a_quick_reply_is_asked_for_and_only_where_it_means_less_thinking(self):
        self.ask()
        self.assertEqual(self.asked[0]["reasoning_effort"], "low")
        for name, url, wants in (("gemini-2.5-flash", "https://g.test", {"reasoning_effort": "low"}),
                                 ("gemini-3.5-flash-lite", "https://g.test", {}), ("gpt-4o", "https://o.test", {}),
                                 ("gpt-5.5", "https://o.test", {"reasoning_effort": "low"}), ("gpt-5.2", "https://o.test", {}),
                                 ("google/gemini-3.8-flash", "https://openrouter.ai/api/v1", {"reasoning": {"effort": "low"}}),
                                 ("anthropic/claude-opus-5.5", "https://openrouter.ai/api/v1", {}),
                                 ("qwen3.5:2b", "http://127.0.0.1:1", {"reasoning_effort": "none"})):
            self.assertEqual(models.Compatible(name, url, "k").quick, wants, name)

    def test_a_model_that_does_not_know_the_setting_is_told_once(self):
        self.old = True
        self.assertEqual([self.ask(), self.ask()], ["say Hi."] * 2)
        self.assertEqual(["reasoning_effort" in a for a in self.asked], [True, False, False])


class Busy(unittest.TestCase):
    """A model that is busy for a moment is asked again; anything else is reported at once."""

    def ask(self, *answers):
        def reply(req, timeout):
            answer = answers[len(tries)]
            tries.append(req.full_url)
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(answer)
        tries, waits = [], []
        with mock.patch("urllib.request.urlopen", reply), mock.patch("time.sleep", waits.append), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                model = models.Compatible("m", "https://example.test", "k")
                model.kept = None  # as behind a proxy
                said = "".join(model.stream("s", "t", b"p"))
            except Exception as e:
                said = e
        return said, len(tries), waits

    def http(self, code, **headers):
        return urllib.error.HTTPError("https://example.test", code, "", {k.replace("_", "-"): v for k, v in headers.items()},
                                      io.BytesIO(b"busy"))

    good = b'data: {"choices": [{"delta": {"content": "say Hi."}}]}\ndata: [DONE]\n'

    def test_busy_then_fine(self):
        self.assertEqual(self.ask(self.http(503), self.good), ("say Hi.", 2, [1]))
        self.assertEqual(self.ask(self.http(529), self.http(500), self.good), ("say Hi.", 3, [1, 2.5]))
        self.assertEqual(self.ask(ConnectionResetError(), self.good), ("say Hi.", 2, [1]))
        self.assertEqual(self.ask(self.http(429, Retry_After="3"), self.good), ("say Hi.", 2, [3]))

    def test_still_busy(self):
        said, tries, _ = self.ask(self.http(503), self.http(503), self.http(503))
        self.assertEqual(tries, 3)
        self.assertIn("having trouble", models.explain(said, "Gemini"))

    def test_nothing_to_wait_for(self):
        for error in (self.http(401), self.http(429), self.http(429, Retry_After="40"), self.http(404),
                      urllib.error.URLError(ConnectionRefusedError()), urllib.error.URLError("no name"), TimeoutError()):
            said, tries, waits = self.ask(error)
            self.assertEqual((tries, waits), (1, []), error)
            self.assertIsInstance(said, Exception)


if __name__ == "__main__":
    unittest.main()
