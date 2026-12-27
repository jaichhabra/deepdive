"""A wake phrase of the user's own, like "Hey Deepy". Off unless they turn it on.

It listens on this computer only: sound is turned into words by Whisper here, never by a provider, and nothing
leaves the computer until the phrase is heard. Then a talk starts as if the icon had been asked to listen.
"""
import difflib
import re
import threading
import time

from . import voice


def _plain(word):
    return re.sub(r"[^\w]", "", word.lower())


def after(phrase, text):
    """What was said after the wake phrase, "" for the phrase alone, or None if it didn't start with it."""
    want = [w for w in map(_plain, phrase.split()) if w]
    said = text.split()
    plain = [_plain(w) for w in said]
    if not want or not said:
        return None
    for size in sorted({len(want), len(want) + 1, len(want) - 1}):  # Whisper may join or split a word
        if 0 < size <= len(said):
            close = difflib.SequenceMatcher(None, "".join(want), "".join(plain[:size])).ratio()
            if close >= (0.75 if size >= len(want) else 0.85):  # two words heard as one must be closer
                return " ".join(said[size:]).lstrip(" ,.!?;:-").strip()
    return None


class Wake:
    """One background listener. c is the Controller; it pauses while the microphone is used for anything else."""

    def __init__(self, c, hear=None):
        self.c, self.on, self.thread = c, threading.Event(), None
        # never a provider: this runs all day. The language heard before saves Whisper a slow guess.
        self.hear = hear or (lambda audio: voice.local_transcribe(audio, voice.heard_language))

    def start(self):
        self.on.set()
        if not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def stop(self):
        self.on.clear()

    def _free(self):
        c = self.c
        return not (c.listening or c.talk or c.chat or c.phrases or c.speaker.speaking or c.busy())

    def _run(self):
        recorder = None
        while self.on.is_set():
            if not self._free():
                if recorder:
                    recorder.stop()
                    recorder = None
                time.sleep(0.3)
                continue
            if not recorder:
                recorder = voice.Recorder()
                try:
                    voice.permit(getattr(self.c.desk, "uncover", lambda: None))
                    recorder.start()
                except Exception as e:
                    self.on.clear()
                    self.c.tell("error", f"I can't listen for the wake phrase: the microphone isn't available. {e}")
                    return
                cut = voice.Phrases(pause=0.5, patience=10 ** 9, longest=6)
            verdict = cut.feed(recorder.level, time.monotonic())
            if verdict == "phrase":
                audio = recorder.cut()
                rest = self._check(audio) if audio else None
                if rest is not None and self.on.is_set() and self._free():
                    recorder.stop()
                    recorder = None
                    self.c.woke(rest)
            elif not cut.heard:
                del recorder.frames[:-10]  # keep only the last half second, for the start of a word
            time.sleep(0.05)
        if recorder:
            recorder.stop()

    def _check(self, audio):
        try:
            text = self.hear(audio)
        except ImportError:
            self.on.clear()
            self.c.tell("error", "The wake phrase needs speech recognition on this computer, which isn't installed.")
            return None
        except Exception:
            return None
        return after(self.c.settings["wake_phrase"], text)
