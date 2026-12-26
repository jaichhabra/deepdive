"""`deepdive --doctor`: is everything ready? Each line says what is fine or what to do about it.

It looks at the screen once (the picture stays in memory and is thrown away), never clicks or types,
and only shows whether a key is saved, never the key itself.
"""
import os
import pathlib
import platform
import sys

from . import __version__

HOME = pathlib.Path.home() / ".deepdive"


def connection():
    """Whether a secure connection can be made at all, whatever the key. Sends nothing of yours."""
    import urllib.error
    import urllib.request

    from . import models
    try:
        urllib.request.urlopen("https://generativelanguage.googleapis.com/", timeout=15).close()
    except urllib.error.HTTPError:
        pass  # it answered: that is all we asked
    except Exception as e:
        return False, "Secure connection", models.explain(e, "Gemini")
    return True, "Secure connection", "works"


def version():
    from . import news
    try:
        found = news.newest()
    except Exception as e:
        return None, "Newest version", f"couldn't look it up ({e})"
    if news.numbers(found) > news.numbers(__version__):
        return None, "Newest version", f"{found} is out. Get it at {news.SITE}#download"
    return None, "Newest version", "you have it"


def checks():
    """[(ok, what, detail)]. ok is True, False, or None for information."""
    from . import desktop, models
    from .app import keychain, load_settings

    out = [(None, "Deepdive", f"{__version__} on {platform.system()} {platform.release()}, Python {platform.python_version()}")]
    s = load_settings(HOME / "settings.json")
    if s["updates"]:
        out.append(version())

    try:
        desk = desktop.get()
        missing = desk.missing_permissions()
        if missing:
            out.append((False, "Permissions", "Allow " + " and ".join(missing) +
                        " in System Settings > Privacy & Security, then start Deepdive again."))
        _, width, height = desk.capture()
        out.append((True, "Seeing the screen", f"works ({width}x{height} picture)"))
        if desk.access or desktop.MAC:
            found = len(desk.elements(width, height))
            out.append((True, "Reading buttons and fields", f"works ({found} in the window in front)"))
        else:
            out.append((False, "Reading buttons and fields", "not available, so Deepdive clicks by sight only"))
    except Exception as e:
        out.append((False, "Seeing the screen", f"failed: {e}"))

    out.append(connection())
    provider, model = s["provider"], s["model"] or models.PROVIDERS.get(s["provider"], ("",))[0]
    out.append((None, "Model", f"{provider}{', ' + model if model else ''}"))
    env = models.PROVIDERS.get(provider, (None, None, None))[2]
    key = (keychain(provider) if s["remember_key"] else "") or (os.environ.get(env, "") if env else "")
    if provider.startswith("Demo"):
        out.append((False, "Key", "Demo mode only pretends. Choose a model and add its key in Settings."))
    elif env and not key:
        out.append((False, "Key", f"none saved for {provider}. Paste it in Settings and turn on Remember."))
    else:
        try:
            found = models.available(provider, key)
            ok = not model or not found or model in found
            out.append((ok, "Key and model", f"{provider} answered ({len(found)} models)" if ok else
                        f"{provider} answered, but {model} isn't one of your models. Pick another in Settings."))
        except Exception as e:
            out.append((False, "Key and model", models.explain(e, provider)))

    out.append((None, "Mode", f"{s['mode'].title()}; " + ("acts for real" if s["live"] else "practice: shows steps, doesn't act")
                + ("; asks before every step" if s["ask"] else "; asks before risky steps")))
    blocked = [line for line in s["blocked"].splitlines() if line.strip()]
    out.append((None, "Block list", f"{len(blocked)} apps or sites" if blocked else "empty"))

    try:
        import sounddevice
        mic = sounddevice.query_devices(kind="input")
        out.append((True, "Microphone", mic["name"]))
    except Exception:
        out.append((False, "Microphone", "none found, so you'll need to type"))
    try:
        from . import voice
        out.append((True, "Speech to text", "downloads about 140 MB the first time you talk" if voice.first_time()
                    else "ready, works offline"))
    except Exception as e:
        out.append((False, "Speech to text", str(e)))

    try:
        log = (HOME / "deepdive.log").read_text(encoding="utf-8", errors="replace")
        if "Traceback" in log:
            out.append((False, "Last run", "ended with an error. The details are in .deepdive/deepdive.log"))
    except OSError:
        pass
    return out


def report():
    lines = []
    for ok, what, detail in checks():
        mark = "  " if ok is None else "OK" if ok else "!!"
        lines.append(f"{mark}  {what}: {detail}")
    problems = sum(1 for line in lines if line.startswith("!!"))
    lines.append("")
    lines.append("Everything looks ready." if not problems else
                 f"{problems} thing{'s' if problems > 1 else ''} to fix (marked !!).")
    return "\n".join(lines)


def main():
    text = report()
    if sys.stdout is not None:
        print(text)
    elif sys.platform == "win32":  # the installed app has no console
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Deepdive check", 0x40)
