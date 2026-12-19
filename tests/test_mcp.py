"""The MCP server: same rules as the app, and only the user can allow a risky step."""
import io
import json
import subprocess
import sys
import unittest

from deepdive import app, mcp


class Desk:
    hidden, blocked = [], ()

    def __init__(self):
        self.ran = []

    def aim(self, *_):
        pass

    def capture(self):
        return b"jpeg", 1280, 720

    def elements(self, *_):
        return []

    def front_window(self):
        return "Flights - Google Chrome", "chrome"

    def front(self):
        return 7

    def focus(self, _):
        pass

    def name_at(self, *_):
        return ""

    def run(self, cmd, *_):
        self.ran.append(str(cmd))

    def settle(self, _):
        pass


def server(**settings):
    s = {**app.DEFAULTS, "live": True, "ask": False, **settings}
    asked = []
    srv = mcp.Server(Desk(), lambda: s, confirm=lambda q: asked.append(q) or s.get("answer", True))
    return srv, asked


def call(srv, name, **args):
    reply = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    return reply["result"]


class McpTests(unittest.TestCase):
    def test_look_then_act(self):
        srv, asked = server()
        self.assertTrue(call(srv, "act", command='click 5 5 "Search"')["isError"])  # must look first
        look = call(srv, "look")["content"]
        self.assertEqual(look[0]["mimeType"], "image/jpeg")
        self.assertIn("Google Chrome", look[1]["text"])
        self.assertFalse(call(srv, "act", command='click 5 5 "Search"')["isError"])
        self.assertEqual(srv.desk.ran, ['click 5 5 "Search"'])
        self.assertEqual(asked, [])

    def test_risky_steps_ask_the_person_and_a_no_stops_them(self):
        srv, asked = server(answer=False)
        call(srv, "look")
        result = call(srv, "act", command='type "hello\\n"')
        self.assertTrue(result["isError"])
        self.assertIn("didn't allow", result["content"][0]["text"])
        self.assertEqual(len(asked), 1)
        self.assertEqual(srv.desk.ran, [])

    def test_practice_mode_and_esc_are_respected(self):
        srv, _ = server(live=False)
        call(srv, "look")
        self.assertIn("Practice", call(srv, "act", command="scroll 5 5 3")["content"][0]["text"])
        srv, _ = server()
        call(srv, "look")
        srv.halted = True
        self.assertTrue(call(srv, "act", command="scroll 5 5 3")["isError"])
        self.assertEqual(srv.desk.ran, [])

    def test_talks_json_rpc_over_lines(self):
        srv, _ = server()
        out = io.StringIO()
        srv.serve(io.StringIO('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}\n'
                              '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                              '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\nnot json\n'), out)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "deepdive")
        self.assertEqual([t["name"] for t in replies[1]["result"]["tools"]], ["look", "act", "point"])
        self.assertEqual(replies[2]["error"]["code"], -32700)

    def test_the_real_process_answers(self):
        done = subprocess.run([sys.executable, "-m", "deepdive", "--mcp"], capture_output=True, text=True, timeout=60,
                              input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
                                    '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2], done.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
