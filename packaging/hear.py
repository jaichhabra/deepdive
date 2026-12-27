"""Does speech still turn into text once the speech engine is packed? The installed app has no console to ask it with.

    python packaging/hear.py C:/hear      (Windows; the folder is for the build)

Packs a small program with the app's own options, lets Windows say a sentence, and checks what was heard.
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAY = """
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile('{}', (New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')))
$s.Speak('Please open the calculator and add twelve to thirty.')
$s.Dispose()
"""


def main():
    if getattr(sys, "frozen", False):
        from deepdive import voice
        return print("heard:", voice.local_transcribe(pathlib.Path(sys.argv[1]).read_bytes()))
    from build import WITHOUT
    work = pathlib.Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-Command", SAY.format(work / "said.wav")], check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--console", "--name", "hear",
                    "--paths", str(ROOT), "--distpath", str(work / "dist"), "--workpath", str(work / "build"),
                    "--specpath", str(work), "--collect-data=faster_whisper", "--collect-binaries=ctranslate2",
                    "--hidden-import=faster_whisper", *WITHOUT, __file__], check=True, cwd=work)
    out = subprocess.run([str(work / "dist" / "hear" / "hear.exe"), str(work / "said.wav")], capture_output=True,
                         text=True, timeout=300)
    print(out.stdout, out.stderr[-3000:])
    if "calculator" not in out.stdout.lower():
        sys.exit("the packed speech engine did not hear the sentence")


if __name__ == "__main__":
    main()
