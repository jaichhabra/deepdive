"""Build the downloads.

Windows:  python packaging/build.py   ->  website/download/Deepdive-Setup.exe
Mac:      python packaging/build.py   ->  website/download/Deepdive.dmg
Needs: pip install -r requirements.txt pyinstaller

Signing is not done here. Sign Deepdive.exe and Deepdive-Setup.exe (signtool), or the .app and .dmg
(codesign, notarytool), before giving them to the public.
"""
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "website" / "download"
MAC = sys.platform == "darwin"
VERSION = re.search(r'__version__ = "([\d.]+)"', (ROOT / "deepdive" / "__init__.py").read_text(encoding="utf-8"))[1]
SEP = ":" if MAC else ";"


def bundle(work, name, script, *options):
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", name,
                    "--paths", str(ROOT), "--distpath", str(work / "dist"), "--workpath", str(work / "build"),
                    "--specpath", str(work), *options, str(script)], check=True, cwd=work)


def main():
    # a short path: Windows programs still trip over paths longer than 260 characters
    work = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.mkdtemp(prefix="dd"))
    work.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    icon = ROOT / "packaging" / ("icon.png" if MAC else "deepdive.ico")
    files = [f"--add-data={ROOT / 'deepdive' / d}{SEP}deepdive/{d}" for d in ("ui", "sprites")]
    parts = [f"--hidden-import=deepdive.{m}" for m in ("pet", "overlay")]
    if not MAC:
        parts.append("--hidden-import=deepdive.uninstall")
    bundle(work, "Deepdive", ROOT / "deepdive" / "__main__.py", f"--icon={icon}", *files, *parts,
           "--collect-submodules=keyring.backends", "--collect-data=faster_whisper", "--collect-binaries=ctranslate2",
           # voice.py hands Whisper raw samples, so its audio-file decoder (av) is never used; Smart App Control
           # blocks av's unsigned DLLs anyway, and leaving it out keeps the installer smaller
           "--hidden-import=faster_whisper", "--exclude-module=av",
           *(["--osx-bundle-identifier=app.deepdive.desktop"] if MAC else []))
    if MAC:
        app = work / "dist" / "Deepdive.app"
        info = app / "Contents" / "Info.plist"
        values = plistlib.loads(info.read_bytes())
        values["NSMicrophoneUsageDescription"] = "Deepdive listens while you talk to it."
        values["NSAppleEventsUsageDescription"] = "Deepdive opens apps when you ask it to."
        values["CFBundleShortVersionString"] = values["CFBundleVersion"] = VERSION  # what Finder shows
        values["LSUIElement"] = True  # no Dock icon for the two helpers; the main window asks for its own
        info.write_bytes(plistlib.dumps(values))
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
        disk = work / "disk"  # what the opened file shows: Deepdive, and the folder to drag it into
        shutil.rmtree(disk, ignore_errors=True)
        disk.mkdir()
        subprocess.run(["ditto", str(app), str(disk / "Deepdive.app")], check=True)
        (disk / "Applications").symlink_to("/Applications")
        subprocess.run(["hdiutil", "create", "-volname", "Deepdive", "-srcfolder", str(disk), "-ov", "-format",
                        "UDZO", str(OUT / "Deepdive.dmg")], check=True)
        return
    folder = work / "dist" / "Deepdive"
    with zipfile.ZipFile(work / "payload.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
        for path in folder.rglob("*"):
            if path.is_file():
                pack.write(path, path.relative_to(folder))
    bundle(work, "Deepdive-Setup", ROOT / "packaging" / "setup_window.py", "--onefile", f"--icon={icon}",
           f"--add-data={work / 'payload.zip'}{SEP}.", f"--add-data={icon}{SEP}.",
           f"--add-data={ROOT / 'deepdive' / 'sprites'}{SEP}deepdive/sprites")
    shutil.copy(work / "dist" / "Deepdive-Setup.exe", OUT)
    print("Built", OUT / "Deepdive-Setup.exe")


if __name__ == "__main__":
    main()
