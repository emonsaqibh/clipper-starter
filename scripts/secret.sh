#!/usr/bin/env bash
# Save one of Clipper's keys in the macOS Keychain. You type or paste it here; it is never shown or written to a file.
#   bash scripts/secret.sh claude | anthropic | telegram | voice | buffer | mailbox | meta | youtube | live
set -u
KEYCHAIN=/usr/bin/security
name="${1:-}"
case "$name" in
  claude|anthropic|telegram|voice|buffer|mailbox|meta|youtube|live) ;;
  *) echo "Which key? bash scripts/secret.sh claude | anthropic | telegram | voice | buffer | mailbox | meta | youtube | live"; exit 1 ;;
esac
[ "$name" = claude ] && echo "Get the key first with: claude setup-token"
printf 'Paste the %s key and press Return (nothing shows while you paste): ' "$name"
IFS= read -rs key; echo
key="$(printf '%s' "$key" | tr -d '\r\n' | sed 's/^ *//; s/ *$//')"
if [ -z "$key" ]; then echo "Nothing was entered, so nothing was saved."; exit 1; fi
# Sent as hexadecimal through a pipe, so the key is never part of a command other programs can see.
hex="$(printf '%s' "$key" | xxd -p | tr -d '\n')"
printf 'add-generic-password -U -s clipper-%s -a clipper -X %s\n' "$name" "$hex" | "$KEYCHAIN" -i >/dev/null 2>&1
if [ "$("$KEYCHAIN" find-generic-password -s "clipper-$name" -a clipper -w 2>/dev/null)" = "$key" ]; then
  echo "Saved. Clipper can use it now."
else
  echo "The Keychain did not save it. Unlock this Mac's login Keychain and try again."; exit 1
fi
