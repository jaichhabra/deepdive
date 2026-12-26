#!/bin/sh
# Checks of the built Mac app that need no eyes. The same on GitHub (mac.yml) and Codemagic (codemagic.yaml).
#   sh packaging/maccheck.sh connect|copies|quit Deepdive.dmg
set -eu
check=$1
app=/tmp/dd/Deepdive.app/Contents/MacOS/Deepdive
all='Deepdive.app/Contents/MacOS/Deepdive'
count() { pgrep -f "$all" | wc -l | tr -d ' '; }
main() { pgrep -f "$all\$" | head -1; }
clean() {
  pkill -9 -f "$all" || true
  sleep 1
  hdiutil detach /tmp/dd > /dev/null 2>&1 || hdiutil detach -force /tmp/dd > /dev/null 2>&1 || true
}
hdiutil attach "$2" -mountpoint /tmp/dd -nobrowse > /dev/null
trap clean EXIT

case $check in
connect)
  # python.org's installer can put certificates here, and people's Macs don't have them: with them in place this
  # would pass while every connection failed for everyone else, as it did up to 0.6.2
  certs=/Library/Frameworks/Python.framework/Versions/3.12/etc/openssl
  if [ -d "$certs" ]; then sudo mv "$certs" "$certs.away"; fi
  "$app" --doctor > doctor.txt 2>&1 || true
  if [ -d "$certs.away" ]; then sudo mv "$certs.away" "$certs"; fi
  cat doctor.txt
  grep -q "OK  Secure connection" doctor.txt
  grep -q "Newest version: you have it\|is out" doctor.txt  # the app itself keeps quiet when it can't look
  ;;
copies)
  # Python's lock cleanup helper starts as "<app> -c ...": it must do its job and leave, not open a second
  # Deepdive. A copy started while one runs must step aside and bring the running one forward. A copy that no
  # longer answers must be replaced.
  "$app" & sleep 25
  before=$(count); echo "running at first: $before"
  perl -e 'alarm shift; exec @ARGV' 30 "$app" -c "from multiprocessing.resource_tracker import main;main(0)" < /dev/null
  perl -e 'alarm shift; exec @ARGV' 30 "$app"
  sleep 8; after=$(count); echo "running after both: $after"
  test "$before" -ge 1
  test "$after" = "$before"
  test ! -f "$HOME/.deepdive/show"  # the running one saw it and came forward
  sleep 35; stuck=$(main); kill -STOP "$stuck"  # over a minute old: a younger one may still be starting
  "$app" & sleep 25
  now=$(main); echo "stuck: $stuck, now: $now"
  test -n "$now"
  test "$now" != "$stuck"
  ;;
quit)
  # what Quit in the Dock and logging out do: ask the app to end. Up to 0.6.3 that only hid the window.
  "$app" & sleep 25
  pid=$(main); test -n "$pid"
  python -c "import sys, AppKit; print('asked to quit:', AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(int(sys.argv[1])).terminate())" "$pid"
  sleep 5; left=$(count); echo "still running 5 s after Quit: $left"
  if [ "$left" != 0 ]; then pgrep -fl "$all" || true; cat "$HOME/.deepdive/deepdive.log" || true; fi
  test "$left" = 0
  ;;
*) echo "connect, copies or quit?"; exit 2 ;;
esac
echo "$check: fine"
