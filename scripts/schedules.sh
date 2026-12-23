#!/usr/bin/env bash
# Clipper's background programs on this Mac.     bash scripts/schedules.sh on | off | status
#   listen   always on: takes taps and messages from Telegram
#   round    every 30 minutes: carries on with any video whose next step is Clipper's (free when there is none)
#   topics   every day at 10 AM: sends topic ideas
set -u
cd "$(dirname "$0")/.." || exit 1
ROOT="$PWD"; AGENTS="$HOME/Library/LaunchAgents"; ME="gui/$(id -u)"

plist() {   # name, the when-to-run part, then the command
  local name="$1" when="$2" args=""; shift 2
  for a in "$@"; do args="$args<string>$a</string>"; done
  cat > "$AGENTS/com.clipper.$name.plist" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.clipper.$name</string>
<key>WorkingDirectory</key><string>$ROOT</string>
<key>ProgramArguments</key><array>$args</array>
$when
<key>StandardOutPath</key><string>$ROOT/out/logs/launchd-$name.txt</string>
<key>StandardErrorPath</key><string>$ROOT/out/logs/launchd-$name.txt</string>
</dict></plist>
XML
}
stop() { for n in listen round topics; do launchctl bootout "$ME/com.clipper.$n" 2>/dev/null; done; }

case "${1:-}" in
  on)
    mkdir -p "$AGENTS" out/logs
    plist listen "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>20</integer>" "$ROOT/.venv/bin/python" "$ROOT/scripts/telegram-listen.py"
    plist round "<key>StartInterval</key><integer>1800</integer>" /bin/bash "$ROOT/scripts/run-job.sh" round
    plist topics "<key>StartCalendarInterval</key><dict><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>" /bin/bash "$ROOT/scripts/run-job.sh" topics
    stop; sleep 1
    for n in listen round topics; do launchctl bootstrap "$ME" "$AGENTS/com.clipper.$n.plist" && echo "on: $n"; done ;;
  off)
    stop
    for n in listen round topics; do rm -f "$AGENTS/com.clipper.$n.plist"; done
    echo "Everything is off." ;;
  status)
    for n in listen round topics; do if launchctl print "$ME/com.clipper.$n" >/dev/null 2>&1; then echo "on:  $n"; else echo "off: $n"; fi; done ;;
  *) echo "bash scripts/schedules.sh on | off | status"; exit 1 ;;
esac
