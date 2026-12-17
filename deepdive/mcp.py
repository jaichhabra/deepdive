"""`deepdive --mcp`: lets a coding agent (Claude Code, Codex, Cursor...) see the screen and act through Deepdive.

It speaks MCP over stdin and stdout: one JSON-RPC message per line. Everything goes through the same rules
as the app: the block list and "share one app", practice mode, "ask before every step", and a question on the
user's own screen before anything risky, which the agent cannot answer for them. Esc twice turns acting off
until the server is started again.
"""
import base64
import json
import pathlib
import sys
import threading
import time

from . import __version__, core, privacy

HOME = pathlib.Path.home() / ".deepdive"
PROTOCOL = "2025-06-18"

TOOLS = [
    {"name": "look",
     "description": "A picture of the screen, the window in front, and the buttons and fields in it, numbered (#3). "
                    "Numbers and coordinates are valid until the next look. Apps on the user's block list are blacked out.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "act",
     "description": "Do one step, written in Deepdive's command language. Coordinates are pixels of the last look's picture.\n"
                    "click #N | fill #N \"text\" | click X Y \"what you are clicking\" [right|double] | type \"text\" "
                    "(\\n presses Enter) | press KEY[+KEY] | scroll X Y NOTCHES | drag X1 Y1 X2 Y2 | launch \"app\" | "
                    "open \"https://...\" | wait MS.\n"
                    "Risky steps (sending, paying, deleting, Enter, opening things...) wait for the user to allow them "
                    "on their own screen. Look again afterwards: the screen will have changed.",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "point",
     "description": "Show the user something: a ring with a label around a numbered element or a spot of the last look.",
     "inputSchema": {"type": "object", "properties": {
         "element": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"},
         "label": {"type": "string"}}}},
]


def ask_user(question):
    """A yes/no question on the user's own screen. Only a person at the computer can answer it."""
    if sys.platform == "win32":
        import ctypes
        # yes/no, question mark, on top of everything, brought forward
        return ctypes.windll.user32.MessageBoxW(None, question, "Deepdive: allow this?", 0x4 | 0x20 | 0x40000 | 0x10000) == 6
    import subprocess
    script = ('display dialog item 1 of argv with title "Deepdive: allow this?" '
              'buttons {"Don\'t allow", "Allow"} default button "Don\'t allow"')
    done = subprocess.run(["osascript", "-e", f"on run argv\n{script}\nend run", question],
                          capture_output=True, text=True)
    return "Allow" in done.stdout


class Server:
    def __init__(self, desk, settings, confirm=ask_user, pointer=None):
        self.desk, self.settings, self.confirm, self.pointer = desk, settings, confirm, pointer
        self.elements, self.size = [], None
        self.halted = False
        self.stop = threading.Event()  # only ends waits; acting is turned off by `halted`

    # ----- the three tools

    def look(self, _):
        s = self.settings()
        self.desk.blocked = privacy.terms(s["blocked"])
        self.desk.aim(s["share_only"], False, None)
        picture, width, height = self.desk.capture()
        self.size = (width, height)
        self.elements = self.desk.elements(width, height)
        title, app = self.desk.front_window()
        lines = [f"Screen picture {width}x{height}. In front: {title or '(no title)'} ({app or 'unknown app'})."]
        if self.desk.hidden:
            lines.append("Blacked out for privacy: " + ", ".join(self.desk.hidden))
        if self.elements:
            lines.append("Elements (valid until the next look):")
            lines += [f"#{i} {el} at {el.at[0]},{el.at[1]}" for i, el in enumerate(self.elements, 1)]
        return [{"type": "image", "data": base64.b64encode(picture).decode(), "mimeType": "image/jpeg"},
                {"type": "text", "text": "\n".join(lines)}]

    def act(self, args):
        if self.halted:
            raise ValueError("The user pressed Esc twice, so acting is off until Deepdive's MCP server is started again.")
        cmd = core.parse(str(args.get("command", "")))
        if not cmd or cmd.name in ("say", "done") or cmd.name in core.DRAW or cmd.name == "show":
            raise ValueError("That isn't a step I can do. Use the forms listed in this tool's description.")
        if not self.size:
            raise ValueError("Call look first: coordinates and element numbers come from its picture.")
        s, (width, height) = self.settings(), self.size
        self.desk.blocked = privacy.terms(s["blocked"])
        el = None
        if cmd.name in ("tap", "fill"):
            if not 1 <= cmd.args[0] <= len(self.elements):
                raise ValueError(f"There is no element #{cmd.args[0]}. Look again.")
            el = self.elements[cmd.args[0] - 1]
            why = core.element_risk(cmd.name, el, cmd.args[1] if cmd.name == "fill" else "")
            shown = f'fill {el} with "{cmd.args[1]}"' if cmd.name == "fill" else f"click {el}"
        else:
            why, shown = core.risk(cmd), str(cmd)
            if cmd.name == "click":
                real = self.desk.name_at(cmd.args[0], cmd.args[1], width, height)
                if real and core.RISKY_LABEL.search(real):
                    why = f'clicks "{real}"'
        if not s["live"]:
            return [{"type": "text", "text": f"Practice mode is on in Deepdive's settings, so nothing was done. "
                                             f"It would: {shown}" + (f" (and ask first: {why})" if why else "")}]
        if cmd.name != "wait" and (why or s["ask"]):
            front = self.desk.front()
            question = (f"A coding agent wants Deepdive to:\n\n{shown}\n\n"
                        + (f"Deepdive asks because it {why}." if why else "You asked to approve every step."))
            if not self.confirm(question):
                raise ValueError(f"The user didn't allow: {shown}")
            if front:
                self.desk.focus(front)  # the question took the focus
        if self.halted:
            raise ValueError("The user pressed Esc twice, so I stopped.")
        if self.pointer:
            self.pointer.hide()
        if cmd.name == "tap":
            self.desk.press_element(el)
        elif cmd.name == "fill":
            self.desk.fill_element(el, cmd.args[1])
        else:
            self.desk.run(cmd, width, height)
        if cmd.name != "wait":
            self.desk.settle(self.stop)
        self.size = None  # numbers and coordinates are stale now
        return [{"type": "text", "text": f"Done: {shown}. Look again to see the result."}]

    def point(self, args):
        if not self.size:
            raise ValueError("Call look first.")
        if "element" in args:
            n = int(args["element"])
            if not 1 <= n <= len(self.elements):
                raise ValueError(f"There is no element #{n}.")
            x, y = self.elements[n - 1].at
        else:
            x, y = int(args["x"]), int(args["y"])
        from .desktop import to_screen
        sx, sy = to_screen(x, y, self.size, self.desk.screen_size())
        if self.pointer:
            self.pointer.show(sx, sy, str(args.get("label", ""))[:80])
        return [{"type": "text", "text": "Shown."}]

    # ----- JSON-RPC

    def handle(self, message):
        """One request -> its response, or None for a notification."""
        method, rid = message.get("method"), message.get("id")
        if rid is None:
            return None
        if method == "initialize":
            asked = (message.get("params") or {}).get("protocolVersion")
            result = {"protocolVersion": asked or PROTOCOL, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "deepdive", "version": __version__},
                      "instructions": "Look, then act one step at a time, then look again. The user can stop you "
                                      "with Esc twice and must allow risky steps on their own screen."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = message.get("params") or {}
            tool = {"look": self.look, "act": self.act, "point": self.point}.get(params.get("name"))
            if not tool:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "Unknown tool."}}
            try:
                result = {"content": tool(params.get("arguments") or {}), "isError": False}
            except Exception as e:  # the agent should read what went wrong and try another way
                result = {"content": [{"type": "text", "text": str(e) or type(e).__name__}], "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"No method {method}."}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def watch_esc(self):
        """Esc twice within a second turns acting off, as in the app."""
        was, last = False, 0.0
        while not self.stop.is_set():
            try:
                down = self.desk.key_down("esc")
            except Exception:
                return
            if down and not was:
                if time.monotonic() - last < 1:
                    self.halted = True
                    self.stop.set()
                last = time.monotonic()
            was = down
            time.sleep(0.03)

    def serve(self, reader, writer):
        for line in reader:
            line = line.strip()
            if not line:
                continue
            try:
                reply = self.handle(json.loads(line))
            except ValueError:
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Not JSON."}}
            if reply is not None:
                writer.write(json.dumps(reply) + "\n")
                writer.flush()


def main():
    from . import desktop
    from .app import load_settings
    from .overlay import Pointer

    out = sys.stdout
    sys.stdout = sys.stderr  # stdout carries only protocol messages
    desk = desktop.get()
    pointer = Pointer()
    server = Server(desk, lambda: load_settings(HOME / "settings.json"), pointer=pointer)
    threading.Thread(target=server.watch_esc, daemon=True).start()
    try:
        server.serve(sys.stdin, out)
    finally:
        pointer.close()
