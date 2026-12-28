"""Mac check: rings, the answer beside the icon and the dimmed screen for drawing a box lie above another app.

    python packaging/marks.py [folder for photos]

Nothing looked at this up to 0.6.10, where they were drawn behind the app in front.
"""
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASKED = [("drawing", {"shape": "circle", "at": [310, 310, 60], "label": "here"}, {"hide": True}),
         ("bubble", {"bubble": "The answer is beside the icon."}, {"bubble": None}),
         ("picker", {"pick": True}, {"pick": False}),
         ("drawing", {"shape": "ring", "at": [310, 310], "label": "again"}, {"hide": True})]


def order(windows):
    """Titles of our windows and "app" for everyone else's ordinary windows, front to back."""
    return [str(w.get("kCGWindowName")) if "Deepdive " in str(w.get("kCGWindowName")) else "app"
            for w in windows if "Deepdive " in str(w.get("kCGWindowName")) or not w.get("kCGWindowLayer")]


def main():
    import Quartz
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "view")
    out.mkdir(parents=True, exist_ok=True)
    pet = subprocess.Popen([sys.executable, "-m", "deepdive.pet"], cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    time.sleep(4)
    subprocess.run(["open", "-a", "TextEdit", str(ROOT / "README.md")], check=True)  # in front, and large
    time.sleep(5)
    size = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size
    subprocess.run(["osascript", "-e", 'tell application "TextEdit" to set bounds of front window to '
                    f"{{0, 30, {int(size.width)}, {int(size.height)}}}"], timeout=30)
    time.sleep(1)
    wrong = []
    for turn, (name, do, undo) in enumerate(ASKED):
        for message, wait in ((do, 2), (undo, 1)):
            pet.stdin.write(json.dumps(message) + "\n")
            pet.stdin.flush()
            time.sleep(wait)
            if message is do:
                subprocess.run(["screencapture", "-x", str(out / f"marks-{turn}-{name}.png")])
                seen = order(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0))
                fine = "app" in seen and f"Deepdive {name}" in seen and seen.index(f"Deepdive {name}") < seen.index("app")
                print("OK " if fine else "!! ", name, seen)
                wrong += [] if fine else [name]
    pet.kill()
    subprocess.run(["pkill", "-x", "TextEdit"])
    sys.exit(f"behind another app: {wrong}" if wrong else 0)


if __name__ == "__main__":
    main()
