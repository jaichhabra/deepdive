#!/bin/sh
# Build Deepdive on this Mac and put it in Applications.
#   sh packaging/install-mac.sh
# The app is made here, so macOS does not treat it as a download. Also leaves website/download/Deepdive.dmg.
cd "$(dirname "$0")/.." || exit 1
[ "$(uname)" = Darwin ] || { echo "This is for a Mac."; exit 1; }

python=
for p in /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$p" > /dev/null && "$p" -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' 2> /dev/null; then
    python=$p
    break
  fi
done
if [ -z "$python" ]; then
  echo "Deepdive is built with Python 3.12. Install it from https://www.python.org/downloads/macos/ and run this again."
  exit 1
fi

work="$HOME/Library/Caches/deepdive-build"
log="$work/build.log"
mkdir -p "$work" || exit 1
stop() { echo "That didn't work. The last lines of $log:"; tail -n 25 "$log"; exit 1; }

echo "1/4  Getting what Deepdive needs (a few minutes the first time)"
[ -x "$work/venv/bin/python" ] || "$python" -m venv "$work/venv" > "$log" 2>&1 || stop
"$work/venv/bin/python" -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller > "$log" 2>&1 || stop
echo "2/4  Building the app"
"$work/venv/bin/python" packaging/build.py "$work" > "$log" 2>&1 || stop

echo "3/4  Closing the old Deepdive and putting the new one in Applications"
pkill -9 -f 'Deepdive.app/Contents/MacOS/Deepdive'
sleep 1
rm -rf /Applications/Deepdive.app
ditto "$work/dist/Deepdive.app" /Applications/Deepdive.app || exit 1
# macOS ties a permission to one exact build of an app that Apple didn't sign: the old one's switch stays on, but
# does nothing for this one
tccutil reset ScreenCapture app.deepdive.desktop > /dev/null 2>&1
tccutil reset Accessibility app.deepdive.desktop > /dev/null 2>&1

echo "4/4  Opening it"
open /Applications/Deepdive.app
echo "Done. Deepdive will ask for Screen Recording and Accessibility again: allow both, then quit and reopen it."
