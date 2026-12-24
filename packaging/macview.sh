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
cat > /tmp/tap.py <<'P'
import sys, time, Quartz
x, y = map(int, sys.argv[1:])
for kind in (5, 1, 2):
    Quartz.CGEventPost(0, Quartz.CGEventCreateMouseEvent(None, kind, (x, y), 0))
    time.sleep(.1)
P
size=$(python -c "import Quartz as q; s=q.CGDisplayBounds(q.CGMainDisplayID()).size; print(int(s.width), int(s.height))")
set -- $size
shot() { sleep 1.5; screencapture -x "$out/$1.png"; }
python /tmp/tap.py 453 338; shot c0-question-closed  # a question macOS may ask about the test's own Python
for n in 1 2 3 4 5 6 7; do python /tmp/tap.py 647 671; shot c$n-continue; done
python /tmp/tap.py 623 62; shot d1-settings
python /tmp/tap.py $(($1 - 92)) $(($2 - 140)); shot e1-dip-tapped
python /tmp/tap.py $(($1 - 92)) $(($2 - 140)); shot e2-dip-tapped-again
(echo '{"shape": "ring", "at": [150, 300], "label": "Press this"}'; sleep 4) | python -m deepdive.overlay 2> "$out/overlay-source.txt" &
sleep 3; screencapture -x "$out/b4-ring.png"
ps -axo pid,ppid,etime,command | grep -i deepdive > "$out/ps.txt"
pid=$(pgrep -f 'MacOS/Deepdive$' | head -1)
[ -n "$pid" ] && sample "$pid" 2 -file "$out/sample.txt"
cp "$HOME/.deepdive/"*.log "$out/" 2>/dev/null
cp "$HOME/Library/Logs/DiagnosticReports/"*eepdive* "$out/" 2>/dev/null
# the window's own x: it must really end, and open again at once
began=$(date +%s)
python /tmp/tap.py 695 62
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do pgrep -f 'MacOS/Deepdive$' > /dev/null || break; sleep 1; done
if pgrep -f 'MacOS/Deepdive$' > /dev/null; then echo "still running after 15 s"; else echo "closed after $(($(date +%s) - began)) s"; fi > "$out/start-and-quit.txt"
screencapture -x "$out/f1-closed.png"
open /Applications/Deepdive.app; sleep 5; screencapture -x "$out/f2-open-again-5s.png"
log show --last 2m --style compact --predicate 'process == "Deepdive" OR eventMessage CONTAINS "app.deepdive"' 2>/dev/null | tail -400 > "$out/system.txt"
pkill -f MacOS/Deepdive
true
