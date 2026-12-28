"""Open Deepdive when the computer starts, as its icon only. The system keeps this, so there is nothing to go stale in
our own settings: a shortcut in Windows' Startup folder, or a small file for macOS to read when you log in."""
import os
import pathlib
import sys

MAC = sys.platform == "darwin"
BUNDLE = "app.deepdive.desktop"  # as in packaging/build.py
QUIET = "--hidden"
# Windows' own list of what the user switched off in Task Manager
LIST = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"


def place():
    if MAC:
        return pathlib.Path.home() / "Library" / "LaunchAgents" / f"{BUNDLE}.plist"
    return pathlib.Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/Deepdive.lnk"


def on():
    return place().exists() and (MAC or not _switched_off())


def _switched_off(forget=False):
    """Whether Task Manager says no to it. forget: take that back, because the user just said yes here."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LIST, 0, winreg.KEY_READ | (winreg.KEY_SET_VALUE if forget else 0)) as key:
            if forget:
                winreg.DeleteValue(key, place().name)
                return False
            return bool(winreg.QueryValueEx(key, place().name)[0][0] & 1)
    except (OSError, IndexError):
        return False


def switch(want):
    """Turn it on or off. Raises RuntimeError in plain words when it can't."""
    where = place()
    if not want:
        where.unlink(missing_ok=True)
        return
    where.parent.mkdir(parents=True, exist_ok=True)
    (_mac if MAC else _windows)(where)


def _windows(where):
    import comtypes
    import comtypes.client
    frozen = getattr(sys, "frozen", False)
    comtypes.CoInitialize()
    try:
        link = comtypes.client.CreateObject("WScript.Shell", dynamic=True).CreateShortcut(str(where))
        link.TargetPath = sys.executable if frozen else str(pathlib.Path(sys.executable).with_name("pythonw.exe"))
        link.Arguments = QUIET if frozen else f"-m deepdive {QUIET}"
        link.WorkingDirectory = str(pathlib.Path(sys.executable).parent if frozen else pathlib.Path(__file__).parent.parent)
        link.Description = "Deepdive, when the computer starts"
        link.Save()
    finally:
        comtypes.CoUninitialize()
    _switched_off(forget=True)


def _mac(where):
    import plistlib
    if getattr(sys, "frozen", False):
        from AppKit import NSBundle
        app = str(NSBundle.mainBundle().bundlePath())
        if app.startswith("/Volumes/") or "/AppTranslocation/" in app:  # gone after a restart
            raise RuntimeError("Drag Deepdive into Applications first, and open it from there.")
        # through macOS's own "open", as from the Dock: then the permissions count and only one copy runs
        start = {"ProgramArguments": ["/usr/bin/open", "-g", "-a", app, "--args", QUIET]}
    else:
        start = {"ProgramArguments": [sys.executable, "-m", "deepdive", QUIET], "WorkingDirectory": str(pathlib.Path(__file__).parent.parent)}
    where.write_bytes(plistlib.dumps({"Label": BUNDLE, "RunAtLoad": True, "AssociatedBundleIdentifiers": BUNDLE, **start}))
