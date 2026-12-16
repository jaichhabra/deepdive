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
import urllib.request
import uuid
import wave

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

    def stop(self):
        """Returns WAV bytes, or None for a clip too short to be speech."""
        with self.lock:
            if not self.stream:
                return None
            self._close()
            pcm = b"".join(self.frames)
        if len(pcm) < RATE:  # under half a second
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
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)["text"].strip()


_whisper = None


def local_transcribe(audio):
    global _whisper
    from faster_whisper import WhisperModel
    _whisper = _whisper or WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = _whisper.transcribe(io.BytesIO(audio))
    return " ".join(s.text.strip() for s in segments)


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
            env={**os.environ, "DEEPDIVE_WAV": path}, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW)
        if out.returncode:
            raise RuntimeError("Windows speech recognition failed: " + out.stderr.strip()[:200])
        return " ".join(out.stdout.split())


def transcribe(audio, openai_key=None):
    """Returns (text, engine name)."""
    key = openai_key or os.environ.get("OPENAI_API_KEY")
    if key:
        return openai_transcribe(audio, key), "OpenAI"
    try:
        return local_transcribe(audio), "Whisper on this computer"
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
