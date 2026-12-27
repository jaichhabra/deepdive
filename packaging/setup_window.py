"""Deepdive-Setup.exe: a small window that installs for this user only, so it needs no administrator.

For testing: --silent --dir <folder> --no-register  (no window, no shortcut, no registry entry)
"""
import ctypes
import os
import pathlib
import queue
import shutil
import subprocess
import sys
import tarfile
import threading
import winreg

from PIL import Image, ImageDraw, ImageTk

from deepdive import __version__, layer, tile
from deepdive.uninstall import KEY, MARKER, SHORTCUT

HERE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).parent))
HOME = pathlib.Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Deepdive"
WEBVIEW = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def running():
    """The app holds this name while it is open."""
    handle = ctypes.windll.kernel32.OpenMutexW(0x100000, False, "Local\\DeepdiveRunning")
    if handle:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
    return bool(handle)


def has_webview():
    for root, path in ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{WEBVIEW}"),
                       (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{WEBVIEW}"),
                       (winreg.HKEY_CURRENT_USER, rf"Software\{WEBVIEW}")):
        try:
            with winreg.OpenKey(root, path) as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def install(target, register=True, progress=lambda part: None):
    if running():
        raise RuntimeError("Deepdive is open. Right-click its icon on the desktop, choose Quit, then try again.")
    if target.exists() and any(target.iterdir()) and not (target / MARKER).exists():
        raise RuntimeError(f"{target} already has other files in it, so I left it alone.")
    fresh = target.with_name(target.name + ".new")
    if fresh.exists():
        shutil.rmtree(fresh)
    fresh.mkdir(parents=True)
    total, packed = 0, HERE / "payload.tar.xz"
    with open(packed, "rb") as raw, tarfile.open(fileobj=raw, mode="r|xz") as pack:
        for f in pack:
            pack.extract(f, fresh, filter="data")
            total += f.size
            progress(raw.tell() / packed.stat().st_size)
    (fresh / MARKER).write_text("registered" if register else "portable")
    if target.exists():
        shutil.rmtree(target)
    fresh.rename(target)
    exe = target / "Deepdive.exe"
    if register:
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:DD_LINK); $s.TargetPath = $env:DD_EXE;"
                  " $s.WorkingDirectory = $env:DD_DIR; $s.Description = 'Help with whatever is on your screen'; $s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, timeout=60,
                       env={**os.environ, "DD_LINK": str(SHORTCUT), "DD_EXE": str(exe), "DD_DIR": str(target)},
                       creationflags=subprocess.CREATE_NO_WINDOW)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            for name, value in (("DisplayName", "Deepdive"), ("DisplayVersion", __version__),
                                ("Publisher", "Deepdive"), ("InstallLocation", str(target)),
                                ("DisplayIcon", str(exe)), ("UninstallString", f'"{exe}" --uninstall'),
                                ("QuietUninstallString", f'"{exe}" --uninstall --silent')):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, total // 1024)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 1)
    return exe


def window(target):
    import tkinter as tk

    layer.real_pixels()
    root = tk.Tk()
    root.title("Install Deepdive")
    root.iconbitmap(str(HERE / "deepdive.ico"))
    root.resizable(False, False)
    u = root.winfo_fpixels("1i") / 96
    w, h = round(460 * u), round(520 * u)
    root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}")
    view = tk.Label(root, bd=0, cursor="arrow")
    view.pack()
    water = Image.new("RGBA", (w, h), "#f5f6f6")
    inbox = queue.Queue()
    s = {"mood": "happy", "title": "Install Deepdive", "text": "For your account only. No administrator needed.",
         "button": "Install", "part": None, "shown": 0.0, "i": 0, "hover": False, "exe": None}
    place = (w / 2 - 120 * u, 414 * u, w / 2 + 120 * u, 466 * u)

    def picture():
        page = water.copy()
        size = round(150 * u)
        page.alpha_composite(tile.render(s["mood"], s["i"] / 40, size), ((w - size) // 2, round(96 * u)))
        d = ImageDraw.Draw(page)
        d.text((w / 2, 316 * u), s["title"], fill="#131819", font=layer.font(27 * u), anchor="mm")
        face = layer.font(15 * u, bold=False)
        for n, line in enumerate(layer.wrap(s["text"], face, 380 * u, 3)[0]):
            d.text((w / 2, (352 + n * 21) * u), line, fill="#596466", font=face, anchor="mm")
        l, t, r, b = place
        shape = Image.new("RGBA", (round(r - l) * 3, round(b - t) * 3), (0, 0, 0, 0))
        pen, box = ImageDraw.Draw(shape), (0, 0, shape.width - 1, shape.height - 1)
        if s["part"] is None:
            pen.rounded_rectangle(box, 12 * u * 3, fill="#2f3738" if s["hover"] else "#131819")
        else:  # the button turns into the progress bar
            s["shown"] += (s["part"] - s["shown"]) * 0.2
            pen.rounded_rectangle(box, 12 * u * 3, fill="#dfe3e3")
            full = shape.height + (shape.width - shape.height) * s["shown"]
            pen.rounded_rectangle((0, 0, full, shape.height - 1), 12 * u * 3, fill="#6fd6e1")
        page.alpha_composite(shape.resize((round(r - l), round(b - t)), Image.LANCZOS), (round(l), round(t)))
        label = s["button"] if s["part"] is None else f"{round(s['shown'] * 100)}%"
        d.text((w / 2, (t + b) / 2), label, fill="#131819" if s["part"] is not None else "#ffffff",
               font=layer.font(16 * u), anchor="mm")
        return page

    def work():
        try:
            exe = install(target, progress=lambda part: inbox.put({"part": part}))
            text = "Find it in the Start menu any time."
            if not has_webview():
                text = "One thing is missing: Microsoft's WebView2 Runtime. Get it from microsoft.com first."
            inbox.put({"part": None, "exe": exe, "mood": "love", "title": "Deepdive is installed", "text": text, "button": "Open Deepdive"})
        except Exception as e:
            inbox.put({"part": None, "mood": "oops", "title": "Installation failed", "text": str(e), "button": "Try again"})

    def press(e=None):
        if s["part"] is not None or (e and not inside(e)):
            return
        if s["exe"]:
            subprocess.Popen([str(s["exe"])], cwd=str(s["exe"].parent))
            root.destroy()
            return
        s.update(part=0.0, shown=0.0, mood="working", title="Installing", text="This takes a few seconds.")
        threading.Thread(target=work, daemon=True).start()

    def inside(e):
        return place[0] < e.x < place[2] and place[1] < e.y < place[3]

    def move(e):
        s["hover"] = inside(e)
        view.configure(cursor="hand2" if s["hover"] and s["part"] is None else "arrow")

    def tick():
        while not inbox.empty():
            s.update(inbox.get())
        s["i"] = (s["i"] + 1) % 40
        image = ImageTk.PhotoImage(picture())
        view.configure(image=image)
        view.image = image
        root.after(30, tick)

    view.bind("<Motion>", move)
    view.bind("<ButtonRelease-1>", press)
    root.bind("<Return>", lambda _: press())
    root.bind("<space>", lambda _: press())
    tick()
    root.mainloop()


def main():
    args = sys.argv[1:]
    target = pathlib.Path(args[args.index("--dir") + 1]) if "--dir" in args else HOME
    if "--silent" in args:
        install(target, "--no-register" not in args)
    else:
        window(target)


if __name__ == "__main__":
    main()
