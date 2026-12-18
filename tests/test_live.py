"""Live talk against small servers on this computer that speak the two protocols. No network, microphone or speaker."""
import base64
import io
import json
import pathlib
import tempfile
import threading
import time
import unittest

from PIL import Image
from websockets.sync.server import serve

from deepdive import app, live, models


class Desk:
    """A screen with one button, "Send"."""
    blocked, hidden, only, background, target, own_rect, pet_rects = (), (), "", False, 1, None, ()

    def __init__(self):
        self.pressed, self.colour, self.mouse = [], "white", (5, 5)

    def aim(self, *a): pass
    def focus(self, handle): pass
    def pointer(self): return self.mouse
    def screen_size(self): return (800, 600)
    def missing_permissions(self): return []
    def name_at(self, *a): return ""

    def capture(self):
        out = io.BytesIO()
        Image.new("RGB", (800, 600), self.colour).save(out, "PNG")
        return out.getvalue(), 800, 600

    def elements(self, w, h):
        class Button:
            name, at, has_text = "Send", (100, 50), False
            def __str__(self): return 'button "Send"'
        return [Button()]

    def press_element(self, el): self.pressed.append(el.name)


class Pointer:
    def __init__(self): self.shown = []
    def hide(self): pass
    def show(self, x, y, label): self.shown.append((x, y, label))


class Mic:
    def start(self, rate, give): self.rate, self.give = rate, give
    def stop(self): pass


class Speaker:
    level = 0.0
    def __init__(self): self.heard, self.cuts = b"", 0
    speaking = property(lambda self: bool(self.heard))
    def start(self): pass
    def stop(self): pass
    def add(self, pcm): self.heard += pcm

    def cut(self):
        self.heard, self.cuts = b"", self.cuts + 1
        return 120


class Server:
    """Runs one scripted handler and keeps everything the app sent."""

    def __init__(self, script):
        self.got, self.headers, self.paths = [], [], []

        def handler(ws):
            self.headers.append(ws.request.headers)
            self.paths.append(ws.request.path)
            script(self, ws)
        self.server = serve(handler, "127.0.0.1", 0)
        self.url = "ws://127.0.0.1:%d" % self.server.socket.getsockname()[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def until(self, ws, test):
        """Read what the app sends until test(message) is true."""
        while True:
            message = json.loads(ws.recv(timeout=8))
            self.got.append(message)
            if test(message):
                return message


def kind(name):
    return lambda m: m.get("type") == name


class LiveTests(unittest.TestCase):
    def talk(self, script, line, mode="ask", answer=None, **settings):
        self.server = Server(script)
        self.addCleanup(self.server.server.shutdown)
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.events, self.desk, self.pointer = [], Desk(), Pointer()

        def emit(name, value):
            self.events.append((name, value))
            if name == "confirm" and value and answer is not None:
                c.answer(answer)
        c = self.c = app.Controller(self.desk, emit, self.pointer, pathlib.Path(self.home.name))
        c.settings.update(mode=mode, provider="OpenAI", **settings)
        self.mic, self.speaker = Mic(), Speaker()
        self.line = line("secret", url=self.server.url)
        talk = c.talk = live.Talk(c, self.line, app.Guarded, self.mic, self.speaker)
        thread = threading.Thread(target=talk.run, daemon=True)
        thread.start()
        thread.join(12)
        self.assertFalse(thread.is_alive())
        return talk

    def said(self, name):
        return [v for k, v in self.events if k == name]

    # ----- OpenAI

    def test_openai_hears_sees_and_answers(self):
        def script(s, ws):
            setup = s.until(ws, kind("session.update"))["session"]
            self.assertEqual({t["name"] for t in setup["tools"]}, {"look", "act"})
            ws.send(json.dumps({"type": "session.updated"}))
            while not hasattr(self.mic, "give"):
                time.sleep(.01)
            self.mic.give(b"\1\0" * 1200, .6)
            s.until(ws, kind("input_audio_buffer.append"))
            ws.send(json.dumps({"type": "input_audio_buffer.speech_started"}))
            picture = s.until(ws, kind("conversation.item.create"))
            self.assertTrue(picture["item"]["content"][1]["image_url"].startswith("data:image/jpeg;base64,"))
            ws.send(json.dumps({"type": "response.output_audio.delta", "item_id": "a1", "delta": base64.b64encode(b"\2\0" * 50).decode()}))
            ws.send(json.dumps({"type": "response.output_audio_transcript.delta", "delta": "It is "}))
            ws.send(json.dumps({"type": "response.output_audio_transcript.delta", "delta": "a button."}))
            ws.send(json.dumps({"type": "response.done", "response": {"status": "completed"}}))
            time.sleep(.1)  # your own words can come after the answer
            ws.send(json.dumps({"type": "conversation.item.input_audio_transcription.completed", "transcript": "What is this?"}))
            time.sleep(.2)
            ws.close()
        self.talk(script, live.OpenAILine)
        self.assertEqual(self.server.headers[0]["Authorization"], "Bearer secret")
        self.assertIn("model=gpt-realtime", self.server.paths[0])
        self.assertEqual(self.said("you"), ["What is this?"])
        self.assertEqual(self.said("say"), ["It is a button."])
        self.assertEqual(self.c.history.items[0]["a"], "It is a button.")
        self.assertEqual(self.mic.rate, 24000)

    def test_interrupting_cuts_the_voice(self):
        def script(s, ws):
            s.until(ws, kind("session.update"))
            ws.send(json.dumps({"type": "session.updated"}))
            ws.send(json.dumps({"type": "response.output_audio.delta", "item_id": "a1", "delta": base64.b64encode(b"\2\0" * 50).decode()}))
            ws.send(json.dumps({"type": "input_audio_buffer.speech_started"}))
            cut = s.until(ws, kind("conversation.item.truncate"))
            self.assertEqual((cut["item_id"], cut["audio_end_ms"]), ("a1", 120))
            ws.close()
        self.talk(script, live.OpenAILine)
        self.assertEqual(self.speaker.cuts, 1)

    def act(self, commands, results):
        def script(s, ws):
            s.until(ws, kind("session.update"))
            ws.send(json.dumps({"type": "session.updated"}))
            for n, (name, args) in enumerate([("look", {}), ("act", {"commands": commands})]):
                ws.send(json.dumps({"type": "response.output_item.done", "item": {
                    "type": "function_call", "status": "completed", "call_id": f"c{n}", "name": name, "arguments": json.dumps(args)}}))
                done = s.until(ws, lambda m: (m.get("item") or {}).get("type") == "function_call_output")
                results.append(json.loads(done["item"]["output"]))
            ws.close()
        return script

    def test_pressing_a_risky_button_still_asks(self):
        for answer in (True, False):
            results = []
            self.talk(self.act(["click #1"], results), live.OpenAILine, mode="do", answer=answer, live=True, ask=False)
            self.assertEqual(results[0]["elements"], ['#1 button "Send" at 100,50'])
            self.assertTrue(self.said("confirm")[0]["why"])
            self.assertEqual(self.desk.pressed, ["Send"] if answer else [])
            self.assertEqual("stopped" in results[1], not answer)

    def test_ask_can_point_but_never_press(self):
        results = []
        self.talk(self.act(["click #1", 'point #1 "here"'], results), live.OpenAILine, live=True, ask=False)
        self.assertEqual(self.desk.pressed, [])
        self.assertIn("refused", results[1]["happened"][0])
        self.assertEqual(self.pointer.shown[-1], (100, 50, "here"))

    def test_practice_touches_nothing(self):
        results = []
        self.talk(self.act(["click #1"], results), live.OpenAILine, mode="do", live=False)
        self.assertEqual(self.desk.pressed, [])

    def test_a_bad_key_is_explained(self):
        server = serve(lambda ws: None, "127.0.0.1", 0, process_request=lambda ws, r: ws.respond(401, "no"))
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        line = live.OpenAILine("bad", url="ws://127.0.0.1:%d" % server.socket.getsockname()[1])
        with self.assertRaises(models.ProviderError) as caught:
            line.open("", [])
        self.assertIn("didn't accept the key", models.explain(caught.exception, "OpenAI"))

    # ----- Gemini

    def test_gemini_talks_uses_tools_and_comes_back(self):
        calls = []

        def script(s, ws):
            setup = s.until(ws, lambda m: "setup" in m)["setup"]
            ws.send(json.dumps({"setupComplete": {}}))
            calls.append(setup["sessionResumption"])
            if len(calls) == 1:
                self.assertEqual(setup["model"], "models/gemini-live-1")
                ws.send(json.dumps({"sessionResumptionUpdate": {"newHandle": "h1", "resumable": True}}))
                ws.send(json.dumps({"toolCall": {"functionCalls": [{"id": "f1", "name": "look", "args": {}}]}}))
                s.until(ws, lambda m: "video" in (m.get("realtimeInput") or {}))
                answer = s.until(ws, lambda m: "toolResponse" in m)["toolResponse"]["functionResponses"][0]
                self.assertEqual((answer["id"], answer["name"]), ("f1", "look"))
                ws.close()  # Google does this every ten minutes
                return
            ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": "Which one "}}}))
            ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": "is it?"}}}))
            ws.send(json.dumps({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"data": base64.b64encode(b"\1\0").decode()}}]},
                                                  "outputTranscription": {"text": "The blue one."}}}))
            ws.send(json.dumps({"serverContent": {"turnComplete": True}}))
            time.sleep(.2)
            ws.close()
        self.talk(script, live.GeminiLine)
        self.assertEqual(calls, [{}, {"handle": "h1"}])
        self.assertEqual(self.server.headers[0]["x-goog-api-key"], "secret")
        self.assertNotIn("secret", self.server.paths[0])
        self.assertEqual((self.said("you"), self.said("say")), (["Which one is it?"], ["The blue one."]))

    def test_a_browser_named_while_talking_counts_at_once(self):
        def script(s, ws):
            s.until(ws, lambda m: "setup" in m)
            ws.send(json.dumps({"setupComplete": {}}))
            ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": "open YouTube in Ch"}}}))
            ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": "rome please"}}}))
            time.sleep(.3)
            self.browser = self.c.settings["browser"]
            ws.close()
        self.talk(script, live.GeminiLine)
        self.assertEqual(self.browser, "chrome")

    def test_gemini_keeps_a_recent_view_and_wakes_on_the_first_sound(self):
        class Quick(live.GeminiLine):
            every, idle = 0.1, 0.3

        def script(s, ws):
            s.until(ws, lambda m: "setup" in m)
            ws.send(json.dumps({"setupComplete": {}}))
            s.until(ws, lambda m: "video" in (m.get("realtimeInput") or {}))  # nobody has spoken yet
            self.desk.colour = "black"
            s.until(ws, lambda m: "video" in (m.get("realtimeInput") or {}))  # the change, between questions
            ws.send(json.dumps({"voiceActivity": {"type": "ACTIVITY_START"}}))
            time.sleep(.2)
            self.busy = self.c.talk.busy_until > time.monotonic()
            ws.close()
        self.talk(script, Quick)
        self.assertTrue(self.busy)

    def test_openai_sends_no_pictures_while_nobody_talks(self):
        self.assertEqual((live.OpenAILine.idle, live.GeminiLine.idle), (0.0, 3.0))

    # ----- parts

    def test_gate(self):
        gate = live.Gate()
        self.assertTrue(gate.open(.1, False))
        self.assertFalse(any(gate.open(.5, True) for _ in range(20)))  # its own voice from the loudspeaker
        self.assertEqual([gate.open(.9, True) for _ in range(3)], [False, False, True])  # you, over it

    def test_only_a_changed_screen_is_sent(self):
        a, b = Image.new("L", (160, 90), 255), Image.new("L", (160, 90), 255)
        self.assertEqual(live.changed(a, b), 0)
        b.paste(0, (0, 0, 40, 20))
        self.assertGreater(live.changed(a, b), .05)


class TakingTurns(unittest.TestCase):
    def test_it_listens_again_until_it_is_ended(self):
        with tempfile.TemporaryDirectory() as home:
            events = []
            c = app.Controller(Desk(), lambda *e: events.append(e), Pointer(), pathlib.Path(home))
            starts = []
            c.talk_start = lambda auto=False: starts.append(auto)
            c.speaker.say = lambda text: None
            self.assertTrue(c.live_start())
            c.run("What is this?")
            for _ in range(60):
                if len(starts) == 2:
                    break
                time.sleep(.1)
            self.assertEqual(starts, [True, True])
            c.live_end()
            self.assertFalse(c.chat)
            self.assertEqual([v for k, v in events if k == "live"], ["turns", "off"])


class ClaudeOptions(unittest.TestCase):
    def test_each_model_gets_only_what_it_accepts(self):
        self.assertIn("claude-opus-5-5", models.FALLBACK)
        for name in ("claude-haiku-4-5", "claude-sonnet-4-5"):
            self.assertTrue(models.NO_EFFORT.match(name))
        for name in ("claude-opus-5-5", "claude-haiku-5-5", "claude-sonnet-4-6", "claude-opus-4-8", "claude-opus-4-5"):
            self.assertFalse(models.NO_EFFORT.match(name))


if __name__ == "__main__":
    unittest.main()
