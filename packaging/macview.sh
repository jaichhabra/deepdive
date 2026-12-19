#!/bin/sh
# Open a Deepdive.dmg the way a person does and photograph the screen, so someone can see whether a window appears.
#   sh packaging/macview.sh Deepdive.dmg out-folder
set -x
dmg=$1 out=$2
mkdir -p "$out"
rm -rf "$HOME/.deepdive" /Applications/Deepdive.app
hdiutil attach "$dmg" -mountpoint /tmp/ddview -nobrowse
ls -la /tmp/ddview > "$out/dmg.txt"
cp -R /tmp/ddview/Deepdive.app /Applications/
hdiutil detach /tmp/ddview
screencapture -x "$out/0-before.png"
open /Applications/Deepdive.app
for t in 4 8 12 20; do
  sleep $t
  screencapture -x "$out/after-$t.png"
done
python - > "$out/windows.txt" 2>&1 <<'P'
import Quartz
for w in Quartz.CGWindowListCopyWindowInfo(0, 0):
    if "eepdive" in str(w.get("kCGWindowOwnerName")):
        print({k: str(v).replace("\n", " ") for k, v in w.items()})
P
ps -axo pid,ppid,etime,command | grep -i deepdive > "$out/ps.txt"
pid=$(pgrep -f 'MacOS/Deepdive$' | head -1)
[ -n "$pid" ] && sample "$pid" 2 -file "$out/sample.txt"
cp "$HOME/.deepdive/"*.log "$out/" 2>/dev/null
cp "$HOME/Library/Logs/DiagnosticReports/"*eepdive* "$out/" 2>/dev/null
log show --last 2m --style compact --predicate 'process == "Deepdive" OR eventMessage CONTAINS "app.deepdive"' 2>/dev/null | tail -400 > "$out/system.txt"
pkill -f MacOS/Deepdive
true
