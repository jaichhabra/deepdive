"""Removes an installed copy on Windows. Runs as `Deepdive.exe --uninstall` from Settings > Apps."""
import ctypes
import os
import pathlib
import shutil
import subprocess
import sys
import winreg

from deepdive import startup

KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Deepdive"
MARKER = "deepdive-installed.txt"  # written by the installer; nothing without it is ever deleted
SHORTCUT = pathlib.Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Deepdive.lnk"


def main():
    silent = "--silent" in sys.argv
    folder = pathlib.Path(sys.executable).resolve().parent
    if not getattr(sys, "frozen", False) or not (folder / MARKER).exists():
        sys.exit("This copy of Deepdive was not put here by its installer.")
    if not silent:
        text = ("Remove Deepdive from this computer?\n\nYour settings, notes and earlier answers stay in the "
                ".deepdive folder of your user folder. Delete that folder too if you want them gone.")
        if ctypes.windll.user32.MessageBoxW(None, text, "Deepdive", 0x1 | 0x20) != 1:
            return
    if "registered" in (folder / MARKER).read_text():
        SHORTCUT.unlink(missing_ok=True)
        startup.switch(False)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        except OSError:
            pass
    shutil.rmtree(pathlib.Path.home() / ".deepdive" / "window", ignore_errors=True)  # only what the window had prepared
    # a program cannot delete itself while it runs, so a small helper waits and does it
    script = ("Wait-Process -Id $env:DD_PID -ErrorAction SilentlyContinue; Start-Sleep 1; "
              "Remove-Item -LiteralPath $env:DD_DIR -Recurse -Force")
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
                     env={**os.environ, "DD_PID": str(os.getpid()), "DD_DIR": str(folder)},
                     cwd=os.environ.get("TEMP", "C:\\"), creationflags=subprocess.CREATE_NO_WINDOW)
