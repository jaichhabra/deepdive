"""Is everything ready? `deepdive --doctor`, and Check Deepdive in Settings. Each line says what is fine or what to do.

It looks at the screen once (the picture stays in memory and is thrown away), sends the chosen model one word and a plain
grey picture to see whether it answers, never clicks or types,
and only shows whether a key is saved, never the key itself.
"""
import io
import os
import pathlib
import platform
import re
import sys
import threading
import time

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


def answers(provider, model, key, wait=40):
    """Ask the chosen model for one word about a small grey picture, the way a request does. A key can be fine while the
    model behind it takes no requests, or is so busy that nothing comes back."""
    from . import models
    from PIL import Image
    picture, said, start = io.BytesIO(), [], time.monotonic()
    Image.new("RGB", (320, 180), "#cccccc").save(picture, "JPEG")

    def ask():
        try:
            said.append("".join(models.make(provider, model, key).stream(
                "Reply with one word.", "Say ready.", picture.getvalue())).strip())
        except Exception as e:
            said.append(e)
    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    thread.join(wait)
    took = time.monotonic() - start
    if not said:
        return False, "Answers", f"{model} said nothing for {wait} seconds. It's busy: try again later, or choose another in Settings."
    if isinstance(said[0], Exception):
        return False, "Answers", models.explain(said[0], provider)
    if not said[0]:
        return False, "Answers", f"{model} sent back an empty answer. Choose another in Settings."
    return True, "Answers", f"{model} answered in {took:.0f} s" + (", which is slow. Another may be quicker" if took > 12 else "")


def checks(desk=None, key=""):
    """[(ok, what, detail)]. ok is True, False, or None for information. The app gives its own desktop, and the key when
    that isn't saved."""
    from . import desktop, models
    from .app import keychain, load_settings

    out = [(None, "Deepdive", f"{__version__} on {platform.system()} {platform.release()}, Python {platform.python_version()}")]
    s = load_settings(HOME / "settings.json")
    if s["updates"]:
        out.append(version())

    try:
        desk = desk or desktop.get()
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
    key = key or (keychain(provider) if s["remember_key"] else "") or (os.environ.get(env, "") if env else "")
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
            if ok and env:  # one on this computer may need minutes to load
                out.append(answers(provider, model, key))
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
        if any("Traceback" in text for text in logs()):
            out.append((False, "Error log", "an error was written down in the last day. It's in .deepdive/deepdive.log"))
    except OSError:
        pass
    return out


def logs():
    """What this run and the one before it wrote down, if that was in the last day."""
    found = []
    for name in ("deepdive.1.log", "deepdive.log"):
        file = HOME / name
        if file.exists() and time.time() - file.stat().st_mtime < 86400:
            found.append(file.read_text(encoding="utf-8", errors="replace"))
    return found


def clean(text):
    """Without what says who you are: your name on this computer, keys and email addresses."""
    home = str(pathlib.Path.home())
    for way in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = re.sub(re.escape(way), "~", text, flags=re.I)
    if len(pathlib.Path.home().name) > 2:
        text = re.sub(rf"\b{re.escape(pathlib.Path.home().name)}\b", "you", text, flags=re.I)
    text = re.sub(r"\b(sk-|sk_|AIza|AQ\.|gsk_|key=|Bearer )[\w.-]{6,}", r"\1...", text)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "(an email address)", text)


def words(found, share=False):
    """The result as text. share: to send to someone else, so cleaned, and with the end of the error log."""
    lines = []
    for ok, what, detail in found:
        if share and ok and what == "Microphone":
            detail = "found"  # its name is often its owner's
        lines.append(f"{'  ' if ok is None else 'OK' if ok else '!!'}  {what}: {detail}")
    problems = sum(1 for ok, *_ in found if ok is False)
    lines += ["", "Everything looks ready." if not problems else f"{problems} thing{'s' if problems > 1 else ''} to fix (marked !!)."]
    if share:
        try:
            last = [line.rstrip()[:300] for text in logs() for line in text.splitlines() if line.strip()][-25:]
        except OSError:
            last = []
        lines += ["", "The end of the error log:", *last] if last else []
    return clean("\n".join(lines)) if share else "\n".join(lines)


def main():
    text = words(checks())
    if sys.stdout is not None:
        print(text)
    elif sys.platform == "win32":  # the installed app has no console
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Deepdive check", 0x40)
