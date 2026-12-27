"""Start Deepdive, give it time, and check that it and its helper (the icon, which also draws) are still running.

    python packaging/smoke.py <command that starts Deepdive...>

Used by CI on machines nobody is looking at, so it proves only that Deepdive starts and stays up, not that it works.
Exits 1, with Deepdive's own output, if it stopped early, printed a traceback, or its helper never started.
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

WAIT = 30


def family(root):
    """Processes started by root, and by those, as {pid: command line}."""
    if sys.platform == "win32":
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Select-Object "
                              "ProcessId,ParentProcessId,CommandLine | ConvertTo-Json"], capture_output=True, text=True)
        rows = [(p["ProcessId"], p["ParentProcessId"], p["CommandLine"] or "") for p in json.loads(out.stdout)]
    else:
        out = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
        rows = [(int(a), int(b), c) for a, b, c in ((line.split(None, 2) + ["", ""])[:3] for line in out.splitlines())
                if a.isdigit() and b.isdigit()]
    kids, found = {root}, {}
    for _ in range(4):  # a launcher, Deepdive, its helpers
        for pid, parent, command in rows:
            if parent in kids and pid not in found:
                found[pid] = command
                kids.add(pid)
    return found


def main():
    command = sys.argv[1:]
    log = tempfile.TemporaryFile(mode="w+")
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    start = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env,
                             start_new_session=sys.platform != "win32")
    time.sleep(WAIT)
    alive = start.poll() is None
    helpers = family(start.pid)
    if alive:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(start.pid), "/T", "/F"], capture_output=True)
        else:
            os.killpg(start.pid, signal.SIGTERM)
        start.wait(15)
    log.seek(0)
    output = log.read()
    written = os.path.join(os.path.expanduser("~"), ".deepdive", "deepdive.log")  # a windowed app writes here
    if os.path.exists(written):
        with open(written, encoding="utf-8", errors="replace") as f:
            output += f.read()
    print(output[-6000:] or "(no output)")
    roles = [name for name in ("pet", "overlay") if any(re.search(rf"(--child |deepdive\.){name}\b", c) for c in helpers.values())]
    print(f"after {WAIT} s: running={alive}, helpers={roles}")
    # The window's page server logs a browser hanging up on it (the web view closing): that isn't Deepdive failing.
    serious = re.sub(r"Exception occurred during processing of request.*?(ConnectionResetError|BrokenPipeError)[^\n]*",
                     "", output, flags=re.S)
    problems = [p for p, bad in (("it stopped early", not alive), ("it printed a traceback", "Traceback" in serious),
                                 ("its helper should be the icon and nothing else", roles != ["pet"])) if bad]
    if problems:
        sys.exit("Deepdive failed to start: " + ", ".join(problems))
    print("Deepdive started and stayed up.")


if __name__ == "__main__":
    main()
