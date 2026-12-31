"""The app window (HTML in a native webview) and the glue to the agent."""
import base64
import copy
import ctypes
import io
import itertools
import json
import os
import pathlib
import platform
import queue
import random
import socket
import sys
import threading
import time

from PIL import Image

from . import __version__, core, cover, desktop, hotkey, live, models, news, privacy, startup, voice, wake
from .core import Agent, Memory, UI
from .history import History, keep
from .overlay import Pointer
from .pet import Pet

HOME = pathlib.Path.home() / ".deepdive"
UI_FILE = pathlib.Path(__file__).parent / "ui" / "index.html"
DEFAULTS = {"provider": "Demo (no key)", "model": "", "live": False, "ask": True, "speak": False,
            "remember_key": False, "mode": "ask", "blocked": "", "share_only": "", "background": False,
            "instructions": "", "buddy": "glass", "onboarded": False, "history": True, "live_model": "", "shortcuts": [],
            "call_trust": True, "browser": "", "wake": False, "wake_phrase": "Hey Deepy", "updates": True,
            "welcome_page": 0, "open_key": "Ctrl+Alt+D"}


def load_settings(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        settings = {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in DEFAULTS.items()}
    except (OSError, ValueError, AttributeError):
        settings = dict(DEFAULTS)
    settings["shortcuts"] = shortcuts(settings["shortcuts"])
    if settings["provider"] in models.PROVIDERS:
        settings["model"] = models.usable(settings["provider"], settings["model"])
    return settings


def shortcuts(items):
    """Only well-formed ones, without repeats: {"mode": "ask", "text": "..."}."""
    kept = []
    for i in items:
        if isinstance(i, dict) and i.get("mode") in ("ask", "teach", "do") and str(i.get("text") or "").strip():
            one = {"mode": i["mode"], "text": str(i["text"]).strip()[:500]}
            if one not in kept:
                kept.append(one)
    return kept[:30]


def keychain(provider, value=None):
    """Read, store (value) or clear (value='') a key in the system keychain."""
    try:
        import keyring
        if value is None:
            return keyring.get_password("deepdive", provider) or ""
        if value:
            keyring.set_password("deepdive", provider, value)
        else:
            keyring.delete_password("deepdive", provider)
    except Exception:  # no keychain available, or nothing to delete
        pass
    return ""


class Controller(UI):
    """Everything the window can do. Only its public methods are visible to the page (see Api)."""

    def __init__(self, desk, emit, pointer, home=HOME):
        self.desk, self.emit, self.pointer = desk, emit, pointer
        self.settings_path = home / "settings.json"
        self.settings = load_settings(self.settings_path)
        self.memory = Memory(home / "memory.json")
        self.history = History(home / "history.json")
        self.said = []
        self.key = ""
        self.vault, self.vault_lock = {}, threading.Lock()  # keys read from the keychain, by provider
        self.model_made, self.model_lock = (None, None), threading.Lock()  # (settings, model) of the last request
        self.stop_flag = threading.Event()
        self.worker = None
        self.target = None
        self.expected_pointer = None
        self.approval = self.step = None  # (event, result) while waiting on the user
        self.speaker = voice.Speaker()
        self.recorder, self.asking = voice.Recorder(), False
        self.listening = False
        self.mic_lock, self.session = threading.Lock(), None  # opening takes a moment, and clicks come in pairs
        self.lock = threading.Lock()
        self.pet = None
        self.window_shown = lambda shown: None  # set by main()
        self.first_seen = lambda: None  # set by main()
        self.quit = lambda: None  # set by main()
        self.tucked = False  # only Dip is on screen
        self.heard_hint = False
        self.reply = []
        self.showed = 0.0  # when the window was last given a part of an answer
        self.failed = False
        self.talk = None  # the open live line
        self.phrases = None  # while talking to the icon: what was said, one instruction at a time
        self.waker = wake.Wake(self)
        self.trusted = False  # "Allow all steps" was pressed during this request
        self.routine = False  # what it asks about now is an ordinary step
        self.to_side = lambda: None  # moves the window out of the middle of the screen
        self.chat = False  # live with a model that can't listen: we listen again after each answer
        self.newer, self.look_now = "", threading.Event()  # a version that came out after this one
        self.part = None  # the part of the screen that Ask is about, as it was when the box was drawn
        self.picking = self.was_tucked = False  # the box is being drawn
        self.open_key, self.key_taken = None, False  # the shortcut for the window (set by main), and whether another app has it
        self.in_front = lambda: False  # set by main()

    # ----- called by the window

    def saved_key(self, provider=None):
        """The key kept in the keychain. Read once: a Mac may ask for the password each time, and waits for it."""
        provider = provider or self.settings["provider"]
        if not self.settings["remember_key"]:
            return ""
        with self.vault_lock:
            if not self.vault.get(provider):
                self.vault[provider] = keychain(provider)
            return self.vault[provider]

    def state(self):
        provider = self.settings["provider"]
        return {**self.settings, "providers": {n: p[0] for n, p in models.PROVIDERS.items()},
                # the window opens with this, so it doesn't wait for the keychain: until that was read, take it as there
                "has_key": bool(self.key or (self.settings["remember_key"] and self.vault.get(provider, True))),
                "mac": desktop.MAC, "missing": self.desk.missing_permissions(),
                "version": __version__, "newer": self.newer if self.settings["updates"] else "",
                "part": self.part["small"] if self.part else "", "key_taken": self.key_taken, "startup": startup.on()}

    def save(self, changes):
        old = self.settings["provider"]
        for name, value in changes.items():
            if name in DEFAULTS and type(value) is type(DEFAULTS[name]):
                self.settings[name] = value
        self.settings["shortcuts"] = shortcuts(self.settings["shortcuts"])
        if changes.get("history") is False:
            self.history.clear()
        if self.settings["provider"] not in models.PROVIDERS:
            self.settings["provider"] = DEFAULTS["provider"]
        self.settings["model"] = models.usable(self.settings["provider"], self.settings["model"])
        if self.pet and "buddy" in changes:
            self.pet.send(buddy=self.settings["buddy"])
        provider = self.settings["provider"]
        if provider != old:
            self.key = ""
            self.saved_key()  # is there one? The window shows it
        key = str(changes.get("key", "")).strip()
        if key:
            self.key = key
        if changes.get("remember_key") is False:
            keychain(provider, "")
            self.vault.pop(provider, None)
        elif self.settings["remember_key"] and self.key and self.key != self.vault.get(provider):
            keychain(provider, self.key)
            self.vault[provider] = keychain(provider)
            if key and self.vault[provider] != key:
                self.emit("error", "Your key works for now, but this computer's keychain didn't keep it. You'll need to paste it again next time.")
        self.settings["wake_phrase"] = " ".join(self.settings["wake_phrase"].split())[:40] or DEFAULTS["wake_phrase"]
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        keep(self.settings_path, json.dumps(self.settings))
        if self.settings["mode"] != "ask":
            self.part = None
        if "wake" in changes:
            self.wake_sync()
        if "open_key" in changes:
            self.key_sync()
        if changes.get("updates"):
            self.look_now.set()
        return self.state()

    def news_watch(self, wait=8):
        """Look for a newer version once the window is up and then once a day, or when that is switched on in Settings.
        Not before the introduction is done: who just installed Deepdive has the newest one."""
        while True:
            self.look_now.wait(wait)
            self.look_now.clear()
            wait = news.DAY
            if self.settings["updates"] and self.settings["onboarded"]:
                self.newer = news.newer()
                self.emit("newer", self.newer)

    def first_look(self, wait=3):
        """On a Mac, once for each version. With the permission given, macOS 15 and later still ask at the first picture
        whether Deepdive may look at the screen directly. That question landed on top of the first task; now it comes
        as Deepdive opens. The picture is thrown away."""
        time.sleep(wait)
        seen = self.settings_path.with_name("seen")
        if "Screen Recording" in self.desk.missing_permissions() or (seen.exists() and seen.read_text() == __version__):
            return
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        keep(seen, __version__)
        try:
            self.desk.picture()
        except Exception:
            return  # the first task says it, with the buttons that put it right
        if int(platform.mac_ver()[0].split(".")[0] or 0) >= 15:
            self.emit("info", "I can see your screen now. If macOS asks whether Deepdive may access it directly, press Allow.")
            for _ in range(60):  # the question can come ten seconds after the picture
                time.sleep(wait / 6)
                self.desk.uncover()

    def check_newer(self):
        """The Check for updates button: look now, also when the daily look is off. The newer version, "" when this is
        the newest, None when the website can't be reached."""
        try:
            found = news.newest()
        except Exception:
            return None
        self.newer = found if news.numbers(found) > news.numbers(__version__) else ""
        return self.newer

    def get_newer(self):
        """Download the installer in the browser, so that the computer checks it like any other download. True then;
        from source it opens the download page. Always our own address, never one that came with the version number."""
        file = bool(getattr(sys, "frozen", False))
        self.desk.open_url(news.SITE + (("download/Deepdive.dmg" if desktop.MAC else "download/Deepdive-Setup.exe")
                                        if file else "#download"))
        if self.desk.make_way:  # Safari asks in the middle of the screen whether this site may download
            wide, tall = self.desk.screen_size()
            self.desk.make_way((wide // 2, tall // 2), (wide * 2 // 3, tall * 3 // 5))
        return file

    def key_sync(self):
        self.key_taken = bool(self.open_key and not self.open_key.use(self.settings["open_key"]))

    def key_pressed(self):
        """The shortcut that works in every app: the window, ready to type in, or away with it when it is in front."""
        if self.picking:
            return
        if self.tucked or not self.in_front():
            self.show_window()
        else:
            self.tuck()

    def start_with(self, want):
        """Open when the computer starts, or not. Returns a problem, or ""."""
        try:
            startup.switch(bool(want))
        except Exception as e:
            return f"That didn't work. {e}"
        return ""

    def check(self):
        """Look at everything that has to work. {"lines": [(ok, what, detail)], "text": the same, to send to someone}."""
        from . import doctor
        desk = copy.copy(self.desk)  # what this one looks at is nothing to do with a request that may be running
        desk.only, desk.target = "", None
        found = doctor.checks(desk, self.key or self.saved_key())
        return {"lines": found, "text": doctor.words(found, share=True)}

    def get_key(self):
        """Where Google hands out free Gemini keys."""
        self.desk.open_url("https://aistudio.google.com/apikey")

    def report(self):
        """Where a problem can be told. The person pastes what they want to say; nothing goes along by itself."""
        self.desk.open_url("https://github.com/jaichhabra/deepdive/issues/new")

    def wake_sync(self):
        self.waker.start() if self.settings["wake"] else self.waker.stop()

    def woke(self, rest):
        """The wake phrase was heard. Anything said after it in the same breath is the first instruction."""
        if self.busy() or self.listening:
            return
        if self.pet and (self.tucked or not rest):
            self.pet.bubble(f"“{rest}”" if rest else "Yes?")
        self.talk_start(auto=True, phrases=True)
        if rest and self.phrases:
            self.phrases.put(rest)

    def run(self, task):
        task = str(task).strip()
        with self.lock:
            if task and self.talk:
                threading.Thread(target=self.talk.say, args=(task,), daemon=True).start()
                return True
            if not task or self.busy():
                return False
            self.stop_flag.clear()
            self.speaker.stop()
            self.expected_pointer, self.reply, self.said = None, [], []
            self.trusted = False
            self.notice(task)
            self.worker = threading.Thread(target=self._work, args=(task,), daemon=True)
            self.emit("you", task)
            self.emit("busy", True)
            self.worker.start()
        return True

    def fresh(self):
        """Start over: the next request knows nothing of this conversation."""
        if not self.busy():
            self.memory.turns = []
            self.unpick()

    def past(self):
        return self.history.items[::-1]

    def past_remove(self, at, question):
        self.history.remove(at, question)

    def past_clear(self):
        self.history.clear()

    def available(self, provider, key=""):
        """The models this key can use, or what is wrong with it."""
        try:
            own = provider == self.settings["provider"]
            key = str(key).strip() or (self.key if own else "") or self.saved_key(provider)
            found = models.available(provider, key)
            return {"models": found, "problem": "" if found else "No models were found there."}
        except Exception as e:
            return {"models": [], "problem": models.explain(e, provider)}

    def permissions(self):
        """What macOS still has to allow."""
        return self.desk.missing_permissions()

    def permit(self, name):
        """Ask macOS for one permission. Returns what is still missing."""
        self.desk.request_permission(str(name))
        return self.desk.missing_permissions()

    def reopen(self):
        """Quit and open again: only then does macOS let Deepdive use a new Screen Recording permission."""
        self.desk.open_again()
        self.quit()

    def block_current(self):
        """Add the app the user was last in to the block list."""
        try:
            _, app = self.desk.describe(self.target)
        except Exception:
            app = ""
        if not app:
            return self.state()
        lines = [l for l in self.settings["blocked"].split("\n") if l.strip()]
        if app.lower() not in [l.strip().lower() for l in lines]:
            lines.append(app)
        return self.save({"blocked": "\n".join(lines)})

    def open_apps(self):
        try:
            return self.desk.open_apps()
        except Exception:
            return []

    def memories(self):
        return list(self.memory.facts)

    def forget(self, index):
        if 0 <= index < len(self.memory.facts):
            del self.memory.facts[index]
            self.memory.save()

    def mic_test(self, on):
        """Shows the live level only: nothing is kept or sent. Returns a problem, or ""."""
        if on:
            try:
                if not self._open_mic():
                    return ""
            except Exception as e:
                return f"The microphone isn't available. {e}"
            self._meter(True)
            threading.Thread(target=self._listen, args=(False, self.session), daemon=True).start()
        elif not on:
            self.talk_stop(discard=True)
        return ""

    def show_window(self):
        self.tucked = False
        self.window_shown(True)
        if self.pet:
            self.pet.bubble(None)

    def tuck(self):
        """Leave only Dip on the screen."""
        if not (self.pet and self.pet.alive()):
            return False
        self.tucked = True
        self.window_shown(False)
        return True

    def ask_dip(self):
        """Talking to the icon with the window hidden."""
        if self.busy() or not self.tuck():
            return False
        self.talk_start(auto=True, phrases=True)
        return True

    def tap(self):
        """A click on the icon: finish speaking, or show the window, or hide it again. Never stops work."""
        if self.listening and not self.talk:
            self.talk_stop()
        elif self.tucked:
            self.show_window()
        else:
            self.tuck()

    # ----- a part of the screen

    def pick(self):
        """Let the person draw a box around what they want to ask about. The picture is taken right then: our window,
        which was out of the way for it, may lie on top of that part afterwards."""
        was = self.tucked
        if self.picking or self.busy() or self.listening or not self.settings["onboarded"] or not self.tuck():
            return False
        self.picking, self.was_tucked = True, was
        self.pet.send(pick=True)
        return True

    def picked(self, at):
        """at: the box on the screen (left, top, right, bottom), or None when it was called off."""
        if not self.picking:
            return
        try:
            if at:
                time.sleep(0.15)  # the dimming goes a moment after the box is drawn
                self.part = self._cut_out(tuple(at))
                if self.settings["mode"] != "ask":
                    self.save({"mode": "ask"})
        except Exception as e:
            self.tell("error", str(e))
        finally:
            self.pet.send(pick=False)
            self.picking = False
        if at or not self.was_tucked:
            self.show_window()
        self.emit("state", self.state())

    def unpick(self):
        if self.part and not self.busy():
            self.part = None
            self.emit("state", self.state())

    def _cut_out(self, at):
        self.desk.blocked = privacy.terms(self.settings["blocked"])
        self.desk.aim("", False, self.target)
        shot = self.desk.capture(at)
        if self.desk.hidden:
            self.emit("info", "Covered my eyes for: " + ", ".join(self.desk.hidden))
        small = Image.open(io.BytesIO(shot[0]))
        small.thumbnail((360, 120))
        out = io.BytesIO()
        small.save(out, "JPEG", quality=80)
        return {"at": at, "shot": shot, "elements": self.elements(*shot[1:], at),
                "small": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()}

    def aim(self):
        """What this request may see, and where it works. A part was drawn on the whole screen, whatever is shared."""
        s = self.settings
        self.desk.aim("" if self.part else s["share_only"], s["background"] and s["mode"] == "do", self.target)

    def look(self):
        """What the model sees now."""
        return self.desk.capture(self.part["at"]) if self.part else self.desk.capture()

    def elements(self, width, height, part=None):
        """What can be pressed, with its place in the picture."""
        part = part or (self.part and self.part["at"])
        if not part:
            return self.desk.elements(width, height)
        left, top, right, bottom = part
        screen, kx, ky = self.desk.screen_size(), width / (right - left), height / (bottom - top)
        found = self.desk.elements(round(screen[0] * kx), round(screen[1] * ky))
        for el in found:
            el.at = el.at[0] - round(left * kx), el.at[1] - round(top * ky)
        return [el for el in found if 0 <= el.at[0] < width and 0 <= el.at[1] < height]

    def on_screen(self, x, y, width, height):
        """The place on the screen of a place in the picture."""
        left, top, right, bottom = self.part["at"] if self.part else (0, 0, *self.desk.screen_size())
        x, y = desktop.to_screen(x, y, (width, height), (right - left, bottom - top))
        return left + x, top + y

    def icon_talk(self):
        """Talk from the icon's menu: in the window when it is open, to the icon when it is hidden."""
        if self.tucked:
            self.ask_dip()
        else:
            self.talk_start(auto=True, phrases=True)

    def stop(self):
        self.stop_flag.set()
        if self.talk:
            self.talk.end()
        self._chat_over()
        self.talk_stop(discard=True)
        self.speaker.stop()
        self.pointer.hide()
        for waiting in (self.approval, self.step):
            if waiting:
                waiting[0].set()

    def notice(self, words):
        """Keeps the browser the user names ("open it in Chrome"), so the next request uses it too."""
        if m := core.BROWSER.search(words or ""):
            if m[1].lower() != self.settings["browser"]:
                self.settings["browser"] = m[1].lower()
                self.settings_path.parent.mkdir(parents=True, exist_ok=True)
                keep(self.settings_path, json.dumps(self.settings))

    def answer(self, allow):
        """allow: True for this step, False, or "rest" for every ordinary step until this request ends."""
        if self.approval:
            if allow == "rest" and self.routine:  # a yes to something serious is a yes to that alone
                self.trusted = True
            self.approval[1].append(bool(allow))
            self.approval[0].set()

    def next_step(self):
        if self.step:
            self.step[1].append(True)
            self.step[0].set()

    def talk_start(self, auto=False, phrases=False):
        """auto: stop by itself when the person stops talking. phrases: carry out each instruction as it is said."""
        if self.listening or self.busy():
            return
        if voice.unasked():  # macOS asks first. The icon and the shortcuts go on working meanwhile
            if not self.asking:
                self.asking = True
                threading.Thread(target=self._first_talk, args=(auto, phrases), daemon=True).start()
            return
        self.speaker.stop()
        try:
            if not self._open_mic():
                return
        except Exception as e:
            self._chat_over()
            self.tell("error", f"The microphone isn't available. {e}")
            return
        threading.Thread(target=voice.warm, daemon=True).start()  # ready by the time you finish
        self._meter(True)
        self.mood("listening")
        if self.pet and self.tucked and not self.heard_hint:
            self.heard_hint = True
            self.pet.bubble("Listening. Click the icon when you finish.")
        elif self.pet:
            self.pet.bubble(None)
        if phrases:
            self.phrases = queue.Queue()
            self.phrases.cancelled = False
            threading.Thread(target=self._do_phrases, args=(self.phrases,), daemon=True).start()
            threading.Thread(target=self._listen_phrases, args=(self.session,), daemon=True).start()
        else:
            threading.Thread(target=self._listen, args=(auto, self.session), daemon=True).start()

    def _first_talk(self, auto, phrases):
        try:
            voice.permit(self.desk.uncover)
        except Exception as e:
            self._chat_over()
            self.tell("error", str(e) if isinstance(e, RuntimeError) else f"The microphone isn't available. {e}")
            return
        finally:
            self.asking = False
        if auto:
            self.talk_start(auto, phrases)
        else:  # the keys were let go long ago
            self.tell("info", "I can hear you now. Hold the keys again and talk.")

    def _listen_phrases(self, session):
        """Each pause ends one instruction, which is written down and done while the next one is said."""
        cut, deaf, said = voice.Phrases(), 0, self.phrases
        while self.listening and self.session is session:
            now = time.monotonic()
            if self.speaker.speaking or now < deaf:  # it is reading an answer aloud: that isn't you
                if self.speaker.speaking:
                    if now >= deaf and cut.heard >= 3 and (audio := self.recorder.cut()):
                        said.put(audio)  # what you were saying when it began
                    deaf = now + 0.5  # a loudspeaker may be a little behind
                self.recorder.cut()
                cut.heard, cut.start = 0, now
                time.sleep(0.05)
                continue
            level = self.recorder.level
            if self.pet:
                self.pet.send(level=round(level, 2))
            self.emit("level", round(level, 2))
            verdict = cut.feed(level, time.monotonic())
            if verdict == "phrase" and (audio := self.recorder.cut()):
                said.put(audio)
            elif verdict == "quiet" and not said.unfinished_tasks and not self.busy():  # in this order: see _do_phrases
                self.talk_stop(discard=True)
                if not cut.any:
                    self.tell("info", "Nothing was heard. Click the icon to try again.")
            time.sleep(0.05)

    def _do_phrases(self, said):
        key = self.key if self.settings["provider"] == "OpenAI" else None
        language = None  # guessed from the first instruction, then kept for this talk
        while (audio := said.get()) is not None:
            try:
                text = audio if isinstance(audio, str) else voice.transcribe(audio, key, language)[0].strip()
                language = language or voice.heard_language
                if len(text) > 1 and self.tucked and self.pet:
                    self.pet.bubble(f"“{text}”")  # so you know it caught you, before it acts
                while self.busy() and not said.cancelled:  # the one before it finishes first
                    time.sleep(0.05)
                if len(text) > 1 and not said.cancelled:
                    self.run(text)
            except Exception as e:
                self.mood("oops")
                self.tell("error", f"I couldn't turn that into words. {e}")
            finally:
                said.task_done()  # only once it has begun: until then the silence is no reason to stop listening

    # ----- live

    def live_start(self):
        """Talk back and forth until it is ended. OpenAI and Gemini keep a line open; the rest take turns."""
        if self.busy() or self.listening or self.chat:
            return False
        s = self.settings
        self.speaker.stop()
        if s["provider"].startswith("Demo"):  # it would answer every sentence with "this is the demo"
            self.tell("info", "A live call needs a real model. Open Settings, choose Gemini or OpenAI and add your key.")
            return False
        if s["provider"] not in live.PROVIDERS:
            self.chat = True
            self.live_state("turns")
            self.talk_start(auto=True)
            return True
        self.stop_flag.clear()
        self.live_state("calling")
        self.worker = threading.Thread(target=self._live, daemon=True)
        self.worker.start()
        return True

    def _live(self):
        s, why, bad = self.settings, "", False
        try:
            key = self.key or self.saved_key()
            talk = live.Talk(self, live.make(s["provider"], s["live_model"], key), Guarded)
            self.talk = talk
            if not self.stop_flag.is_set():
                talk.run()
            why = talk.why
        except Exception as e:
            why, bad = models.explain(e, s["provider"]), True
        finally:
            stopped, self.talk = self.stop_flag.is_set(), None
            self.stop_flag.set()  # takes a question that is still open off the screen
            self.pointer.hide()
            self.live_state("off")
            self.mood("oops" if bad else "idle")
            if why and not stopped:
                self.tell("error" if bad else "info", why)

    def live_end(self):
        self.stop()

    def live_mute(self, on):
        if self.talk:
            self.talk.muted = bool(on)

    def live_state(self, name):
        if self.pet:
            self.pet.send(listening=name == "on")
        self.emit("live", name)
        self.mood("listening" if name == "on" else "thinking" if name == "calling" else "idle")

    def live_level(self, level):
        if self.pet:
            self.pet.send(level=round(level, 2))
        self.emit("level", round(level, 2))

    def live_keep(self, question, answer):
        self.memory.add(question or "(no words)", answer)
        if self.settings["history"] and question:
            try:
                self.history.add(self.settings["mode"], question, answer)
            except OSError:
                pass

    def _listen_again(self):
        """Taking turns: wait until the answer has been read out, then listen."""
        while self.busy() or self.speaker.speaking:
            if not self.chat:
                return
            time.sleep(0.1)
        time.sleep(0.4)  # a loudspeaker may be a little behind
        if self.chat:
            self.talk_start(auto=True)

    def _chat_over(self):
        if self.chat:
            self.chat = False
            self.live_state("off")

    def _meter(self, on):
        if self.pet:
            self.pet.send(listening=on)
        self.emit("listening", on)

    def _open_mic(self):
        """False when it is open already."""
        voice.permit(getattr(self.desk, "uncover", lambda: None))
        with self.mic_lock:
            if self.listening:
                return False
            self.recorder.start()
            self.listening, self.session = True, object()
            return True

    def _listen(self, auto, session):
        end = voice.Endpoint()
        while self.listening and self.session is session:  # not the recording after this one
            level = self.recorder.level
            if self.pet:
                self.pet.send(level=round(level, 2))
            self.emit("level", round(level, 2))
            verdict = end.feed(level, time.monotonic()) if auto else None
            if verdict == "done":
                self.talk_stop()
            elif verdict == "silent":
                self.talk_stop(discard=True)
                self.tell("info", "Nobody spoke, so I ended the live talk." if self.chat else
                          "Nothing was heard. Click the icon to try again.")
                self._chat_over()
            time.sleep(0.05)

    def talk_stop(self, discard=False):
        with self.mic_lock:  # the meter and a click may both end it
            if not self.listening:
                return
            self.listening = False
            audio = self.recorder.stop()
        self._meter(False)
        if said := self.phrases:  # talking to the icon: the last instruction joins the others, in order
            self.phrases = None
            if discard:
                said.cancelled = True  # stopped: what wasn't done yet is dropped
                while not said.empty():
                    said.get_nowait()
            elif audio:
                said.put(audio)
            said.put(None)
            if discard:
                self.mood("idle")
            return
        self.mood("idle" if discard or not audio else "thinking")
        if audio and not discard:
            threading.Thread(target=self._hear, args=(audio,), daemon=True).start()
        elif self.chat and not discard:
            self._chat_over()

    # ----- worker side

    def tell(self, kind, text):
        """Say something in the window, or in Dip's bubble when only Dip is there."""
        if text == desktop.UNSEEN:  # with the buttons that put it right
            self.emit("permit", {"why": text, "missing": self.desk.missing_permissions()})
        else:
            self.emit(kind, text)
        if self.tucked and self.pet:
            self.pet.bubble(text)

    def mood(self, name):
        if self.pet:
            self.pet.mood(name)
        self.emit("mood", name)

    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def _model(self):
        s = self.settings
        wanted = s["provider"], s["model"], self.key or self.saved_key()
        with self.model_lock:  # kept: its connection stays open, and Claude's library takes seconds to load
            if self.model_made[0] != wanted:
                self.model_made = wanted, models.make(*wanted)
            return self.model_made[1]

    def prepare(self):
        """At the start: read the key and load what the first request needs, so that one doesn't wait for it."""
        self.saved_key()
        try:
            self._model()
        except Exception:  # no key or model yet; the first request says it
            pass

    def _work(self, task):
        s = self.settings
        self.failed = False
        self.mood("thinking")
        try:
            wanted = task.lower().startswith("open ") and privacy.match(task[5:], privacy.terms(s["blocked"]))
            if wanted:
                self.mood("shy")
                self.tell("info", f"{wanted} is on your block list, so I won't open it.")
                return
            try:
                model = self._model()
                threading.Thread(target=model.ready, daemon=True).start()
            except Exception as e:  # missing key, package or model name
                self.tell("info", str(e))
                model = None
            if s["mode"] == "do" and s["live"] and model:
                self.to_side()
            Agent(Guarded(self), model, self, self.stop_flag, s["mode"], s["live"], s["ask"],
                  self.memory, s["instructions"][:4000]).run(task)
        except Exception as e:
            self.failed = True
            why = models.explain(e, s["provider"])
            self.tell("error", why)
            if sys.stderr:  # the log: without this nobody could tell later what went wrong
                print(time.strftime("%d %b %H:%M"), why, file=sys.stderr)
        finally:
            private = getattr(self.desk, "hidden", None)
            self.mood("oops" if self.failed else "idle" if self.stop_flag.is_set()
                      else "shy" if private else "happy")
            if self.stop_flag.is_set() or s["mode"] != "ask":
                self.pointer.hide()
            if not self.memory.facts and self.said == ["Forgotten."]:
                self.history.clear()  # "forget everything" means this too
            elif self.settings["history"]:
                try:
                    self.history.add(s["mode"], task, "\n".join(self.said))
                except OSError:  # a full or read-only disk must not break the answer
                    pass
            self.emit("busy", False)
            if self.chat:
                if self.failed:
                    self._chat_over()
                else:
                    threading.Thread(target=self._listen_again, daemon=True).start()

    def _hear(self, audio):
        try:
            key = self.key if self.settings["provider"] == "OpenAI" else None
            if not key and voice.first_time():
                self.tell("info", "Getting speech recognition ready. The first time, it downloads about 140 MB; after that it works offline.")
            text, engine = voice.transcribe(audio, key)
            if text:
                self.run(text)
            else:
                self.mood("oops")
                self.tell("info", "I couldn't make that out. Could you say it again?")
                if self.chat:
                    self._listen_again()
        except Exception as e:
            self._chat_over()
            self.mood("oops")
            self.tell("error", f"I couldn't turn that into words. {e}")

    def saying(self, text):
        if not self.tucked and time.monotonic() - self.showed > 0.08:  # often enough to read along
            self.showed = time.monotonic()
            self.emit("saying", text)

    def log(self, kind, text):
        self.emit(kind, text)
        if kind == "say":
            self.said.append(text)
        if kind == "action":
            self.mood("working")
        if kind == "say" and self.tucked and self.pet and self.pet.alive():  # hidden: it keeps working, the icon answers
            self.reply.append(text)
            self.pet.bubble("\n".join(self.reply))
        elif kind == "say" and self.tucked:
            self.show_window()  # an answer nobody can see is no answer
        elif kind in ("info", "error") and self.tucked and self.pet and not self.reply:
            self.pet.bubble(text)
        if kind == "say" and (self.settings["speak"] or self.chat):
            self.speaker.say(text)

    def _bare(self, window):
        """The desktop, the taskbar or Dip: nothing anyone works in."""
        shell = getattr(self.desk, "is_shell", None)
        return bool(shell and shell(window)) or self.desk.describe(window)[0].startswith("Deepdive ")

    def approve(self, cmd, why):
        talking = self.talk or self.phrases
        if (self.trusted or (talking and self.settings["call_trust"])) and not core.serious(why):
            return True  # the user said to go on; spending, sending, deleting and signing in still ask
        done, result = threading.Event(), []
        self.routine = not core.serious(why)  # before the question is open to an answer
        self.approval = (done, result)
        # The work goes on in whatever is in front now (a browser it just opened, say), not where the request began.
        front = self.desk.front() if hasattr(self.desk, "front") else None
        if front and front != (os.getpid() if desktop.MAC else app_window()) and not self._bare(front):
            self.target = front
        self.show_window()
        self.emit("confirm", {"command": str(cmd), "why": why or "you asked to approve every action", "routine": self.routine})
        while not done.wait(0.1) and not self.stop_flag.is_set():
            pass
        self.approval = None
        self.emit("confirm", None)
        self.pointer.hide()
        allowed = bool(result and result[0]) and not self.stop_flag.is_set()
        if allowed:
            if not self.desk.background:  # clicking Allow took focus away
                self.desk.focus(self.desk.target if self.desk.only else self.target)
            self.expected_pointer = None  # the user moved the mouse to answer
        return allowed

    def point(self, x, y, label, width, height):
        sx, sy = self.on_screen(x, y, width, height)
        if way := getattr(self.desk, "make_way", None):
            way((sx, sy))  # our own window would hide the ring
        self.pointer.show(sx, sy, label)
        self.emit("point", label)

    def draw(self, shape, numbers, label, width, height):
        size, screen = (width, height), self.desk.screen_size()
        if shape == "circle":
            wide = self.part["at"][2] - self.part["at"][0] if self.part else screen[0]
            at = [*self.on_screen(*numbers[:2], *size), max(16, min(screen[1] // 2, round(numbers[2] * wide / width)))]
        else:
            at = [*self.on_screen(*numbers[:2], *size), *self.on_screen(*numbers[2:], *size)]
        self.pointer.draw(shape, at, label)

    def wait_for_user(self):
        done, result = threading.Event(), []
        self.step = (done, result)
        self.show_window()
        self.emit("step", True)
        was_down = False  # only a press seen here, then released, counts
        while not done.wait(0.05) and not self.stop_flag.is_set():
            down = self.desk.key_down("mouse")
            try:  # on a Mac the remembered app can be empty when Deepdive itself was in front
                front = self.desk.front() or self.target
            except Exception:
                front = self.target
            # A click outside our window counts as doing the step.
            if was_down and not down and front and not self.desk.inside_own(*self.desk.pointer()):
                result.append(True)
                break
            was_down = down
        self.step = None
        self.emit("step", False)
        self.pointer.hide()
        return bool(result) and not self.stop_flag.is_set()


class Guarded:
    """The desktop as the agent sees it: ring hidden, and it stops if the user takes the mouse."""

    def __init__(self, c):
        self.c, self.desk, self.aimed = c, c.desk, False
        self.mac = desktop.MAC
        self.note = " (only the part of the screen the user picked)" if c.part else ""

    @property
    def background(self):
        return self.desk.background

    def front_app(self):
        """The app the work is happening in, for notes the user keeps for one app."""
        return self._where()[1]

    def place(self):
        """The same with the title of its window, which names the site in a browser."""
        return " ".join(self._where())

    def _where(self):
        try:
            title, app = self.desk.front_window()
            if (self.desk.background or app.lower() in ("deepdive", "python", "pythonw")) and self.desk.target:
                title, app = self.desk.describe(self.desk.target)
            return title, app
        except Exception:
            return "", ""

    def settle(self, stop):
        self.c.pointer.hide()  # a ring on the screen is ours, not the page's
        settle = getattr(self.desk, "settle", None)
        if not settle or (self.desk.background and not self.desk.target):
            stop.wait(0.8)  # nothing to watch yet: the user may be working in any of the windows
        else:
            settle(stop)

    def _settings(self):
        self.desk.blocked = privacy.terms(self.c.settings["blocked"])  # may change while it works
        self.desk.browser = self.c.settings["browser"]

    def capture(self):
        c = self.c
        if c.part and not c.talk:
            return c.part["shot"]
        changed = c.pointer.hide()
        self._settings()
        if not self.aimed:
            self.aimed = changed = True
            c.aim()
            if not self.desk.background:
                self.desk.focus(self.desk.target)
        if changed:  # the ring goes and the app comes to the front a moment later
            time.sleep(0.15)
        shot = c.look()
        if self.desk.hidden:
            c.mood("shy")
            c.emit("info", "Covered my eyes for: " + ", ".join(self.desk.hidden))
        return shot

    def elements(self, width, height):
        c = self.c
        return c.part["elements"] if c.part and not c.talk else c.elements(width, height)

    def texts(self):
        return [] if self.c.part and not self.c.talk else getattr(self.desk, "texts", list)()

    def name_at(self, *spot):
        return self.desk.name_at(*spot)

    def _act(self, action, *args):
        c = self.c
        if c.expected_pointer and not self.desk.background:
            x, y = self.desk.pointer()
            if abs(x - c.expected_pointer[0]) + abs(y - c.expected_pointer[1]) > 40:
                c.stop_flag.set()
                c.tell("info", "You moved the mouse, so I stopped.")
                return
        c.pointer.hide()
        self._settings()
        try:
            action(*args)
        finally:  # a step that missed has moved the mouse too
            c.expected_pointer = self.desk.rest()

    def run(self, cmd, width, height):
        was = self.c.expected_pointer
        self._act(self.desk.run, cmd, width, height)
        if cmd.name == "wait" and was:  # the mouse moved during a wait: that was the person, and the next step stops
            self.c.expected_pointer = was

    def press_element(self, el):
        self._act(self.desk.press_element, el)

    def fill_element(self, el, text):
        self._act(self.desk.fill_element, el, text)


class Api:
    """The only calls the page can make."""

    def __init__(self, c):
        for name in ("state", "save", "run", "stop", "answer", "next_step", "talk_start", "talk_stop",
                     "block_current", "open_apps", "tuck", "ask_dip", "fresh", "available",
                     "past", "past_remove", "past_clear", "live_start", "live_end", "live_mute",
                     "memories", "forget", "mic_test", "quit", "permissions", "permit", "reopen", "get_newer",
                     "check_newer", "pick", "unpick", "start_with", "check", "report", "get_key"):
            setattr(self, name, getattr(c, name))
        self.seen = lambda: c.first_seen()  # set after this


def round_corners(hwnd):
    """The window draws its own title bar; Windows 11 still rounds it and gives it a shadow."""
    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 33, ctypes.byref(ctypes.c_int(2)), 4)


def free_port():
    """Where our own page is served from, on this computer only. The window library picks any free number, and browsers
    refuse a few of them (5060, 6000, 10080...): then the window opened with "can't reach this page" and nothing else."""
    for _ in range(100):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", random.randint(20000, 60000)))
                return s.getsockname()[1]
            except OSError:  # taken
                pass


def work_area():
    """The main screen without the taskbar (left, top, right, bottom), and how much Windows enlarges things."""
    raw = (ctypes.c_long * 4)()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, raw, 0)  # SPI_GETWORKAREA
    return tuple(raw), ctypes.windll.user32.GetDpiForSystem() / 96


def place(area, scale, wide=420, tall=700, gap=8):
    """Our window in the middle, and never taller than the screen. The window library's own centring comes too late to
    count, so Windows chose the spot, and on a small laptop the box to type in was below the edge."""
    left, top, right, bottom = (n / scale for n in area)
    tall = min(tall, int(bottom - top) - 2 * gap)
    # Windows takes a border of 16 by 39 off
    return {"width": wide + 16, "height": tall + 39, "x": int(left + (right - left - wide) / 2),
            "y": int(top + (bottom - top - tall) / 2)}


def app_window(mine=True):
    """Our main window (or the one of a copy already running). A title alone proves nothing: a folder can be
    called Deepdive too, and the window library makes short-lived windows of its own."""
    user, best, size, hwnd = ctypes.windll.user32, None, -1, None
    user.FindWindowExW.restype = ctypes.c_void_p
    user.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    while hwnd := user.FindWindowExW(None, hwnd, None, "Deepdive"):
        pid, rect = ctypes.c_ulong(), (ctypes.c_long * 4)()
        kind = ctypes.create_unicode_buffer(64)
        user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        user.GetClassNameW(ctypes.c_void_p(hwnd), kind, 64)
        user.GetWindowRect(ctypes.c_void_p(hwnd), rect)
        area = (rect[2] - rect[0]) * (rect[3] - rect[1])
        if (pid.value == os.getpid()) == mine and kind.value.startswith("WindowsForms") and area > size:
            best, size = hwnd, area
    return best


def come_forward():
    """macOS 14 and later ignore activateIgnoringOtherApps (which the webview uses); activate() is honoured
    when the app in front, here the icon, has given way to us."""
    from AppKit import NSApplication
    from PyObjCTools import AppHelper

    def forward():
        app = NSApplication.sharedApplication()
        if app.isHidden():
            app.unhide_(None)
        if hasattr(app, "activate"):
            app.activate()
        else:
            app.activateIgnoringOtherApps_(True)

    AppHelper.callAfter(forward)


came_from = None  # on a Mac: the app that was in front before Deepdive


def remember_the_app():
    """Keep came_from up to date. Only apps with a Dock icon count, so never our own icon, the Dock or a question
    from macOS."""
    from AppKit import NSWorkspace, NSWorkspaceDidActivateApplicationNotification

    def seen(app):
        global came_from
        if app and app.activationPolicy() == 0 and app.processIdentifier() != os.getpid():
            came_from = app

    space = NSWorkspace.sharedWorkspace()
    seen(space.frontmostApplication())
    remember_the_app.watching = space.notificationCenter().addObserverForName_object_queue_usingBlock_(
        NSWorkspaceDidActivateApplicationNotification, None, None,
        lambda note: seen(note.userInfo()["NSWorkspaceApplicationKey"]))


def step_back():
    """With only its window hidden, Deepdive stays the app in front on a Mac, and what the person types next is lost.
    So hand the keyboard to the app they came from. Hiding the app does that too, but macOS then chooses, and sometimes
    takes Finder."""
    from AppKit import NSApplication, NSRunningApplication
    from PyObjCTools import AppHelper
    app = NSApplication.sharedApplication()

    def back():
        if not app.isActive():
            return
        other = came_from
        if not other or other.isTerminated() or other.isHidden():
            return app.hide_(None)
        if hasattr(app, "yieldActivationToApplication_"):  # macOS 14 and later: the app in front has to agree
            app.yieldActivationToApplication_(other)
            other.activateFromApplication_options_(NSRunningApplication.currentApplication(), 0)
        else:
            other.activateWithOptions_(0)
        AppHelper.callLater(0.4, still)

    def still():
        if app.isActive() and not any(w.isVisible() for w in app.windows()):
            app.hide_(None)

    AppHelper.callAfter(back)


def quick_names():
    """Python's web server, which hands our page to the window, looks up this computer's name on the network first.
    That can take half a minute, with an empty window, and makes macOS ask about devices nearby."""
    import socket
    socket.getfqdn = lambda name="": name or "localhost"


def first_click():
    """The window floats over other apps, so a click on one of its buttons should press it, not only bring it forward."""
    import objc
    from webview.platforms.cocoa import BrowserView

    def acceptsFirstMouse_(self, event):
        return True

    objc.classAddMethods(BrowserView.WebKitHost, [acceptsFirstMouse_])


def answer_the_dock(leave, show):
    """Quit in the Dock, and logging out, ask an app to end. The window library passes that on as "close the window",
    and closing the window only hides ours: Deepdive could not be quit from there, and held up logging out.
    Opening an app that runs already only tells it so, and the library ignores that: with its window hidden, opening
    Deepdive from the Dock or Launchpad showed nothing."""
    from webview.platforms.cocoa import BrowserView

    class DeepdiveDelegate(BrowserView.AppDelegate):  # the library makes one of these when its window opens
        def applicationShouldTerminate_(self, app):
            leave()
            return 1

        def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
            threading.Thread(target=show, daemon=True).start()  # showing it waits for this thread
            return False

    BrowserView.AppDelegate = DeepdiveDelegate


def only_copy():
    """False when Deepdive is already running; that one is brought forward instead."""
    if desktop.MAC:
        return mac_only_copy()
    kernel, user = ctypes.windll.kernel32, ctypes.windll.user32
    only_copy.mutex = kernel.CreateMutexW(None, False, "Local\\DeepdiveRunning")
    if kernel.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return True
    if startup.QUIET in sys.argv:
        return False
    if hwnd := app_window(mine=False):
        user.ShowWindow(ctypes.c_void_p(hwnd), 5)
        user.SetForegroundWindow(ctypes.c_void_p(hwnd))
    return False


SHOW = HOME / "show"  # made by a second copy; the running one comes forward and removes it
PATIENCE = 6  # seconds a second copy waits for that


def mac_only_copy():
    """macOS stops a second copy only when both are opened from Finder or the Dock, from the same place. A lock
    held for as long as we run covers the rest: a copy opened from the disk image, or started directly.
    A copy that holds the lock but no longer answers (one that hung while quitting) is ended and replaced."""
    import fcntl
    import signal
    try:
        HOME.mkdir(exist_ok=True)
        lock = mac_only_copy.held = open(HOME / "running.lock", "a+")
    except OSError:
        return True  # a home folder we cannot write to: run rather than refuse

    def ours():
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        except OSError:
            return True  # a disk without locks: run rather than refuse
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        SHOW.unlink(missing_ok=True)
        return True

    if ours():
        return True
    SHOW.touch()
    until = time.monotonic() + PATIENCE
    while time.monotonic() < until:
        time.sleep(0.1)
        if ours():
            return True  # it was just closing
        if not SHOW.exists():
            return False  # it is there, and came forward
    lock.seek(0)
    stuck = holders(lock.read())
    if not stuck:
        return False  # it has only just been opened, and is still starting
    for pid in stuck:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    time.sleep(0.5)
    ours()
    return True


def holders(written, listed=None):
    """The Deepdive that wrote its number in the lock, if it has been running for a minute: a younger one may still
    be starting. Versions before 0.6.4 wrote no number: then every other installed Deepdive that old."""
    import subprocess
    if listed is None:
        try:
            listed = subprocess.run(["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return []
    found = {}
    for line in listed.splitlines():
        pid, age, command = (line.split(None, 2) + ["", "", ""])[:3]
        old = age.count(":") > 1 or not age.startswith("00:")  # mm:ss, hh:mm:ss or dd-hh:mm:ss
        if pid.isdigit() and int(pid) != os.getpid() and old and "deepdive" in command.lower():
            found[int(pid)] = command.strip()
    if written.strip().isdigit():
        return [pid for pid in found if pid == int(written)]  # not whoever has that number by now
    return [pid for pid, command in found.items() if command.endswith("Deepdive.app/Contents/MacOS/Deepdive")]


def watch(c, window):
    """Hotkeys, our window's position and the app the user was last in."""
    own_hwnd, stray = None, 0
    esc_was, last_esc, combo_was = False, 0.0, False
    keys_were = {"a": False, "e": False}
    if desktop.MAC:
        def front_loop():
            for turn in itertools.count():
                try:
                    if SHOW.exists():
                        c.show_window()
                        SHOW.unlink(missing_ok=True)  # tells the second copy that we are here
                    if turn % 4 == 0 and not c.busy():
                        front = c.desk.front()
                        if front and front != os.getpid():
                            c.target = front
                except Exception as e:  # must go on: a copy that stops answering is taken for a stuck one
                    print(f"front: {e!r}", file=sys.stderr)
                time.sleep(0.25)
        threading.Thread(target=front_loop, daemon=True).start()
    while True:
        time.sleep(0.03)
        try:
            if desktop.MAC:
                # hidden, it covers nothing: without this its old place stayed black in every picture
                c.desk.own_rect = None if c.tucked else (
                    window.x, window.y, window.x + window.width, window.y + window.height)
            else:
                user = ctypes.windll.user32
                found = app_window()
                if found and found != own_hwnd:
                    round_corners(found)
                own_hwnd = found
                if own_hwnd:
                    rect = (ctypes.c_long * 4)()
                    user.GetWindowRect(ctypes.c_void_p(own_hwnd), rect)
                    shown = user.IsWindowVisible(ctypes.c_void_p(own_hwnd))
                    c.desk.own_rect = tuple(rect) if shown else None
                    stray = stray + 1 if shown and c.tucked else 0
                    # opened a second time from the Start menu, which shows the window by itself. Only after a second and
                    # a half: hiding it can be slow
                    if stray > 50:
                        c.show_window()
                    front = c.desk.front()
                    if front and front != own_hwnd and not c._bare(front):
                        c.target = front
            esc = c.desk.key_down("esc")
            if esc and not esc_was:
                c.picked(None)
                if time.monotonic() - last_esc < 1:
                    c.stop()
                last_esc = time.monotonic()
            esc_was = esc
            keys = {name: all(c.desk.key_down(k) for k in ("ctrl", "alt", name)) for name in ("a", "e")}
            if keys["a"] and not keys_were["a"] and c.approval:
                c.answer("rest" if c.routine else True)  # Ctrl+Alt+A does what the main button does, from any app
            if keys["e"] and not keys_were["e"] and (c.talk or c.chat):
                c.live_end()  # Ctrl+Alt+E ends the call
            keys_were = keys
            combo = all(c.desk.key_down(k) for k in ("ctrl", "shift", "space"))
            if combo != combo_was:
                c.talk_start() if combo else c.talk_stop()
            combo_was = combo
        except Exception as e:  # keep watching: Esc must keep working
            c.emit("error", f"Watcher: {e}")
            time.sleep(1)


def gone(c, pointer):
    """End now. On a Mac the window library answers the Quit button's call after the window has closed, and waits for
    that answer for ever, so Deepdive went on running without a window, and opening it again showed nothing.
    Everything worth keeping is written down when it changes, so there is nothing to wait for."""
    late = threading.Timer(2, os._exit, (0,))  # even if one of these hangs
    late.daemon = True
    late.start()
    try:
        c.stop_flag.set()
        pointer.close()
        c.speaker.stop()
        if c.busy() and c.worker is not threading.current_thread():
            c.worker.join(0.5)  # a key or button it holds down is let go
        if sys.stderr:
            sys.stderr.flush()
    finally:
        os._exit(0)


def main():
    import webview

    if not only_copy():
        return
    desk = desktop.get()  # first, so Windows scaling is set before any window exists
    window = None

    def emit(kind, value):
        if window:
            try:
                window.evaluate_js(f"window.deepdive.event({json.dumps(kind)}, {json.dumps(value)})")
            except Exception:  # the window is closing
                pass

    pointer = Pointer()
    controller = Controller(desk, emit, pointer)
    # Api copies these when it is made, so they look the real ones up late
    controller.quit = lambda: leave()
    # started with the computer: only the icon, unless the introduction is still to do
    quiet = controller.tucked = startup.QUIET in sys.argv and controller.settings["onboarded"]
    window = webview.create_window("Deepdive", str(UI_FILE), js_api=Api(controller),
                                   **({"width": 420, "height": 700} if desktop.MAC else place(*work_area())),
                                   frameless=True, easy_drag=False, on_top=True, hidden=quiet,
                                   background_color=cover.SKY[cover.night()])
    folder = None if desktop.MAC else cover.kept(HOME)
    controller.first_seen = (cover.MacCover if desktop.MAC else cover.Cover)(window, folder).seen
    quitting = threading.Event()

    def on_event(event, at=None):
        if event == "picked":  # not here: this thread also brings the news that the icon is gone from the screen
            threading.Thread(target=controller.picked, args=(at,), daemon=True).start()
        elif event == "pick":
            controller.pick()
        elif event == "tap":
            controller.tap()
        elif event == "open":
            controller.show_window()
        elif event == "hide":
            controller.tuck()
        elif event == "talk":
            controller.icon_talk()
        elif event == "stop":
            controller.stop()
        elif event == "quit":
            controller.quit()

    def leave():
        quitting.set()
        pet.close()  # the icon goes at once
        if desktop.MAC:
            gone(controller, pointer)
        late = threading.Timer(5, os._exit, (0,))  # whatever still holds on by then
        late.daemon = True
        late.start()
        window.destroy()

    def on_rects(rects):
        desk.pet_rects = rects

    stepped = []  # where it stepped aside to, and where it was

    def make_way(*points, spill=False):
        """Our window floats above everything, so it steps aside from what is pointed at or pressed. Without points it
        comes back from over the edge."""
        if desktop.MAC:
            rect = (window.x, window.y, window.x + window.width, window.y + window.height)
        else:
            hwnd, raw = app_window(), (ctypes.c_long * 4)()
            ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(hwnd), raw)
            rect = tuple(raw)
        place = desktop.aside(rect, points, desk.screen_size(), spill=spill) if points else (24, rect[1]) if rect[0] < 0 else None
        if place:
            stepped[:] = [place, rect] if points else []
            if desktop.MAC:
                window.move(*place)
            else:
                ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), None, *place, 0, 0, 0x15)  # keep size, order, focus
            if desk.own_rect:
                desk.own_rect = (*place, place[0] + rect[2] - rect[0], place[1] + rect[3] - rect[1])
        pet.send(clear=[list(p) for p in points])
        for _ in range(20):
            if not any(desk.inside_own(*p) for p in points):
                break
            time.sleep(0.03)

    def to_side():
        """Out of the middle while it works, so that the person sees what it does."""
        if desktop.MAC:
            rect, area = (window.x, window.y, window.x + window.width, window.y + window.height), (0, 30, *desk.screen_size())
        else:
            hwnd, raw = app_window(), (ctypes.c_long * 4)()
            ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(hwnd), raw)
            rect, area = tuple(raw), work_area()[0]
        place = desktop.at_side(rect, area)
        if stepped and tuple(rect[:2]) == tuple(stepped[0]):  # back from where the last task sent it
            place = desktop.at_side(stepped[1], area) or stepped[1][:2]
        stepped.clear()
        if not place or controller.tucked:
            return
        if desktop.MAC:
            window.move(*place)
        else:
            moves = ctypes.c_int(1)
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(moves), 0)  # SPI_GETCLIENTAREAANIMATION
            for i in range(1, 15) if moves.value else (14,):  # a glide of a quarter of a second, fast at first
                part = 1 - (1 - i / 14) ** 3
                x, y = (round(a + (b - a) * part) for a, b in zip(rect, place))
                ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), None, x, y, 0, 0, 0x15)  # keep size, order, focus
                time.sleep(0.016)
        if desk.own_rect:
            desk.own_rect = (*place, place[0] + rect[2] - rect[0], place[1] + rect[3] - rect[1])

    desk.make_way = make_way
    controller.to_side = to_side
    pet = controller.pet = pointer.pet = Pet(on_event, on_rects)
    pet.send(buddy=controller.settings["buddy"])
    controller.wake_sync()
    controller.in_front = lambda: desk.front() == (os.getpid() if desktop.MAC else app_window())
    controller.open_key = hotkey.Shortcut(controller.key_pressed, desk.keys if desktop.MAC else None)
    controller.key_sync()
    threading.Thread(target=controller.prepare, daemon=True).start()
    threading.Thread(target=controller.news_watch, daemon=True).start()
    if desktop.MAC:
        threading.Thread(target=controller.first_look, daemon=True).start()

    def window_shown(shown):
        if shown:
            window.show()
            window.restore()
            if desktop.MAC:
                come_forward()
            elif hwnd := app_window():  # in front, ready to type into
                ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            emit("focus", True)
        else:
            window.hide()
            if desktop.MAC:
                step_back()

    controller.window_shown = window_shown
    if quiet:  # without its icon there would be nothing to see of it at all
        late = threading.Timer(15, lambda: pet.alive() or controller.show_window())
        late.daemon = True
        late.start()

    def on_closing():
        if quitting.is_set() or not pet.alive():
            return True
        controller.tuck()  # Dip stays on the desktop; click to come back
        return False

    window.events.closing += on_closing
    quick_names()
    if desktop.MAC:
        first_click()
        try:
            answer_the_dock(leave, controller.show_window)
            remember_the_app()
        except Exception as e:  # another version of the window library: the Quit button and the icon still work
            print(f"The Dock can't quit or open the window: {e!r}", file=sys.stderr)
    try:
        # webview would wait for this thread forever, and Deepdive would go on listening for its shortcut after Quit
        webview.start(lambda: threading.Thread(target=watch, args=(controller, window), daemon=True).start(),
                      http_port=free_port(), private_mode=not folder, storage_path=folder and str(folder))
        if desktop.MAC:  # its own menu's Quit ends up here
            pet.close()
            gone(controller, pointer)
    finally:
        controller.stop()
        pointer.close()
        pet.close()
