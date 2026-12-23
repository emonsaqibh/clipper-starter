#!/usr/bin/env bash
# The web copy of the dashboard, on Vercel.     bash scripts/live.sh setup | password | deploy | control on/off | on | off | status
#   setup      once: connects the free online store, asks you for a password, puts the site online and turns sending on
#   password   choose another password (everybody is signed out)
#   deploy     put the newest page online
#   control    on: use the chat, the settings and the Studio from the live site too (asks for a yes on this Mac). off: only look
#   on | off   start or stop sending this Mac's changes, also after a restart
set -u
cd "$(dirname "$0")/.." || exit 1
ROOT="$PWD"; SITE="$ROOT/out/live-site"; PROJECT=clipper-dashboard
from_env() { sed -n "s/^$1=\([^#[:space:]]*\).*/\1/p" clipper.env 2>/dev/null | head -1; }
STORE="$(from_env CLIPPER_LIVE_STORE)"; ADDRESS="$(from_env CLIPPER_LIVE_SITE)"
PLIST="$HOME/Library/LaunchAgents/com.clipper.live.plist"; ME="gui/$(id -u)"
die() { echo "$1" >&2; exit 1; }

build() {
  command -v vercel >/dev/null || die "Vercel's program is missing. Install it with: npm i -g vercel"
  .venv/bin/python web/build.py >/dev/null || die "The site could not be put together."
  [ -f "$SITE/.vercel/project.json" ] || (cd "$SITE" && vercel link --yes --project "$PROJECT" >/dev/null 2>&1) || die "Could not connect to the Vercel project $PROJECT. Sign in with: vercel login"
}
has() { (cd "$SITE" && vercel env ls production 2>/dev/null) | grep -qw "$1"; }
give() {   # the value comes through a pipe, never in the command
  local said; said="$(cd "$SITE" && vercel env add "$1" -e production --force --sensitive --yes 2>&1)" || die "Vercel did not save $1: $said"
}

store() {   # a free Upstash Redis store of your own Vercel account; everything of Clipper's in it starts with clipper:
  has KV_REST_API_URL && return
  local yes
  [ -n "$STORE" ] || die "Make a free Upstash Redis store in Vercel (Storage), then put its name in clipper.env as CLIPPER_LIVE_STORE."
  echo "Clipper will use your store $STORE. A free one takes 500,000 commands a month, and Clipper limits itself."
  printf 'Connect it? Type yes: '; read -r yes; [ "$yes" = yes ] || die "Nothing was changed."
  (cd "$SITE" && vercel integration resource connect "$STORE" "$PROJECT" -e production --yes </dev/null) || die "The store was not connected. Nothing else was changed."
  has KV_REST_API_URL || die "The store is not connected to $PROJECT yet. Run this again in a minute."
}
password() {   # asks until it is right; Control-C stops
  local a b
  echo "Choose a password for the live site, at least 12 characters. Nothing shows while you type."
  while :; do
    printf 'Password: '; IFS= read -rs a || die "Nothing was saved."; echo
    if [ "${#a}" -lt 12 ]; then echo "That was ${#a} characters. It needs at least 12, so try again."; continue; fi
    printf 'The same once more: '; IFS= read -rs b || die "Nothing was saved."; echo
    [ "$a" = "$b" ] && break
    echo "The two were not the same, so try again."
  done
  printf '%s' "$a" | give LIVE_PASSWORD || exit 1
  echo "The password is saved."
}
key() {   # the Mac's own key: random, saved by secret.sh and in Vercel, never shown
  local k; k="$(/usr/bin/openssl rand -hex 32)"
  printf '%s\n' "$k" | bash scripts/secret.sh live >/dev/null || die "The Keychain did not save the key. Unlock it and try again."
  printf '%s' "$k" | give LIVE_PUSH_TOKEN || exit 1
}
deploy() { (cd "$SITE" && vercel deploy --prod --yes </dev/null >/dev/null) || die "Vercel did not put the site online."; echo "Online: ${ADDRESS:-look up the address in Vercel, then put it in clipper.env as CLIPPER_LIVE_SITE}"; }
off() { launchctl bootout "$ME/com.clipper.live" 2>/dev/null; rm -f "$PLIST"; }
on() {
  mkdir -p "$(dirname "$PLIST")" out/logs; off; sleep 1
  cat > "$PLIST" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.clipper.live</string>
<key>WorkingDirectory</key><string>$ROOT</string>
<key>ProgramArguments</key><array><string>$ROOT/.venv/bin/python</string><string>$ROOT/scripts/push_live.py</string></array>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>20</integer>
<key>StandardOutPath</key><string>$ROOT/out/logs/launchd-live.txt</string>
<key>StandardErrorPath</key><string>$ROOT/out/logs/launchd-live.txt</string>
</dict></plist>
XML
  launchctl bootstrap "$ME" "$PLIST" || die "This Mac did not start it. Try again: bash scripts/live.sh on"
  echo "Sending is on."
}

case "${1:-}" in
  setup) build; store; password; key; deploy; if [ -n "$ADDRESS" ]; then on; else echo "Then run: bash scripts/live.sh on"; fi ;;
  password) build; password; deploy ;;
  deploy) build; deploy ;;
  control) .venv/bin/python scripts/push_live.py control "${2:-}" ;;
  on) on ;;
  off) off; echo "Sending is off. The site keeps showing the last data and says it is disconnected." ;;
  status) if launchctl print "$ME/com.clipper.live" >/dev/null 2>&1; then echo "Sending is on."; else echo "Sending is off."; fi; .venv/bin/python scripts/push_live.py control; tail -3 out/logs/launchd-live.txt 2>/dev/null ;;
  *) sed -n '2,7p' "$0"; exit 1 ;;
esac
