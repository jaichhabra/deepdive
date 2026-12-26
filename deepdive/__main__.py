"""Entry point. The installed app also starts its helper processes through here."""
import sys


def run():
    # Python starts some helpers (a cleanup process for shared locks) by running sys.executable -c "...". In the
    # installed app sys.executable is Deepdive itself, so without this each helper opened a whole second Deepdive.
    import multiprocessing
    multiprocessing.freeze_support()
    certificates()
    unseen = sys.stderr is None or (  # started without a console (pythonw, or the installed app)
        sys.platform == "darwin" and getattr(sys, "frozen", False) and not sys.stderr.isatty())
    if sys.argv[1:2] == ["--child"]:
        if unseen and sys.platform == "darwin":
            sys.stderr = log(sys.argv[2] + ".log")
        if sys.argv[2] == "pet":
            from deepdive import pet as part
        else:
            from deepdive import overlay as part
        part.serve()
        return
    if sys.argv[1:2] == ["--doctor"]:
        from deepdive.doctor import main
        main()
        return
    if sys.argv[1:2] == ["--mcp"]:
        if sys.stderr is None:
            sys.stderr = log("mcp.log")
        for stream in (sys.stdin, sys.stdout):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
        from deepdive.mcp import main
        main()
        return
    if sys.argv[1:2] == ["--uninstall"]:
        from deepdive.uninstall import main
        main()
        return
    windowed = unseen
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


def certificates():
    """A Mac's Python looks for the certificates of secure connections in a folder that exists only where python.org's
    installer made it. In the installed app that meant every Mac but the one it was built on, so no model could be
    reached. macOS keeps its own list, with the ones a workplace or an antivirus adds: ask that instead."""
    if sys.platform != "darwin":
        return
    import os
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        if not os.environ.get("SSL_CERT_FILE") and os.path.exists("/etc/ssl/cert.pem"):
            os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"


def log(name="deepdive.log"):
    """Where errors go when there is no console to show them. One file per run; the last three earlier runs that
    had something to say stay next to it, as deepdive.1.log (the newest) to deepdive.3.log."""
    import os
    import pathlib
    folder = pathlib.Path.home() / ".deepdive"
    try:
        folder.mkdir(exist_ok=True)
        new, old = folder / name, [folder / name.replace(".log", f".{n}.log") for n in (1, 2, 3)]
        moving = folder / (name + ".moving")
        try:
            if new.stat().st_size:
                os.replace(new, moving)  # first: Windows refuses while a running Deepdive writes in it, and both share it
                for at, to in ((old[1], old[2]), (old[0], old[1]), (moving, old[0])):
                    if at.exists():
                        os.replace(at, to)
        except OSError:
            pass
        return open(new, "a", encoding="utf-8", buffering=1)
    except OSError:
        return None


if __name__ == "__main__":
    run()
