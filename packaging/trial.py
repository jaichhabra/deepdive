"""Run real requests through Deepdive's agent on this machine's own screen, and keep a record of every step.

    python packaging/trial.py tasks.json out/

For a throwaway test machine (the GitHub workflow trial.yml): it acts for real and approves its own steps.
Never run it on a computer someone is using. tasks.json is a list of requests, or of {"name", "task"}.
The model comes from DEEPDIVE_MODEL (default claude-opus-5-5) and its key from ANTHROPIC_API_KEY.
For each request out/<name>/ gets step-NN.png (the screenshot the model saw) and log.jsonl (everything it did).
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from deepdive import core, desktop, models  # noqa: E402


class Recorder(core.UI):
    def __init__(self, folder):
        self.folder, self.start, self.said = folder, time.monotonic(), []
        self.file = open(folder / "log.jsonl", "w", encoding="utf-8")

    def write(self, kind, text):
        line = {"s": round(time.monotonic() - self.start, 1), "kind": kind, "text": text}
        self.file.write(json.dumps(line) + "\n")
        self.file.flush()
        print(f"  {line['s']:>6} {kind:<7} {str(text)[:160]}", flush=True)

    def log(self, kind, text):
        if kind == "say":
            self.said.append(text)
        self.write(kind, text)

    def approve(self, cmd, why):
        self.write("approve", f"{cmd}   ({why or 'every step'})")
        return True

    def point(self, x, y, label, width, height):
        self.write("point", f"{x},{y} {label}")

    def draw(self, shape, numbers, label, width, height):
        self.write("draw", f"{shape} {numbers} {label}")

    def wait_for_user(self):
        return False


class Watched:
    """The real desktop, keeping each screenshot it hands to the model."""

    def __init__(self, desk, folder, ui):
        self.desk, self.folder, self.ui, self.n = desk, folder, ui, 0

    def capture(self):
        shot = self.desk.capture()
        self.n += 1
        (self.folder / f"step-{self.n:02}.png").write_bytes(shot[0])
        self.ui.write("screen", f"step-{self.n:02}.png, front window: {self.desk.front_window()[0][:80]}")
        return shot

    def __getattr__(self, name):
        return getattr(self.desk, name)


class Counted:
    """The model, counting the replies and how long they took."""

    def __init__(self, model, ui):
        self.model, self.ui, self.calls = model, ui, 0

    @property
    def grid(self):
        return getattr(self.model, "grid", 0)

    def stream(self, system, text, png):
        self.calls += 1
        started, reply = time.monotonic(), []
        for chunk in self.model.stream(system, text, png):
            reply.append(chunk)
            yield chunk
        self.ui.write("model", f"reply {self.calls} in {time.monotonic() - started:.1f} s:\n" + "".join(reply))


def fresh_browser():
    """Each request starts with no browser (and on a Mac none of the apps the requests use) open, as after a restart."""
    if sys.platform == "win32":
        for program in ("chrome.exe", "msedge.exe", "firefox.exe"):
            subprocess.run(["taskkill", "/IM", program, "/F"], capture_output=True)
    else:
        for app in ("Google Chrome", "Safari", "TextEdit", "Calculator", "Notes"):
            subprocess.run(["pkill", "-x", app], capture_output=True)
    time.sleep(1.5)


def main():
    tasks = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    model_name = os.environ.get("DEEPDIVE_MODEL", "claude-opus-5-5")
    desk = desktop.get()
    summary = []
    for i, item in enumerate(tasks, 1):
        task = item["task"] if isinstance(item, dict) else item
        mode = item.get("mode", "do") if isinstance(item, dict) else "do"  # ask, teach or do
        name = item.get("name") if isinstance(item, dict) else None
        name = name or f"{i:02}-" + re.sub(r"[^a-z0-9]+", "-", task.lower())[:40].strip("-")
        folder = out / name
        folder.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {name}: {task}", flush=True)
        fresh_browser()
        ui = Recorder(folder)
        model = Counted(models.make("Claude", model_name, ""), ui)
        started = time.monotonic()
        error = ""
        try:
            core.Agent(Watched(desk, folder, ui), model, ui, threading.Event(), mode, live=True,
                       ask_every_step=False, max_turns=int(os.environ.get("DEEPDIVE_TURNS", "40"))).run(task)
        except Exception as e:  # what the app would show the user
            error = f"{type(e).__name__}: {e}"
            ui.write("error", error)
        summary.append({"name": name, "mode": mode, "task": task, "seconds": round(time.monotonic() - started),
                        "model_calls": model.calls, "said": ui.said, "error": error})
        ui.file.close()
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print("\n" + json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
