"""Entry point. The installed app also starts its helper processes through here."""
import sys


def run():
    if sys.argv[1:2] == ["--child"]:
        if sys.argv[2] == "pet":
            from deepdive import pet as part
        else:
            from deepdive import overlay as part
        part.serve()
        return
    if sys.argv[1:2] == ["--uninstall"]:
        from deepdive.uninstall import main
        main()
        return
    windowed = sys.stderr is None  # started without a console (pythonw, or the installed app)
    if windowed:
        sys.stderr = log()
    try:
        from deepdive.app import main
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        if windowed and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Deepdive stopped because of an error.\n\nThe details are in "
                                             "deepdive.log in the .deepdive folder in your user folder.",
                                             "Deepdive", 0x10)
        raise


def log():
    """Where errors go when there is no console to show them. Holds only the last run."""
    import pathlib
    folder = pathlib.Path.home() / ".deepdive"
    try:
        folder.mkdir(exist_ok=True)
        return open(folder / "deepdive.log", "w", encoding="utf-8", buffering=1)
    except OSError:
        return None


if __name__ == "__main__":
    run()
