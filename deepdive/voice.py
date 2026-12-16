"""Push-to-talk recording and speech to text."""
import array
import io
import json
import math
import os
import subprocess
import sys
import tempfile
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
        self.frames, self.stream, self.level = [], None, 0.0

    def _take(self, data, *_):
        data = bytes(data)
        self.frames.append(data)
        self.level = loudness(data)

    def start(self):
        import sounddevice
        self.frames, self.level = [], 0.0
        self.stream = sounddevice.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=RATE // 20, callback=self._take)
        self.stream.start()

    def stop(self):
        """Returns WAV bytes, or None for a clip too short to be speech."""
        if not self.stream:
            return None
        self.stream.stop()
        self.stream.close()
        self.stream = None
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
    """Reads replies aloud with the voice built into the system. Offline, no key."""

    def __init__(self):
        self.proc = None

    def say(self, text):
        self.stop()
        if sys.platform == "darwin":
            self.proc = subprocess.Popen(["say", "--", text])
        elif sys.platform == "win32":
            script = ("Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis."
                      "SpeechSynthesizer).Speak($env:DEEPDIVE_SAY)")
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                env={**os.environ, "DEEPDIVE_SAY": text[:1500]},
                creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None
