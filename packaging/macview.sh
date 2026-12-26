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
# some build Macs let nothing photograph the screen or click: then the windows macOS lists are all there is to see
python -c "import Quartz as q; print('photos', bool(q.CGPreflightScreenCaptureAccess()), 'clicks', bool(q.CGPreflightPostEventAccess()))" > "$out/allowed.txt"
began=$(date +%s)
open /Applications/Deepdive.app
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
  python packaging/tap.py find > "$out/window.txt" 2>&1 && break
  sleep 0.5
done
if grep -q "window at" "$out/window.txt"; then echo "window on screen after $(($(date +%s) - began)) s"; else echo "no window"; fi > "$out/start-and-quit.txt"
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
tap() { python packaging/tap.py "$@"; }  # places are measured from the edges of the window or the screen
shot() { sleep 1.5; screencapture -x "$out/$1.png"; }
tap middle -59 -46; shot c0-question-closed  # a question macOS may ask about the test's own Python
if grep -q "photos False" "$out/allowed.txt"; then echo "Dip and the water: not checked, this Mac allows no photos"
else python packaging/tap.py drawn "$out/c0-question-closed.png" 2>&1; fi >> "$out/start-and-quit.txt"
for n in 1 2 3 4 5 6 7; do tap window -75 -34; shot c$n-continue; done
tap window -99 31; shot d1-settings
tap screen -92 -140; shot e1-dip-tapped
tap screen -92 -140; shot e2-dip-tapped-again
(echo '{"shape": "ring", "at": [150, 300], "label": "Press this"}'; sleep 4) | python -m deepdive.overlay 2> "$out/overlay-source.txt" &
sleep 3; screencapture -x "$out/b4-ring.png"
ps -axo pid,ppid,etime,command | grep -i deepdive > "$out/ps.txt"
pid=$(pgrep -f 'MacOS/Deepdive$' | head -1)
[ -n "$pid" ] && sample "$pid" 2 -file "$out/sample.txt"
cp "$HOME/.deepdive/"*.log "$out/" 2>/dev/null
cp "$HOME/Library/Logs/DiagnosticReports/"*eepdive* "$out/" 2>/dev/null
# the window's own x: it must really end, and open again at once
if grep -q "clicks False" "$out/allowed.txt"; then
  echo "x not tried: this Mac does not let the build click" >> "$out/start-and-quit.txt"
else
  began=$(date +%s)
  tap window -27 31
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do pgrep -f 'MacOS/Deepdive$' > /dev/null || break; sleep 1; done
  if pgrep -f 'MacOS/Deepdive$' > /dev/null; then echo "still running after 15 s"; else echo "closed after $(($(date +%s) - began)) s"; fi >> "$out/start-and-quit.txt"
fi
screencapture -x "$out/f1-closed.png"
open /Applications/Deepdive.app; sleep 5; screencapture -x "$out/f2-open-again-5s.png"
log show --last 2m --style compact --predicate 'process == "Deepdive" OR eventMessage CONTAINS "app.deepdive"' 2>/dev/null | tail -400 > "$out/system.txt"
pkill -f MacOS/Deepdive
true
