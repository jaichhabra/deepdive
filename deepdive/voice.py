"""Push-to-talk recording and speech to text."""
import array
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid
import wave

from . import models

RATE = 16000


def loudness(pcm):
    """0 (silence) to 1 (loud) for a piece of 16-bit audio, on a scale that suits a meter."""
    samples = array.array("h", pcm)
    if not samples:
        return 0.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768
    return max(0.0, min(1.0, (20 * math.log10(rms + 1e-6) + 52) / 40))  # -52 dB .. -12 dB


class Endpoint:
    """Decides when someone has finished talking."""

    def __init__(self, speech=0.28, pause=1.4, patience=8, longest=45):
        self.speech, self.pause, self.patience, self.longest = speech, pause, patience, longest
        self.start = self.last = None
        self.heard = 0

    def feed(self, level, now):
        """None to keep listening, "done" after speech and a pause, "silent" if nothing came."""
        if self.start is None:
            self.start = self.last = now
        if level > self.speech:
            self.heard += 1
            self.last = now
        if self.heard < 3:  # a click or a cough is not a question
            return "silent" if now - self.start > self.patience else None
        if now - self.last > self.pause or now - self.start > self.longest:
            return "done"
        return None


class Phrases:
    """Cuts talking into instructions at short pauses, so each one can be carried out while the next is said."""

    def __init__(self, speech=0.28, pause=0.6, patience=8, longest=12):
        self.speech, self.pause, self.patience, self.longest = speech, pause, patience, longest
        self.start = self.last = self.began = None
        self.heard, self.any = 0, False

    def feed(self, level, now):
        """None to keep listening, "phrase" when one instruction ended, "quiet" after a long silence."""
        if self.start is None:
            self.start = self.last = now
        if level > self.speech:
            if not self.heard:
                self.began = now
            self.heard += 1
            self.last = now
        if self.heard >= 3 and (now - self.last > self.pause or now - self.began > self.longest):
            self.heard, self.any, self.start = 0, True, now
            return "phrase"
        if self.heard < 3 and now - max(self.start, self.last) > self.patience:
            return "quiet"
        return None


REFUSED = ("macOS isn't letting Deepdive hear you. Switch Deepdive on in System Settings > Privacy & Security > "
           "Microphone, then reopen it.")


answers = []  # what the user pressed when macOS asked


def _apple():
    """macOS's own class that knows about the microphone's permission."""
    import objc
    # Before the class is looked at, also when the web view has loaded it already.
    objc.registerMetaDataForSelector(b"AVCaptureDevice", b"requestAccessForMediaType:completionHandler:", {
        "arguments": {3: {"callable": {"retval": {"type": b"v"},
                                       "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}}}}}})
    objc.loadBundle("AVFoundation", {}, "/System/Library/Frameworks/AVFoundation.framework")
    return objc.lookUpClass("AVCaptureDevice")


def _allowed():
    """What macOS says about the microphone: 0 not asked yet, 1 and 2 no, 3 yes."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return 3
    try:
        status = _apple().authorizationStatusForMediaType_("soun")
    except Exception:
        return 3  # then the microphone itself has to tell
    if status == 0 and answers:  # it can go on saying "not asked yet" until Deepdive is opened again
        return 3 if answers[-1] else 2
    return status


def unasked():
    return _allowed() == 0


def permit(uncover=lambda: None, wait=120):
    """On a Mac: let macOS ask, keep its question in sight, and wait for the answer. Without this, listening began while
    the question was still open and ended with "Nothing was heard", which it also said after Don't Allow."""
    if unasked():
        try:
            _apple().requestAccessForMediaType_completionHandler_("soun", lambda yes: answers.append(bool(yes)))
        except Exception:
            answers.append(True)  # then opening the microphone makes macOS ask
        end = time.monotonic() + wait
        while unasked():
            if time.monotonic() > end:
                raise RuntimeError("macOS still asks whether Deepdive may use the microphone. Answer that, then try again.")
            time.sleep(0.3)
            uncover()
    if _allowed() != 3:
        raise RuntimeError(REFUSED)


class Recorder:
    def __init__(self):
        self.frames, self.stream, self.level, self.give = [], None, 0.0, None
        self.lock = threading.Lock()  # a stream that is forgotten keeps recording, then crashes the app

    def _take(self, data, *_):
        data = bytes(data)
        self.level = loudness(data)
        self.give(data, self.level) if self.give else self.frames.append(data)

    def start(self, rate=RATE, give=None):
        """give(pcm, level) gets each piece as it comes; then nothing is kept."""
        import sounddevice
        with self.lock:
            self._close()
            self.frames, self.level, self.give = [], 0.0, give
            self.stream = sounddevice.RawInputStream(
                samplerate=rate, channels=1, dtype="int16", blocksize=rate // 20, callback=self._take)
            try:
                self.stream.start()
            except Exception:
                self._close()
                raise

    def _close(self):
        if self.stream:
            try:
                self.stream.stop()
            finally:
                self.stream.close()
                self.stream = None

    def cut(self):
        """What was heard since the last cut, as WAV, and keep recording. None if too short."""
        frames = self.frames
        n = len(frames)  # the microphone keeps adding while this runs; it takes only what is there
        pcm = b"".join(frames[:n])
        del frames[:n]
        return wav(pcm)

    def stop(self):
        """Returns WAV bytes, or None for a clip too short to be speech."""
        with self.lock:
            if not self.stream:
                return None
            self._close()
            pcm = b"".join(self.frames)
        return wav(pcm)


def wav(pcm):
    if len(pcm) < RATE // 2:  # under a quarter of a second
        return None
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return out.getvalue()


def openai_transcribe(audio, key):
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\nwhisper-1\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
            f"Content-Type: audio/wav\r\n\r\n").encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/transcriptions", body,
        {"Authorization": f"Bearer {key}",
         "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with models.send(req, 60) as res:
        return json.load(res)["text"].strip()


_whisper, _loading = None, threading.RLock()  # one thread at a time imports and loads it
_used = 0.0  # when it last had something to do
WHISPER = "base"
REST = 600  # seconds without a word until its memory is given back; loading it again takes one, while you talk
# Before numpy and the speech engine are loaded. Each reserves memory for every core it could use: 1.5 GB together on an
# 8-core Intel laptop, and 0.2 like this, at the same speed.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("CT2_USE_MKL", "0")


def _model_class():
    """Whisper's model, without its audio-file decoder (av): we hand it samples, and Windows' Smart App
    Control may block that decoder's unsigned library."""
    try:
        import av  # noqa: F401
    except ImportError:
        import types
        sys.modules["av"] = types.ModuleType("av")
    from faster_whisper import WhisperModel
    try:  # its download progress bars otherwise take a lock shared between processes, which starts a helper process
        import tqdm
        tqdm.tqdm.set_lock(threading.RLock())
    except ImportError:
        pass
    return WhisperModel


def _samples(audio):
    """WAV bytes to the float samples Whisper takes."""
    import numpy
    with wave.open(io.BytesIO(audio)) as w:
        pcm = w.readframes(w.getnframes())
    return numpy.frombuffer(pcm, dtype=numpy.int16).astype(numpy.float32) / 32768


def first_time():
    """True when Whisper is installed but its model has never been downloaded."""
    with _loading:
        try:
            _model_class()
            from huggingface_hub import try_to_load_from_cache
        except ImportError:
            return False
        return _whisper is None and not isinstance(
            try_to_load_from_cache(f"Systran/faster-whisper-{WHISPER}", "model.bin"), str)


def _load():
    """Whisper, ready to use. Call with _loading held."""
    global _whisper, _used
    _used = time.monotonic()
    if _whisper is None:
        _whisper = _model_class()(WHISPER, device="cpu", compute_type="int8")
        threading.Thread(target=_rest, daemon=True).start()
    return _whisper


def _rest():
    """Give the memory back when nobody has talked for a while."""
    global _whisper
    while True:
        time.sleep(REST / 10)
        with _loading:
            if time.monotonic() - _used > REST:
                _whisper = None
                return


def warm():
    """Load Whisper ahead of time (while someone is still talking). Quietly does nothing if it can't."""
    with _loading:
        try:
            _model_class()
        except ImportError:
            return None
        return None if first_time() else _load()


heard_language = None  # what Whisper last recognised; passing it back skips a slow guess
SURE = 0.85  # below this, a guessed language that nobody uses here is most likely wrong
_spoken = set()  # languages heard clearly since the start


def own_languages():
    """The languages this computer is used in: English, the system's own and those of its keyboards."""
    found = {"en"}
    try:
        if sys.platform == "win32":
            import ctypes
            import locale
            u, keyboards = ctypes.windll.user32, (ctypes.c_void_p * 20)()
            ids = [ctypes.windll.kernel32.GetUserDefaultUILanguage()]
            ids += [(k or 0) & 0xFFFF for k in keyboards[:u.GetKeyboardLayoutList(20, keyboards)]]
            names = [locale.windows_locale.get(i, "") for i in ids]
        elif sys.platform == "darwin":
            from Foundation import NSLocale
            names = [str(n) for n in NSLocale.preferredLanguages()]
        else:
            names = []
        found |= {n.replace("-", "_").split("_")[0].lower() for n in names if n}
    except Exception:  # only a hint
        pass
    return found


def likely(info):
    """The language to read this in when the guess is doubtful, else None. A few words with an accent are easily taken
    for another language: "Open Google Chrome" came out in Korean letters, and no command matches that."""
    if info.language_probability >= SURE:
        _spoken.add(info.language)
        return None
    known, odds = own_languages() | _spoken, dict(info.all_language_probs or ())
    if info.language in known or not odds:
        return None
    return max(sorted(known), key=lambda code: odds.get(code, 0))


def local_transcribe(audio, language=None):
    global heard_language
    with _loading:
        whisper = _load()
    sound = _samples(audio)
    read = lambda code: whisper.transcribe(sound, beam_size=1, vad_filter=True, without_timestamps=True,
                                           condition_on_previous_text=False, language=code)
    segments, info = read(language)  # the words are read out only when they are asked for, below
    if not language and (better := likely(info)):
        segments, info = read(better)
    text = " ".join(s.text.strip() for s in segments).strip()
    heard_language = info.language
    return text


WINDOWS_SPEECH = """
Add-Type -AssemblyName System.Speech
$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$r.SetInputToWaveFile($env:DEEPDIVE_WAV)
while ($true) { $x = $r.Recognize(); if ($x -eq $null) { break }; $x.Text }
$r.Dispose()
"""


def windows_transcribe(audio):
    """Built into Windows. Offline, but much less accurate than Whisper."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "clip.wav")
        with open(path, "wb") as f:
            f.write(audio)
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SPEECH],
            env={**os.environ, "DEEPDIVE_WAV": path}, capture_output=True, text=True, timeout=20,  # it can hang on clear speech
            creationflags=subprocess.CREATE_NO_WINDOW)
        if out.returncode:
            raise RuntimeError("Windows speech recognition failed: " + out.stderr.strip()[:200])
        return " ".join(out.stdout.split())


def transcribe(audio, openai_key=None, language=None):
    """Returns (text, engine name). language: one Whisper heard before in this talk, to skip guessing again."""
    key = openai_key or os.environ.get("OPENAI_API_KEY")
    if key:
        return openai_transcribe(audio, key), "OpenAI"
    try:
        return local_transcribe(audio, language), "Whisper on this computer"
    except ImportError:
        pass
    if sys.platform == "win32":
        return windows_transcribe(audio), "Windows speech"
    raise RuntimeError("No speech engine. Run: pip install faster-whisper")


class Speaker:
    """Reads replies aloud with the voice built into the system, one after another. Offline, no key."""

    def __init__(self):
        self.proc, self.lines, self.lock, self.speaking = None, [], threading.Lock(), False

    def say(self, text):
        with self.lock:
            self.lines.append(text)
            if self.speaking:
                return
            self.speaking = True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            with self.lock:
                if not self.lines:
                    self.speaking = False
                    return
                self.proc = self._start(self.lines.pop(0))
            if self.proc:
                self.proc.wait()

    def _start(self, text):
        if sys.platform == "darwin":
            return subprocess.Popen(["say", "--", text])
        if sys.platform == "win32":
            script = ("Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis."
                      "SpeechSynthesizer).Speak($env:DEEPDIVE_SAY)")
            return subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                env={**os.environ, "DEEPDIVE_SAY": text[:1500]},
                creationflags=subprocess.CREATE_NO_WINDOW)
        return None

    def stop(self):
        with self.lock:
            self.lines.clear()
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
